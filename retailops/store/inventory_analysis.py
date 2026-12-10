"""SQL/Python inventory evidence. No model, forecasting or autonomous stock writes."""
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict
from pydantic import Field

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, Service, record_audit
from retailops.store.inventory import reconciliation

router=APIRouter(prefix='/api/v1/store',tags=['inventory evidence'])


class Alert(BaseModel):
    model_config=ConfigDict(extra='forbid')
    issue: Literal['out','low','near_expiry','expired','pending_purchase','ledger_mismatch']
    priority: Literal['high','medium']
    sku: str | None = None
    batch_id: UUID | None = None
    purchase_id: UUID | None = None
    owner: str
    action: str
    evidence: dict
    limitations: str


def snapshot(db):
    # One SQL snapshot for the cards; never add quantities of different stock units.
    metrics=db.execute("""SELECT
        (SELECT count(*) FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id WHERE p.active AND on_hand>0) AS stocked_skus,
        (SELECT count(*) FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id WHERE p.active AND p.published_version IS NOT NULL AND sellable=0) AS out_skus,
        (SELECT count(*) FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id WHERE p.active AND sellable<i.minimum_stock) AS low_skus,
        (SELECT count(*) FROM retail.batches b CROSS JOIN retail.inventory_policy pol WHERE b.on_hand>0
         AND b.expires_on BETWEEN (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
         AND (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date+pol.expiry_days) AS near_batches,
        (SELECT count(*) FROM retail.batches WHERE on_hand>0 AND expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date) AS expired_batches,
        (SELECT sum(verified_value_vnd) FROM retail.inventory_balances) AS verified_value_vnd,
        (SELECT count(*) FROM retail.inventory_balances WHERE uncosted_quantity>0) AS uncosted_skus,
        (SELECT count(*) FROM retail.purchase_orders WHERE status IN ('submitted','approved','partially_received')) AS pending_purchases,
        (SELECT count(*) FROM retail.goods_receipts) AS receipts,
        (SELECT count(*) FROM retail.stock_movements WHERE kind='adjustment') AS adjustments,
        now() AS as_of,
        (SELECT expiry_days FROM retail.inventory_policy) AS expiry_days,
        (SELECT hold_minutes FROM retail.inventory_policy) AS hold_minutes""").fetchone()
    units=db.execute("""SELECT stock_unit,sum(on_hand)::bigint AS on_hand,sum(reserved)::bigint AS reserved,
        sum(available)::bigint AS available,sum(sellable)::bigint AS sellable,
        sum(uncosted_quantity)::bigint AS uncosted_quantity FROM retail.inventory_balances GROUP BY stock_unit ORDER BY stock_unit""").fetchall()
    metrics['units']=units
    metrics['scope']='retail hiện trạng · VND · ngày Asia/Ho_Chi_Minh · không phải doanh thu/lợi nhuận'
    metrics['limitations']='Chỉ dựa trên chứng từ đã ghi; chưa xác minh nhu cầu/tiết kiệm với khách hàng. Giá trị chỉ tính lượng có giá vốn, có thể thiếu một phần.'
    return json.loads(json.dumps(metrics,default=str))


@router.get('/staff/inventory/analytics')
def analytics(db: DB, role: Staff):
    with db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        return snapshot(db)


def inspect(db):
    values=snapshot(db)
    limitation='Hiện trạng chứng từ retail; không dự báo nhu cầu, cần quản lý kiểm chứng thực tế.'
    alerts=[]
    rows=db.execute("""SELECT i.* FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id
        WHERE p.active AND p.published_version IS NOT NULL AND (sellable=0 OR sellable<i.minimum_stock)
        ORDER BY sellable,i.sku LIMIT 101""").fetchall()
    for row in rows[:100]:
        alerts.append(Alert(issue='out' if row['sellable']==0 else 'low',priority='high' if row['sellable']==0 else 'medium',
            sku=row['sku'],owner='Quản lý nhập hàng',action='Kiểm tra nhu cầu và PO hiện có; lập PO để người có quyền duyệt nếu cần.',
            evidence={k:row[k] for k in ('product_id','on_hand','reserved','sellable','minimum_stock','stock_unit')},limitations=limitation))
    lots=db.execute("""SELECT b.id,p.sku,b.on_hand,b.expires_on,b.supplier_lot,
        b.expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS expired
        FROM retail.batches b JOIN retail.products p ON p.id=b.product_id CROSS JOIN retail.inventory_policy pol
        WHERE b.on_hand>0 AND b.expires_on<=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date+pol.expiry_days
        ORDER BY b.expires_on,b.id LIMIT 101""").fetchall()
    for lot in lots[:100]:
        alerts.append(Alert(issue='expired' if lot['expired'] else 'near_expiry',priority='high' if lot['expired'] else 'medium',
            sku=lot['sku'],batch_id=lot['id'],owner='Nhân viên kho',action='Cách ly và kiểm tra lô hết hạn.' if lot['expired'] else 'Kiểm tra lô và ưu tiên FEFO; thay đổi giá phải duyệt riêng.',
            evidence={k:lot[k] for k in ('on_hand','expires_on','supplier_lot')},limitations=limitation))
    orders=db.execute("""SELECT id,code,status,expected_on,created_at FROM retail.purchase_orders
        WHERE status IN ('submitted','approved','partially_received') ORDER BY expected_on NULLS LAST,id LIMIT 101""").fetchall()
    for po in orders[:100]:
        alerts.append(Alert(issue='pending_purchase',priority='medium',purchase_id=po['id'],owner='Nhân viên nhập hàng',
            action='Đối chiếu lượng còn nhận và liên hệ nhà cung cấp thủ công; không đặt hàng tự động.',evidence={k:po[k] for k in ('code','status','expected_on','created_at')},limitations=limitation))
    mismatches=reconciliation(db,'inventory-agent')
    for row in mismatches:
        alerts.append(Alert(issue='ledger_mismatch',priority='high',batch_id=row['id'],owner='Quản lý kho',
            action='Ngừng xử lý lô liên quan và đối chiếu ledger; lập kiểm kê có duyệt.',evidence=row,limitations=limitation))
    evidence={'metrics':values,'alerts':[a.model_dump(mode='json') for a in alerts],
        'truncated':any(len(r)>100 for r in (rows,lots,orders)) or len(mismatches)==100,
        'baseline':'SQL + deterministic rules; no LLM calls; read-only stock permissions'}
    return json.loads(json.dumps(evidence,default=str))


