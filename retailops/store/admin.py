"""Retail-only BI, measured agent executions and versioned report review."""
import os
from datetime import date
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import Field

from retailops.automation import delivery
from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, Service, search, record_audit
from retailops.store.operations import locked_report

router = APIRouter(prefix="/api/v1/store", tags=["admin portal"])
AGENTS = {
 "sales": ("Sales Agent", "Đơn theo kỳ, tiền thu/chưa thu và hành động có căn cứ", ["Đơn retail VND", "Chứng từ thu", "read_report_findings"]),
 "admin": ("Admin Agent", "Tồn, hạn dùng, catalog và công việc cần xử lý", ["Sổ kho retail", "Catalog", "read_report_findings"]),
 "ai-ops": ("AI Ops Agent", "Chatbot, model, token, lỗi và thực thi có nguồn", ["Agent runs + attempts", "Crawl jobs", "read_report_findings"]),
 "support": ("AI Shopping Assistant", "Tìm/so sánh sản phẩm, chính sách và đơn của chính khách", ["search_products", "get_product", "check_stock", "compare_products", "get_my_orders", "get_store_policy"]),
 "inventory": ("Inventory Agent", "Soát tồn, hạn dùng, PO và đối soát sổ kho", ["SQL retail", "Chính sách cửa hàng", "Báo cáo chờ duyệt"]),
}
ProductFilter = Literal["all","missing_price","missing_stock","missing_image","ready"]
RETAIL_PRODUCTS = """
 SELECT p.id,p.sku,r.name,r.name_vi,r.image_url,r.image_checked_at,r.reference_vnd,
 r.category_id,c.name AS category,b.name AS brand,p.active,p.published_version,
 price.amount_vnd AS sale_vnd,coalesce(stock.qty,0)::bigint AS available
 FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
 LEFT JOIN retail.categories c ON c.id=r.category_id LEFT JOIN retail.brands b ON b.id=r.brand_id
 LEFT JOIN LATERAL (SELECT amount_vnd FROM retail.sale_prices s WHERE s.product_id=p.id
   AND s.version=p.published_version ORDER BY approved_at DESC,id DESC LIMIT 1) price ON true
 LEFT JOIN LATERAL (SELECT sellable qty FROM retail.inventory_balances m WHERE m.product_id=p.id) stock ON true
"""


def overview(db, start=None, end=None):
    if start and end and start > end:
        raise HTTPException(422, "Ngày kết thúc cần từ ngày bắt đầu")
    counts = db.execute(f"""
      WITH catalog AS ({RETAIL_PRODUCTS})
      SELECT count(*) total,count(*) FILTER(WHERE active AND published_version IS NOT NULL) published,
       count(*) FILTER(WHERE active AND published_version IS NOT NULL AND sale_vnd IS NOT NULL AND available>0) ready,
       count(*) FILTER(WHERE active AND sale_vnd IS NULL) missing_price,
       count(*) FILTER(WHERE active AND available<=0) missing_stock,
       count(*) FILTER(WHERE image_url IS NULL) missing_image,
       count(image_checked_at) verified_images,count(name_vi) names_vi,count(reference_vnd) reference_prices
      FROM catalog
    """).fetchone()
    scope = {"start": start, "end": end}
    orders = db.execute("""
      SELECT count(*) orders,count(*) FILTER(WHERE status='reserved') reserved,
       coalesce(sum(total_vnd) FILTER(WHERE status='reserved'),0)::bigint reserved_vnd,
       coalesce(sum(total_vnd),0)::bigint ordered_vnd,
       (SELECT count(*) FROM retail.customers) customers,
       (SELECT count(*) FROM retail.support_requests) support_requests
      FROM retail.orders WHERE (%(start)s::date IS NULL OR (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date>=%(start)s::date)
        AND (%(end)s::date IS NULL OR (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date<=%(end)s::date)
    """, scope).fetchone()
    trend = db.execute("""
      SELECT (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day,count(*) AS orders,
        coalesce(sum(total_vnd) FILTER(WHERE status='reserved'),0)::bigint AS reserved_vnd
      FROM retail.orders WHERE (%(start)s::date IS NULL OR (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date>=%(start)s::date)
        AND (%(end)s::date IS NULL OR (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date<=%(end)s::date)
      GROUP BY day ORDER BY day
    """, scope).fetchall()
    categories = db.execute(f"""
      WITH catalog AS ({RETAIL_PRODUCTS})
      SELECT coalesce(category,'Chưa phân loại') AS name,count(*) AS count
      FROM catalog GROUP BY category ORDER BY count DESC,name
    """).fetchall()
    runs = db.execute("""
      SELECT count(*) total,count(*) FILTER(WHERE state='failed') failed,
        round(avg(duration_ms))::integer latency_ms FROM retail.agent_runs
    """).fetchone()
    workflows = db.execute("""
      SELECT count(*) AS total, count(*) FILTER(WHERE state IN ('queued','running')) AS active,
             count(*) FILTER(WHERE state='failed') AS failed
      FROM open_catalog.crawl_runs WHERE actor LIKE 'retail-%%'
    """).fetchone()
    return {"workflows": workflows, "catalog": counts, "business": {**orders, "revenue_vnd": None},
            "trend": trend, "categories": categories, "agents": runs,
            "as_of": db.execute("SELECT now() AS time").fetchone()["time"],
            "scope": {"start": start, "end": end, "timezone": "Asia/Ho_Chi_Minh", "catalog": "Toàn catalog hiện tại"}}