def generate_report(db, actor):
    evidence=inspect(db)
    m=evidence['metrics']
    content=(f"RetailOps · Báo cáo tồn kho · {m['as_of']}\n"
        f"SKU có tồn: {m['stocked_skus']} · Hết hàng: {m['out_skus']} · Dưới ngưỡng: {m['low_skus']}\n"
        f"Lô cận hạn ({m['expiry_days']} ngày): {m['near_batches']} · Hết hạn: {m['expired_batches']}\n"
        f"PO chưa hoàn tất: {m['pending_purchases']} · Phiếu nhận: {m['receipts']} · Điều chỉnh: {m['adjustments']}\n"
        f"Giá trị có giá vốn: {m['verified_value_vnd'] if m['verified_value_vnd'] is not None else 'chưa có dữ liệu'} VND; SKU thiếu giá vốn: {m['uncosted_skus']}\n")
    for unit in m['units'][:5]:
        content+=f"{unit['stock_unit']}: trong kho {unit['on_hand']}, giữ {unit['reserved']}, khả dụng {unit['available']}, đủ bán {unit['sellable']}\n"
    for alert in evidence['alerts'][:6]:
        content+=f"[{alert['priority']}] {alert['issue']} · {alert['sku'] or alert['batch_id'] or alert['purchase_id']} · {alert['owner']}: {alert['action']}\n"
    content+='Bằng chứng chi tiết theo phiên bản trong Approval Center. '+m['limitations']
    if evidence['truncated']: content+=' Danh sách bằng chứng đã giới hạn; mở bộ lọc kho để xem thêm.'
    with db.transaction():
        report=db.execute("INSERT INTO retail.reports(content,generated_by) VALUES (%s,%s) RETURNING id",(content[:3000],actor)).fetchone()
        db.execute("INSERT INTO retail.report_versions(report_id,version,content,evidence,actor) VALUES (%s,1,%s,%s,%s)",
                   (report['id'],content[:3000],Jsonb(evidence),actor))
        record_audit(db,actor,'inventory_report_draft',detail=str(report['id']))
    return {'report_id':str(report['id']),'evidence':evidence}


class InventoryRun(Input):
    key: UUID


@router.post('/service/inventory/run')
def service_run(body: InventoryRun, db: DB, role: Service):
    from retailops.store.admin import execute
    return execute(db,'inventory','inventory-master',body.key)


class InventoryDelivery(Input):
    report_id: UUID
    version: int = Field(strict=True,ge=1)


@router.post('/service/inventory/delivery')
def service_delivery(body: InventoryDelivery, db: DB, role: Service):
    from retailops.store.operations import send_report
    allowed=db.execute("""SELECT 1 FROM retail.agent_runs WHERE agent='inventory' AND state='succeeded'
        AND result->>'report_id'=%s""",(str(body.report_id),)).fetchone()
    if not allowed:
        raise HTTPException(404,'Không có báo cáo Inventory Agent đã hoàn tất')
    return send_report(body.report_id,db,'inventory-master',expected_version=body.version)


class WorkflowError(Input):
    execution_id: str = Field(min_length=3,max_length=100,pattern=r'^(error|check):[A-Za-z0-9_-]+$')
    trigger_error: bool


@router.post('/service/workflow-errors')
def workflow_error(body: WorkflowError, db: DB, role: Service):
    kind='error' if body.trigger_error else 'manual_check'
    if body.execution_id.startswith('error:') != body.trigger_error:
        raise HTTPException(422,'Loại sự kiện không khớp khóa thực thi')
    with db.transaction():
        row=db.execute("""INSERT INTO retail.workflow_events(event_key,event_type,actor) VALUES (%s,%s,'n8n-WF10')
            ON CONFLICT DO NOTHING RETURNING event_key""",(body.execution_id,kind)).fetchone()
        if row:record_audit(db,'n8n-WF10','workflow_'+kind,detail=body.execution_id)
        if body.trigger_error:
            from retailops.store.native_reporting import attempts
            from psycopg.types.json import Jsonb
            pending=db.execute("""SELECT id,result FROM retail.agent_runs WHERE state='running'
                AND result->>'orchestrator'='n8n' AND result->>'execution_id'=%s FOR UPDATE""",
                (body.execution_id.removeprefix('error:'),)).fetchall()
            for run in pending:
                telemetry=attempts(db,run['id'])
                values=[a[k] for a in telemetry for k in ('input_tokens','output_tokens') if a[k] is not None]
                db.execute("""UPDATE retail.agent_runs SET state='failed',finished_at=now(),error='n8n_execution_failed',
                    tokens=%s,result=%s WHERE id=%s""",(sum(values) if values else None,
                    Jsonb({**run['result'],'attempts':telemetry}),run['id']))
    return {'execution_id':body.execution_id,'recorded':bool(row)}