@router.get("/staff/bi")
def bi(db: DB, role: Staff, start: date | None = None, end: date | None = None):
    return overview(db, start, end)


@router.get("/staff/records/{kind}")
def records(kind: Literal["products","orders","customers","inventory","movements","audit","prices","support"],
            db: DB, role: Staff, q: Annotated[str, Query(max_length=120)] = "",
            issue: ProductFilter = "all", limit: Annotated[int, Query(ge=1,le=100)] = 20,
            offset: Annotated[int, Query(ge=0,le=10000)] = 0):
    queries = {
      "products": f"""WITH data AS ({RETAIL_PRODUCTS}) SELECT * FROM data
        WHERE (%(q)s='' OR strpos(lower(concat_ws(' ',sku,name,name_vi,brand)),lower(%(q)s))>0)
        AND (%(issue)s='all' OR (%(issue)s='missing_price' AND active AND sale_vnd IS NULL)
         OR (%(issue)s='missing_stock' AND active AND available<=0)
         OR (%(issue)s='missing_image' AND image_url IS NULL)
         OR (%(issue)s='ready' AND active AND published_version IS NOT NULL AND sale_vnd IS NOT NULL AND available>0))
        ORDER BY sku""",
      "inventory": f"""WITH data AS ({RETAIL_PRODUCTS}) SELECT id,sku,name,available,sale_vnd FROM data
        WHERE (%(q)s='' OR strpos(lower(sku || ' ' || name),lower(%(q)s))>0) ORDER BY sku""",
      "orders": """SELECT o.id,c.email,o.status,o.total_vnd,o.created_at FROM retail.orders o
        JOIN retail.customers c ON c.id=o.customer_id WHERE (%(q)s='' OR strpos(lower(c.email || ' ' || o.id::text),lower(%(q)s))>0)
        ORDER BY o.created_at DESC,o.id""",
      "customers": """SELECT c.id,c.email,c.created_at,count(o.id) orders,
        coalesce(sum(o.total_vnd) FILTER(WHERE o.status='reserved'),0)::bigint reserved_vnd
        FROM retail.customers c LEFT JOIN retail.orders o ON o.customer_id=c.id
        WHERE (%(q)s='' OR strpos(lower(c.email),lower(%(q)s))>0)
        GROUP BY c.id ORDER BY c.created_at DESC,c.id""",
      "movements": """SELECT m.id,p.sku,m.kind,m.quantity,m.evidence,m.actor,m.created_at FROM retail.stock_movements m
        JOIN retail.products p ON p.id=m.product_id WHERE (%(q)s='' OR strpos(lower(p.sku || ' ' || m.evidence),lower(%(q)s))>0)
        ORDER BY m.id DESC""",
      "audit": """SELECT id,action,version,actor,detail,created_at FROM retail.catalog_audit
        WHERE (%(q)s='' OR strpos(lower(action || ' ' || coalesce(detail,'')),lower(%(q)s))>0) ORDER BY id DESC""",
      "prices": """SELECT p.sku,r.version,r.reference_vnd,r.price_observed_on,r.reference_url,r.created_at
        FROM retail.revisions r JOIN retail.products p ON p.id=r.product_id
        WHERE (%(q)s='' OR strpos(lower(p.sku),lower(%(q)s))>0) ORDER BY r.created_at DESC,p.sku""",
      "support": """SELECT t.id,c.email,t.message,t.state,t.created_at FROM retail.support_requests t
        JOIN retail.customers c ON c.id=t.customer_id WHERE (%(q)s='' OR strpos(lower(t.message),lower(%(q)s))>0)
        ORDER BY t.created_at DESC,t.id""",
    }
    rows = db.execute(queries[kind] + " LIMIT %(limit)s OFFSET %(offset)s",
                      {"q": q.strip(), "issue": issue,"limit":limit+1,"offset":offset}).fetchall()
    return {"items": rows[:limit], "has_more":len(rows)>limit}


@router.get("/staff/orders/{order_id}")
def order_detail(order_id: UUID, db: DB, role: Staff):
    row=db.execute("SELECT id,customer_id,status,total_vnd,created_at FROM retail.orders WHERE id=%s",(order_id,)).fetchone()
    if not row:
        raise HTTPException(404,"Không tìm thấy đơn")
    return {**row,"items":db.execute("SELECT sku,name,price_vnd,quantity FROM retail.order_items WHERE order_id=%s",(order_id,)).fetchall(),
            "movements":db.execute("SELECT kind,quantity,evidence,created_at FROM retail.stock_movements WHERE order_id=%s ORDER BY id",(order_id,)).fetchall()}


@router.get("/staff/decisions")
def decisions(db: DB, role: Staff):
    data=overview(db)["catalog"]
    return [{"id":key,"title":title,"count":data[key],"owner":owner,"action":action,
             "href":f"#/admin/records/products?issue={key}","source":"PostgreSQL retail · catalog hiện hành"}
      for key,title,owner,action in (
       ("missing_price","Sản phẩm thiếu giá bán","Quản lý cửa hàng","Kiểm tra bảng giá và duyệt giá bán theo phiên bản."),
       ("missing_stock","Sản phẩm chưa có tồn khả dụng","Nhân viên kho","Đối chiếu chứng từ nhập trước khi ghi nhận tồn."),
       ("missing_image","Catalog thiếu ảnh","Quản lý catalog","Bổ sung ảnh được cấp quyền và kiểm tra nguồn."))]


class Run(Input):
    key: UUID
    start: date | None = None
    end: date | None = None


def execute(db, agent, actor, key, start=None, end=None):
    with db.transaction():
        row=db.execute("""INSERT INTO retail.agent_runs(agent,state,request_key)
          VALUES (%s,'running',%s) ON CONFLICT(request_key) DO NOTHING RETURNING id""",(agent,key)).fetchone()
        if not row:
            saved=db.execute("SELECT * FROM retail.agent_runs WHERE request_key=%s FOR UPDATE",(key,)).fetchone()
            if saved["agent"]!=agent:
                raise HTTPException(409,"Khóa thực thi đã dùng cho Agent khác")
            scope=(saved.get('result') or {}).get('evidence',{}).get('period',{})
            if (start and str(start)!=scope.get('start')) or (end and str(end)!=scope.get('end')):
                raise HTTPException(409,'Khóa thực thi đã gắn với kỳ khác')
            if agent=='inventory' and saved['state']=='failed' and saved['retry_count']<2:
                row=db.execute("""UPDATE retail.agent_runs SET state='running',retry_count=retry_count+1,
                    error=NULL,finished_at=NULL,started_at=now() WHERE id=%s RETURNING id""",(saved['id'],)).fetchone()
            else:
                return saved
    started=perf_counter()
    try:
        if agent=='inventory':
            from retailops.store.inventory_analysis import generate_report
            # Report and completion checkpoint commit together: retry cannot orphan or duplicate a report.
            with db.transaction():
                db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                result=generate_report(db,actor)
                db.execute("""UPDATE retail.agent_runs SET state='succeeded',finished_at=now(),duration_ms=%s,result=%s
                    WHERE id=%s""",(round((perf_counter()-started)*1000),Jsonb(result),row['id']))
            return db.execute('SELECT * FROM retail.agent_runs WHERE id=%s',(row['id'],)).fetchone()
        from retailops.store.reporting import collect, select, persist
        with db.transaction():
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            evidence=collect(db,agent,start,end)
        selected,attempts=select(db,evidence)
        with db.transaction():
            persist(db,row['id'],actor,evidence,selected,attempts)
    except Exception:
        db.execute("""UPDATE retail.agent_runs SET state='failed',finished_at=now(),duration_ms=%s,error='execution_failed'
          WHERE id=%s""",(round((perf_counter()-started)*1000),row["id"]))
        raise
    return db.execute("SELECT * FROM retail.agent_runs WHERE id=%s",(row["id"],)).fetchone()


@router.get("/staff/agents")
def agents(db: DB, role: Staff):
    return [{"id":key,"name":name,"purpose":purpose,"tools":tools,"mode":"local",
             "manual":key!="support","latest":db.execute(
               "SELECT state,started_at,duration_ms,error,mode,provider,model,tokens,fallback,result->>'report_id' report_id FROM retail.agent_runs WHERE agent=%s ORDER BY started_at DESC LIMIT 1",
               (key,)).fetchone()} for key,(name,purpose,tools) in AGENTS.items()]


@router.get('/staff/shopping-metrics')
def shopping_metrics(db: DB, role: Staff):
    summary = db.execute("""SELECT count(*) runs,count(*) FILTER(WHERE mode='local') local_runs,
        count(*) FILTER(WHERE fallback IS NOT NULL) fallback_runs,round(avg(duration_ms))::integer latency_ms,
        sum(tokens) tokens FROM retail.agent_runs WHERE agent='support'""").fetchone()
    attempts = db.execute("""SELECT a->>'provider' provider,a->>'model' model,count(*) calls,
        count(*) FILTER(WHERE a->>'outcome'<>'ok') errors,
        round(avg((a->>'latency_ms')::numeric))::integer latency_ms,
        sum((a->>'input_tokens')::bigint) input_tokens,sum((a->>'output_tokens')::bigint) output_tokens
        FROM retail.agent_runs r CROSS JOIN LATERAL jsonb_array_elements(r.result->'attempts') a
        WHERE r.agent='support' GROUP BY a->>'provider',a->>'model' ORDER BY provider,model""").fetchall()
    return {'summary':summary,'attempts':attempts}


@router.get('/staff/native-reporting')
def native_reporting_metrics(db: DB, role: Staff):
    from retailops.store.report_delivery import recover
    recover(db)
    return {'source':'Native n8n model gateway HTTP requests; reporting executions only, not all n8n executions',
        'attempts':db.execute('''SELECT a.provider,a.model,a.outcome,a.latency_ms,a.input_tokens,a.output_tokens,
            r.result->>'execution_id' execution_id,a.started_at FROM retail.native_attempts a
            JOIN retail.agent_runs r ON r.id=a.run_id ORDER BY a.started_at DESC LIMIT 50''').fetchall(),
        'executions':db.execute('''SELECT result->>'execution_id' execution_id,count(*) drafts,
            min(started_at) started_at FROM retail.agent_runs WHERE result->>'orchestrator'='n8n'
            AND state='succeeded' GROUP BY result->>'execution_id' ORDER BY min(started_at) DESC LIMIT 20''').fetchall(),
        'outbox':db.execute('''SELECT report_id,version,state,execution_id,error FROM retail.delivery_outbox
            ORDER BY queued_at DESC LIMIT 30''').fetchall()}


@router.post("/staff/agents/{agent}/run")
def run_agent(agent: Literal["sales","admin","ai-ops","inventory"], body: Run, db: DB, role: Staff):
    return execute(db,agent,role,body.key,body.start,body.end)


@router.get("/staff/runs")
def runs(db: DB, role: Staff, limit: Annotated[int,Query(ge=1,le=100)]=30,
         offset: Annotated[int,Query(ge=0,le=10000)]=0):
    rows=db.execute("SELECT * FROM retail.agent_runs ORDER BY started_at DESC,id LIMIT %s OFFSET %s",(limit+1,offset)).fetchall()
    for row in rows:
        if row['agent'] in ('sales','admin','ai-ops') and row['result']:
            evidence=row['result'].get('evidence',{})
            row['result']=f"{evidence.get('title',row['agent'])} · {len(evidence.get('findings',[]))} vấn đề có bằng chứng · Xem Approval Center"
        if row['agent']=='inventory' and row['result']:
            result=row['result']
            evidence=result.get('evidence',{})
            row['result']={'report_id':result.get('report_id'),'alert_count':len(evidence.get('alerts',[])),
                'truncated':evidence.get('truncated',False),'evidence_at':evidence.get('metrics',{}).get('as_of')}
    return {"items":rows[:limit],"has_more":len(rows)>limit}


class EditReport(Input):
    version: int=Field(ge=1)
    content: str=Field(min_length=10,max_length=12000)


class Decision(Input):
    version: int=Field(ge=1)
    reason: str | None=Field(default=None,min_length=3,max_length=240)


@router.get("/staff/reports/{report_id}")
def report_detail(report_id: UUID, db: DB, role: Staff):
    row=db.execute("SELECT * FROM retail.reports WHERE id=%s",(report_id,)).fetchone()
    if not row:
        raise HTTPException(404,"Không tìm thấy báo cáo")
    return {**row,"delivery":db.execute('SELECT version,state,execution_id,error FROM retail.delivery_outbox WHERE report_id=%s ORDER BY version',(report_id,)).fetchall(),
      "parts":db.execute('SELECT version,part,state,message_id FROM retail.delivery_parts WHERE report_id=%s ORDER BY version,part',(report_id,)).fetchall(),
      "versions":db.execute("SELECT * FROM retail.report_versions WHERE report_id=%s ORDER BY version DESC",(report_id,)).fetchall(),
      "audit":db.execute("SELECT action,actor,detail,created_at FROM retail.catalog_audit WHERE detail LIKE %s ORDER BY id",(str(report_id)+"%",)).fetchall()}


@router.patch("/staff/reports/{report_id}")
def edit_report(report_id: UUID, body: EditReport, db: DB, role: Staff):
    with db.transaction():
        row=locked_report(db,report_id)
        if row["version"]!=body.version or row["state"] not in ("draft","rejected"):
            raise HTTPException(409,"Chỉ sửa bản nháp hiện hành")
        old=db.execute("SELECT evidence FROM retail.report_versions WHERE report_id=%s AND version=%s",(report_id,row["version"])).fetchone()
        version=row["version"]+1
        db.execute("""INSERT INTO retail.report_versions(report_id,version,content,evidence,actor)
          VALUES (%s,%s,%s,%s,%s)""",(report_id,version,body.content,Jsonb(old["evidence"] if old else {}),role))
        db.execute("""UPDATE retail.reports SET content=%s,version=%s,state='draft',approved_by=NULL,delivery_digest=NULL
          WHERE id=%s""",(body.content,version,report_id))
        record_audit(db,role,"report_edited",detail=f"{report_id};v{version}")
    return {"version":version}


@router.post("/staff/reports/{report_id}/review/{action}")
def review(report_id: UUID, action: Literal["submit","approve","reject","send"], body: Decision, db: DB, role: Staff):
    if action=="send":
        from retailops.store.operations import send_report
        return send_report(report_id,db,role,expected_version=body.version)
    with db.transaction():
        row=locked_report(db,report_id)
        required={"submit":("draft","rejected"),"approve":("pending",),"reject":("pending",)}[action]
        if row["version"]!=body.version or row["state"] not in required:
            raise HTTPException(409,"Phiên bản hoặc trạng thái đã thay đổi")
        state={"submit":"pending","approve":"approved","reject":"rejected"}[action]
        if action=="reject" and not body.reason:
            raise HTTPException(422,"Cần lý do từ chối")
        target=delivery.destination() if action=="approve" else None
        fingerprint=delivery.digest([target,row["content"]]) if target else None
        db.execute("UPDATE retail.reports SET state=%s,approved_by=%s,delivery_digest=%s WHERE id=%s",
                   (state,role if target else None,fingerprint,report_id))
        record_audit(db,role,"report_"+state,detail=f"{report_id};v{row['version']};{body.reason or ''}")
    return {"state":state}


@router.get("/staff/workflows")
def workflows(db: DB, role: Staff):
    return {"url":("http://127.0.0.1:5683" if os.getenv('RETAILOPS_DEMO')=='1' else 'http://127.0.0.1:5678')+"/workflow/RetailOpsDay3Master",
      "branches":[{"name":"Báo cáo retail","schedule":"Thủ công","trigger":"/staff/agents/sales/run"},
                  {"name":"Inventory Agent và báo cáo kho","schedule":"Lịch mới tắt; webhook thủ công","trigger":"/service/inventory/run"},
                  {"name":"Hết hạn giữ hàng","schedule":"Backend 30 giây có cờ bật; mặc định tắt; chạy tay an toàn","trigger":"/service/inventory/expire"},
                  {"name":"Thu thập catalog","schedule":"Đã cấu hình · tắt","trigger":"/staff/catalog/runs"},
                  {"name":"Phê duyệt và Telegram","schedule":"Theo quyết định người duyệt","trigger":None},
                  {"name":"WF10","schedule":"Error Trigger","trigger":None}],
      "collection":db.execute("""SELECT id,state,created_at,finished_at,requests,error,next_page
        FROM open_catalog.crawl_runs WHERE actor LIKE 'retail-%%' ORDER BY created_at DESC LIMIT 30""").fetchall(),
      "errors":db.execute("SELECT event_key,event_type,created_at FROM retail.workflow_events ORDER BY created_at DESC LIMIT 30").fetchall(),
      "reports":db.execute("""SELECT id,state,created_at,generated_by,delivery_mode FROM retail.reports
        ORDER BY created_at DESC,id LIMIT 30""").fetchall()}


@router.get("/staff/system")
def system(db: DB, role: Staff):
    try:
        telegram_configured = delivery.destination()[0] == 'telegram'
    except HTTPException:
        telegram_configured = False
    url=os.getenv("RETAILOPS_N8N_HEALTH_URL","http://n8n:5678/healthz/readiness")
    try:
        with httpx.Client(timeout=2,trust_env=False,follow_redirects=False) as client:
            n8n=client.get(url).status_code==200
    except httpx.TransportError:
        n8n=False
    return {"as_of":db.execute("SELECT now() AS time").fetchone()["time"],"PostgreSQL":"reachable",
      "FastAPI":"serving","n8n":"ready" if n8n else "unreachable",
      "Data Collection": "enabled" if os.getenv("RETAILOPS_CATALOG_WORKER")=="1" else "disabled",
      "Agent Runtime":"SQL/rules + provider gateway có giới hạn; xem attempts để biết lượt thực tế","Telegram":os.getenv("RETAILOPS_DELIVERY","mock"),
      "Reservation expiry worker":"enabled (30s)" if os.getenv('RETAILOPS_EXPIRATION_WORKER')=='1' else 'disabled; manual API available',
      "telegram_configured":telegram_configured,
      "telegram_probe":"Chưa gửi tin để kiểm tra","incidents":"Evidence QA → đề xuất có phiên bản → quản lý duyệt; không tự sửa/deploy"}
