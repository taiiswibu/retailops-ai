import { BackofficeHome } from "./BackofficeHome";
import { HistoricalBI } from './HistoricalBI';
import { BackofficeCustomers } from './BackofficeCustomers';
import { RecordDetails, RecordValue, isTechnicalField } from './BackofficeRecord';
import { backofficeGroups as groups } from "./backofficeNavigation";
import { CheckoutAdmin } from "./CheckoutAdmin";
import { useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Menu,
  X,
} from "lucide-react";
import { Panel, Empty } from "./components";
import { Chart } from "./charts";
import { Login, CatalogPanel, SourcePanel, Taxonomy } from "./RetailAdmin";
import { Load } from "./RetailStore";
import {
  store,
  useStore,
  json,
  vnd,
  type Facets,
  type Source,
} from "./storeApi";
import "./admin.css";
import { SupplierPage, PurchasePage, InventoryRecords, StocktakePage, InventoryAnalytics, InventoryPolicy } from "./InventoryAdmin";
import { StaffUsers } from "./StaffUsers";
import { DesignSystemPage } from "./ui/DesignSystemPage";
import { Input, nativeDateHint, StatusBadge, TableRegion } from "./ui";
import { formatDate } from "./ui/formatters";

type Row = Record<string, unknown>;
type Page = { items: Row[]; has_more: boolean };
type BI = {
  workflows: { total: number; active: number; failed: number };
  catalog: Record<string, number>;
  business: Record<string, number | null>;
  agents: Record<string, number | null>;
  trend: { day: string; orders: number; reserved_vnd: number }[];
  categories: { name: string; count: number }[];
  as_of: string;
};
type Agent = {
  id: string;
  name: string;
  purpose: string;
  tools: string[];
  mode: string;
  manual: boolean;
  latest: Row | null;
};
type Report = {
  id: string;
  content: string;
  state: string;
  version: number;
  created_at: string;
  delivery_mode: string | null;
};
type ReportDetail = Report & {
  delivery: Row[];
  parts: Row[];
  versions: {
    version: number;
    content: string;
    evidence: Row;
    actor: string;
  }[];
  audit: Row[];
};

const all = groups.flatMap((g) => g.items);
function currentPage() {
  const path = location.hash.split("?")[0].split("/").slice(2).join("/");
  return all.some(([key]) => key === path) ? path : "dashboard";
}
function display(value: unknown): string {
  if (value === null || value === undefined) return "Chưa có dữ liệu";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
const labels: Record<string, string> = {
  metric: "Chỉ số",
  value: "Giá trị",
  title: "Báo cáo",
  id: "Mã",
  sku: "SKU",
  name: "Tên",
  name_vi: "Tên Việt",
  available: "Khả dụng",
  sale_vnd: "Giá bán VND",
  total_vnd: "Giá trị VND",
  email: "Email",
  status: "Trạng thái",
  created_at: "Thời điểm",
  state: "Trạng thái",
  quantity: "Số lượng",
  kind: "Loại",
  evidence: "Chứng từ",
  actor: "Vai trò",
  action: "Thao tác",
  detail: "Chi tiết",
  version: "Phiên bản",
  reference_vnd: "Giá tham chiếu",
  price_observed_on: "Ngày giá",
  reference_url: "Nguồn giá",
  orders: "Số đơn",
  reserved_vnd: "Giá trị giữ",
  agent: "Agent",
  mode: "Chế độ",
  provider: "Provider",
  model: "Model",
  tokens: "Token",
  cost: "Chi phí",
  error: "Lỗi",
  duration_ms: "Thời gian ms",
  started_at: "Bắt đầu",
  finished_at: "Kết thúc",
  result: "Kết quả",
  retry_count: "Retry",
  fallback: "Fallback",
  requests: "Request",
  next_page: "Checkpoint",
  generated_by: "Người tạo",
  delivery_mode: "Chế độ gửi",
};

function Table({
  rows,
  columns,
  onRow,
}: {
  rows: Row[];
  columns?: string[];
  onRow?: (r: Row) => void;
}) {
  if (!rows.length) return <Empty>Chưa có dữ liệu trong phạm vi này.</Empty>;
  const keys = columns ?? Object.keys(rows[0]).filter(k => !isTechnicalField(k) && typeof rows[0][k] !== 'object');
  return (
    <TableRegion label="Danh sách bản ghi">
      <table className="admin-table">
        <thead>
          <tr>
            {keys.map((k) => (
              <th scope="col" key={k}>{labels[k] || k}</th>
            ))}
            <th>Chi tiết</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={String(r.id ?? i)}>
              {keys.map((k) => (
                <td key={k}><RecordValue name={k} value={r[k]} /></td>
              ))}
              {onRow ? (
                <td>
                  <button className="button secondary" onClick={() => onRow(r)}>
                    Mở
                  </button>
                </td>
              ) : <td><details><summary>Đầy đủ</summary><RecordDetails row={r} labels={labels} /></details></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </TableRegion>
  );
}

function Records({
  kind,
  token,
  revision,
  issue = "all",
  action,
}: {
  kind: string;
  token: string;
  revision: number;
  issue?: string;
  action?: (path: string, init: RequestInit) => Promise<boolean>;
}) {
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, select] = useState("");
  const params = new URLSearchParams({ q, offset: String(offset), issue });
  const result = useStore<Page>(
    `staff/records/${kind}?${params}`,
    token,
    revision,
  );
  const detail = useStore<Row>(
    selected ? `staff/orders/${selected}` : "",
    token,
    revision,
  );
  const columns =
    kind === "products"
      ? ["sku", "name_vi", "name", "category", "sale_vnd", "available"]
      : undefined;
  return (
    <>
      <form
        className="admin-search"
        onSubmit={(e) => {
          e.preventDefault();
          setQ(String(new FormData(e.currentTarget).get("q")));
          setOffset(0);
        }}
      >
        <label>
          Tìm bản ghi
          <input name="q" maxLength={120} placeholder="Tên hoặc mã liên quan" />
        </label>
        <button className="button primary">Tìm</button>
      </form>
      <Load result={result}>
        {(data) => (
          <>
            <Table
              rows={data.items}
              columns={columns}
              onRow={
                kind === "orders" ? (r) => select(String(r.id)) : undefined
              }
            />
            <div className="admin-actions">
              <button
                className="button secondary"
                disabled={!offset}
                onClick={() => setOffset(offset - 20)}
              >
                Trang trước
              </button>
              <span>Trang {offset / 20 + 1}</span>
              <button
                className="button secondary"
                disabled={!data.has_more}
                onClick={() => setOffset(offset + 20)}
              >
                Trang sau
              </button>
            </div>
          </>
        )}
      </Load>
      {selected && (
        <Panel title="Chi tiết đơn">
          <button className="button secondary" onClick={() => select("")}>
            Đóng chi tiết
          </button>
          <Load result={detail}>
            {(data) => (
              <>
                <p>
                  {String(data.id)} · {String(data.status)}
                </p>
                <Table rows={data.items as Row[]} />
                <h3>Biến động tồn</h3>
                <Table rows={data.movements as Row[]} />
                {action && data.status === "reserved" && <form className="retail-form" onSubmit={async e => {e.preventDefault(); const f=new FormData(e.currentTarget); await action(`staff/inventory/holds/${data.id}/confirm`,json({evidence:f.get("evidence")}));}}>
                  <p>Xác nhận xuất kho theo chứng từ. Chưa ghi nhận thanh toán hoặc doanh thu.</p><label>Chứng từ xuất kho<input name="evidence" required maxLength={240} /></label><button>Xác nhận xuất hàng đang giữ</button></form>}
              </>
            )}
          </Load>
        </Panel>
      )}
    </>
  );
}

function Dashboard({ token, revision, page }: { token: string; revision: number; page: string }) {
  const [scope, setScope] = useState("");
  const result = useStore<BI>(`staff/bi?${scope}`, token, revision);
  if (page === "products-bi") return <Panel title="Sản phẩm theo chất lượng và điều kiện bán">
    <p>Catalog hiện hành · VND. Mở chi tiết sản phẩm để kiểm nguồn, revision và giá duyệt.</p>
    <Records key={location.hash} kind="products" token={token} revision={revision} issue={new URLSearchParams(location.hash.split("?")[1]).get("issue") || "all"}/>
  </Panel>;
  if (page === "customers-bi") return <Panel title="Phân tích khách hàng vận hành">
    <Load result={result}>{d => <p>{d.business.customers} tài khoản trong môi trường hiện tại · {formatDate(d.as_of)}. Chưa đủ dữ liệu bán hàng retail để áp RFM hoặc kết luận giá trị vòng đời.</p>}</Load>
    <p><a href="#/admin/customers">Mở hồ sơ và đơn hàng</a></p><a href="#/admin/history?view=customers">Xem RFM lịch sử UCI · GBP</a>
  </Panel>;
  return <>
    <form className="admin-filter" onSubmit={event => { event.preventDefault();const f=new FormData(event.currentTarget);const p=new URLSearchParams();f.forEach((v,k)=>{if(v)p.set(k,String(v))});setScope(p.toString()); }}>
      <Input label="Từ ngày" type="date" name="start" hint={nativeDateHint}/><Input label="Đến hết ngày" type="date" name="end" hint={nativeDateHint}/><button className="button primary">Áp dụng kỳ đơn</button>
    </form>
    <Load result={result}>{d => <>
      <p className="admin-meta">Đơn retail VND theo ngày tạo Asia/Ho_Chi_Minh · {formatDate(d.as_of)} · toàn bộ kỳ nếu không chọn ngày</p>
      <dl className="backoffice-facts"><div><dt>Số đơn được tạo, gồm đơn hủy/hết hạn</dt><dd>{d.business.orders}</dd></div><div><dt>Giá trị tiền hàng của nhóm đơn</dt><dd>{vnd(d.business.ordered_vnd)}</dd></div><div><dt>Giá trị tiền hàng đang giữ</dt><dd>{vnd(d.business.reserved_vnd)}</dd></div></dl>
      <p>Chưa gồm phí giao; không phải doanh thu đã thực hiện. Tiền thu theo chứng từ có phạm vi riêng tại <a href="#/admin/orders">Đơn hàng và thanh toán</a>.</p>
      <Panel title="Đơn được tạo theo ngày">{d.trend.length ? <Chart label="Số đơn retail theo ngày" option={{animation:false,tooltip:{trigger:"axis"},xAxis:{type:"category",data:d.trend.map(r=>r.day)},yAxis:{type:"value",min:0},series:[{type:"line",data:d.trend.map(r=>r.orders),itemStyle:{color:"#17634b"}}]}}/> : <Empty>Chưa có đơn trong kỳ.</Empty>}</Panel>
    </>}</Load>
    <Panel title="Phân tích lịch sử có nguồn"><p>Forecast và RFM UCI sử dụng GBP và kỳ lịch sử riêng, không áp vào cửa hàng DEMO/LIVE hiện tại.</p><a href="#/admin/history">Mở Sales, RFM và forecast UCI</a></Panel>
  </>;
}

type Action = (path: string, init: RequestInit) => Promise<boolean>;
function Approval({
  token,
  revision,
  action,
  reportId = "",
}: {
  token: string;
  revision: number;
  action: Action;
  reportId?: string;
}) {
  const reports = useStore<Report[]>("staff/reports", token, revision);
  const mode = useStore<{ demo?: boolean }>("status");
  const requestedId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(reportId) ? reportId : "";
  const [id, setId] = useState(requestedId);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => setId(requestedId), [requestedId]);
  const detail = useStore<ReportDetail>(
    id ? `staff/reports/${id}` : "",
    token,
    revision,
  );
  useEffect(() => { if (detail.data) resultHeading.current?.focus(); }, [detail.data]);
  async function review(actionName: string, version: number, reason?: string) {
    await action(
      `staff/reports/${id}/review/${actionName}`,
      json({ version, reason }),
    );
  }
  return (
    <>
      <Panel title="Báo cáo và lịch sử">
        {mode.data?.demo && <p>DEMO · Gửi Telegram được mô phỏng, không gửi tin thật. Phê duyệt và gửi là hai bước riêng theo phiên bản báo cáo.</p>}
        <button
          className="button primary"
          onClick={() =>
            action("staff/agents/sales/run", json({ key: crypto.randomUUID() }))
          }
        >
          Tạo nháp Sales retail
        </button>
        <Load result={reports}>
          {(items) => (
            <Table
              rows={items.map(r => ({...r, title:r.content.split('\n')[0]}))}
              columns={[
                "title",
                "state",
                "version",
                "created_at",
                "delivery_mode",
              ]}
              onRow={(r) => setId(String(r.id))}
            />
          )}
        </Load>
      </Panel>
      {id && (
        <Load result={detail}>
          {(r) => (
            <Panel title={`Phiên bản ${r.version} · ${r.state}`}>
              <h3 ref={resultHeading} tabIndex={-1} className="report-result-heading">Kết quả báo cáo · Phiên bản {r.version}</h3>
              <pre className="admin-report">{r.content}</pre>
              {["draft", "rejected"].includes(r.state) && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void action(
                      `staff/reports/${id}`,
                      json(
                        {
                          version: r.version,
                          content: String(
                            new FormData(e.currentTarget).get("content"),
                          ),
                        },
                        "PATCH",
                      ),
                    );
                  }}
                >
                  <label>
                    Nội dung điều chỉnh
                    <textarea
                      key={`${r.id}-${r.version}`}
                      name="content"
                      defaultValue={r.content}
                      minLength={10}
                      maxLength={12000}
                    />
                  </label>
                  <button className="button secondary">
                    Lưu phiên bản mới
                  </button>
                </form>
              )}
              <div className="admin-actions">
                {["draft", "rejected"].includes(r.state) && (
                  <button
                    className="button primary"
                    onClick={() => review("submit", r.version)}
                  >
                    Trình duyệt
                  </button>
                )}
                {r.state === "pending" && (
                  <>
                    <button
                      className="button primary"
                      onClick={() => review("approve", r.version)}
                    >
                      Phê duyệt
                    </button>
                    <form
                      className="admin-search"
                      onSubmit={(e) => {
                        e.preventDefault();
                        void review(
                          "reject",
                          r.version,
                          String(new FormData(e.currentTarget).get("reason")),
                        );
                      }}
                    >
                      <label>
                        Lý do từ chối
                        <input
                          name="reason"
                          required
                          minLength={3}
                          maxLength={240}
                        />
                      </label>
                      <button className="button secondary">Từ chối</button>
                    </form>
                  </>
                )}
                {r.state === "approved" && (
                  <button
                    className="button primary"
                    onClick={() => {
                      if (confirm(mode.data?.demo ? "Gửi mô phỏng DEMO, không gửi Telegram thật?" : "Gửi báo cáo này đến Telegram đã cấu hình?"))
                        void review("send", r.version);
                    }}
                  >
                    {mode.data?.demo ? "Xếp hàng gửi mô phỏng qua n8n" : "Xếp hàng gửi Telegram qua n8n"}
                  </button>
                )}
              </div>
              <h3>Bằng chứng và phiên bản</h3>
              {r.versions.map((v) => (
                <details key={v.version}>
                  <summary>
                    Phiên bản {v.version} · {v.actor}
                  </summary>
                  <pre className="admin-report">{v.content}</pre>
                  <p>Nguồn: {Array.isArray(v.evidence.sources) ? v.evidence.sources.join(" · ") : "Bằng chứng của báo cáo phiên bản này"}</p>
                  {Array.isArray(v.evidence.limitations) && <ul>{v.evidence.limitations.map((text,i) => <li key={i}>{String(text)}</li>)}</ul>}
                  <p>Số liệu gốc được giữ cùng phiên bản. Nội dung do quản lý chỉnh sửa cần được kiểm tra trước khi duyệt.</p>
                </details>
              ))}
              <h3>Lịch sử duyệt</h3>
              <Table rows={r.audit} />
              {r.delivery.length > 0 && <><h3>Delivery checkpoint</h3><Table rows={r.delivery} /><Table rows={r.parts} /><p>unknown: cần quản lý đối soát Telegram; hệ thống không tự gửi lại.</p></>}
              {r.state === "approved" && <p>Đã duyệt phiên bản {r.version}. Delivery qua n8n giữ đúng phiên bản và đích nhận; lượt chưa rõ kết quả cần đối soát.</p>}
            </Panel>
          )}
        </Load>
      )}
    </>
  );
}

function Agents({
  token,
  revision,
  action,
}: {
  token: string;
  revision: number;
  action: Action;
}) {
  const [start,setStart] = useState("");
  const [end,setEnd] = useState("");
  return (
    <>
      <Panel title="Kỳ báo cáo">
        <div className="admin-search">
          <Input label="Từ ngày" aria-label="Báo cáo từ ngày" type="date" value={start} onChange={e=>setStart(e.target.value)} hint={nativeDateHint} />
          <Input label="Đến ngày" aria-label="Báo cáo đến ngày" type="date" value={end} onChange={e=>setEnd(e.target.value)} hint={nativeDateHint} />
        </div>
        <p>Để trống: 30 ngày gần nhất, giờ Việt Nam. Sales và AI Ops theo kỳ; tồn kho, hạn dùng, catalog của Admin là hiện trạng. Ba Agent tạo nháp để quản lý xem, sửa và duyệt.</p>
        <a href="#/admin/approvals">Mở Approval Center</a>
      </Panel>
      <Load result={useStore<Agent[]>("staff/agents", token, revision)}>
        {(agents) => (
          <div className="admin-agent-grid">
            {agents.map((a) => (
              <Panel key={a.id} title={a.name} subtitle={a.purpose}>
                <p>{a.latest ? <StatusBadge domain="agent" value={String(a.latest.state)} /> : "Chưa có lượt chạy"}</p>
                {a.latest && (
                  <p>Lần gần nhất: {formatDate(String(a.latest.started_at))}</p>
                )}
                <details><summary>Chi tiết kỹ thuật và công cụ</summary>
                <p>Nguồn / công cụ {a.tools.join(" · ")}</p>
                <p>Chế độ {String(a.latest?.mode || a.mode)} · Trạng thái gốc {a.latest ? display(a.latest.state) : "Chưa có lượt chạy"}</p>
                {a.latest && <p>
                  {String(a.latest.provider || "Local fallback")} · {String(a.latest.model || "Quy tắc + SQL")}
                  {" · "}Token: {display(a.latest.tokens)} · Dự phòng: {display(a.latest.fallback)}
                  {" · "}Lỗi: {display(a.latest.error)}
                </p>}
                {a.latest && <p>{display(a.latest.started_at)} · {display(a.latest.duration_ms)} ms</p>}
                </details>
                {a.manual ? (
                  <button
                    className="button primary"
                    onClick={() =>
                      action(
                        `staff/agents/${a.id}/run`,
                        json({ key: crypto.randomUUID(), ...(a.id!=="inventory" ? {start:start||null,end:end||null}: {}) }),
                      )
                    }
                  >
                    Chạy {a.name}
                  </button>
                ) : (
                  <p>Thực thi theo câu hỏi ở Storefront.</p>
                )}
                {typeof a.latest?.report_id === "string" && a.latest.report_id && <p>
                  <a href={`#/admin/approvals?report=${encodeURIComponent(a.latest.report_id)}`}>Mở kết quả báo cáo</a>
                  <small className="agent-result-note">Trạng thái duyệt và gửi được kiểm tra riêng trong báo cáo.</small>
                </p>}
              </Panel>
            ))}
          </div>
        )}
      </Load>
      <Panel title="Data Collection">
        <p>
          Pipeline Python thu thập theo job, có checkpoint và lịch sử. Kết quả ở
          staging chờ duyệt.
        </p>
        <a href="#/admin/sources">Mở thực thi và lịch sử thu thập</a>
      </Panel>
      <Load result={useStore<{summary:Row;attempts:Row[]}>("staff/shopping-metrics",token,revision)}>{m =>
        <Panel title="Shopping Assistant · số đo runtime">
          <p>{String(m.summary.runs)} lượt hỏi · {String(m.summary.local_runs)} local · {String(m.summary.fallback_runs)} lượt dự phòng · Trung bình {display(m.summary.latency_ms)} ms</p>
          <Table rows={m.attempts} columns={["provider","model","calls","errors","latency_ms","input_tokens","output_tokens"]} />
          <p>Token chỉ có khi provider trả usage. Không suy ra chi phí; log không lưu nội dung chat hoặc đơn khách.</p>
        </Panel>}</Load>
      <Load result={useStore<{attempts:Row[];executions:Row[];outbox:Row[]}>("staff/native-reporting",token,revision)}>{m =>
        <Panel title="n8n · reporting execution và provider HTTP">
          <p>Chỉ các execution reporting đã lưu, không phải toàn bộ execution n8n. Mỗi dòng model là một request HTTP thật qua gateway, gồm retry và vòng lặp Agent. Token thiếu giữ trống.</p>
          <Table rows={m.executions} columns={["execution_id","drafts","started_at"]} />
          <Table rows={m.attempts} columns={["execution_id","provider","model","outcome","latency_ms","input_tokens","output_tokens"]} />
          <h3>Hàng đợi gửi đã duyệt</h3><Table rows={m.outbox} />
        </Panel>}</Load>
      <Quality token={token} revision={revision} action={action} />
    </>
  );
}

type QACheck = {name:string;status:string;url:string;steps:string[];code?:string;screenshot?:string};
type QualityRun = {id:string;agent:string;state:string;started_at:string;result:{status:string;environment?:string;simulated?:boolean;checks?:QACheck[];evidence?:QACheck[];logs?:Row[];report_id?:string;source_run_id?:string}};
function Quality({token,revision,action}:{token:string;revision:number;action:Action}) {
  return <Load result={useStore<{runs:QualityRun[];n8n:Row;openclaw:Row}>("staff/quality/operations",token,revision)}>{data =>
    <Panel title="Browser QA và Incident">
      <p>OpenClaw: {String(data.openclaw.status)} · n8n: {String(data.n8n.status)}. Master n8n điều phối kiểm thử; quyền công cụ giới hạn theo allowlist.</p>
      <p>Mặc định đọc nghiệp vụ. COD cần fixture TEST riêng; kết quả BLOCKED ghi rõ phần chưa kiểm. Incident là đề xuất cho quản lý duyệt, chưa cho phép sửa hoặc triển khai.</p>
      <button className="button primary" onClick={()=>action("staff/quality/run",json({key:crypto.randomUUID(),suite:"read_only"}))}>Yêu cầu Browser QA qua n8n</button>
      {data.runs.map(run => <details key={run.id}>
        <summary>{run.agent} · {run.result.status} · {run.result.environment || "Theo QA nguồn"} · {display(run.started_at)}</summary>
        <p>{run.result.simulated ? "Lỗi mô phỏng trong TEST" : "Kết quả quan sát từ lượt chạy; xem phạm vi kiểm"} · Run {run.id}</p>
        {(run.result.checks || run.result.evidence || []).map(check=><div key={check.name}>
          <strong>{check.name}: {check.status}</strong><p><a href={check.url} target="_blank" rel="noreferrer">{check.url}</a> · {check.code}</p>
          <p>{check.steps.join(" → ")}</p>{check.screenshot && <a href={check.screenshot} target="_blank" rel="noreferrer">Ảnh kiểm thử đã che dữ liệu</a>}
        </div>)}
        {!!run.result.logs?.length && <><h3>Log đã lọc</h3><Table rows={run.result.logs} /></>}
        {run.agent==="browser-qa" && <button className="button secondary" onClick={()=>action("staff/quality/incidents",json({run_id:run.id}))}>Tạo đề xuất Incident</button>}
        {run.result.report_id && <p><a href="#/admin/approvals">Quản lý xem và duyệt đề xuất trong Approval Center</a></p>}
      </details>)}
    </Panel>}</Load>;
}

function Workflows({
  token,
  revision,
  action,
}: {
  token: string;
  revision: number;
  action: Action;
}) {
  type Workflows = {
    errors: Row[];
    url: string;
    branches: { name: string; schedule: string; trigger: string | null }[];
    collection: Row[];
    reports: Row[];
  };
  return (
    <Load result={useStore<Workflows>("staff/workflows", token, revision)}>
      {(data) => (
        <>
          <Panel
            title="Master Automation"
            action={
              <a href={data.url} target="_blank" rel="noreferrer">
                Mở n8n
              </a>
            }
          >
            <Table rows={data.branches} />
            <div className="admin-actions">
              <button
                className="button primary"
                onClick={() =>
                  action(
                    "staff/agents/sales/run",
                    json({ key: crypto.randomUUID() }),
                  )
                }
              >
                Tạo nháp thủ công
              </button>
              <button
                className="button secondary"
                onClick={() => action("staff/collection/runs", json({source:"prices"}))}
              >
                Xếp job catalog
              </button>
            </div>
            <p>
              Lịch sử dưới đây là kết quả nghiệp vụ FastAPI đã ghi, liên kết n8n
              mở execution canvas. Lịch catalog đang tắt.
            </p>
          </Panel>
          <Panel title="Job thu thập do cửa hàng điều phối">
            <Table rows={data.collection} />
          </Panel>
          <Panel title="Kết quả báo cáo cửa hàng">
            <Table rows={data.reports} />
          </Panel>
          <Panel title="WF10 · Lỗi và phép kiểm ghi nhận"><Table rows={data.errors} /></Panel>
        </>
      )}
    </Load>
  );
}

export function AdminPortal() {
  const [token, setToken] = useState("");
  const [checking, setChecking] = useState(true);
  const [page, setPage] = useState(currentPage);
  const [routeQuery, setRouteQuery] = useState(() => location.hash.split("?")[1] || "");
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [menu, showMenu] = useState(false);
  useEffect(() => {
    let active = true;
    const ended = () => setToken("");
    window.addEventListener("staff-session-ended", ended);
    store("staff/session").then(() => { if (active) setToken("session"); })
      .catch(() => {}).finally(() => { if (active) setChecking(false); });
    return () => { active = false; window.removeEventListener("staff-session-ended", ended); };
  }, []);
  useEffect(() => {
    const update = () => {
      setPage(currentPage());
      setRouteQuery(location.hash.split("?")[1] || "");
      setNotice("");
      setError("");
      showMenu(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const identity = useStore<{ role: string; display_name: string; username: string }>(
    token ? "staff/session" : "",
    token,
  );
  const facets = useStore<Facets>(token ? "staff/facets" : "", token, revision);
  const sources = useStore<Source[]>(
    token ? "staff/sources" : "",
    token,
    revision,
  );
  async function action(path: string, init: RequestInit) {
    if (busy) return false;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await store(path, init, token);
      refresh((v) => v + 1);
      setNotice("Đã hoàn tất yêu cầu.");
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  const visibleGroups = groups.map(g => ({ ...g, items: g.items.filter(([id]) => id !== "staff-users" || identity.data?.role === "admin") }));
  const activeGroup = visibleGroups.find(g => g.items.some(([id]) => id === page)) || visibleGroups[0];
  const title = all.find(([id]) => id === page)?.[1] || "Tổng quan";
  if (checking) return <p role="status">Đang kiểm tra phiên đăng nhập…</p>;
  if (!token)
    return (
      <div className="retail-shell">
        <main className="retail-main">
          <Login onLogin={setToken} />
        </main>
      </div>
    );
  const shared = { token, revision, action };
  let content;
  if (page === "design-system") content = <DesignSystemPage />;
  else if (page === "staff-users") content = identity.data?.role === "admin"
    ? <StaffUsers revision={revision} action={action} />
    : <p role="alert">Chỉ Admin được quản lý tài khoản nhân viên.</p>;
  else if (page === "dashboard") content = <BackofficeHome token={token} revision={revision} retry={() => refresh(v => v + 1)} />;
  else if (
    [
      "sales",
      "products-bi",
      "customers-bi",
    ].includes(page)
  )
    content = <Dashboard token={token} revision={revision} page={page} />;
  else if (page === "orders") content = <CheckoutAdmin />;
  else if (page === "history") content = <HistoricalBI query={routeQuery}/>;
  else if (page === "customers") content = <BackofficeCustomers {...shared}/>;
  else if (page === "catalog")
    content = (
      <CatalogPanel {...shared} facets={facets.data} sources={sources.data} />
    );
  else if (page === "suppliers") content = <SupplierPage {...shared} />;
  else if (page === "stocktakes") content = <StocktakePage {...shared} />;
  else if (page === "inventory-bi") content = <InventoryAnalytics {...shared} />;
  else if (page === "purchases") content = <PurchasePage {...shared} />;
  else if (page === "settings") content = <Panel title="Chính sách kho và giữ hàng"><InventoryPolicy {...shared} /></Panel>;
  else if (["inventory", "receipts", "batches", "expiry", "movements", "cost-history"].includes(page)) content = <InventoryRecords key={`${page}?${routeQuery}`} kind={page} {...shared} />;
  else if (page === "prices")
    content = (
      <Panel title="Duyệt giá bán">
        <p>
          Mở chi tiết sản phẩm để xác nhận giá bán theo phiên bản và ghi chứng
          từ.
        </p>
        <a href="#/admin/catalog">Mở quản lý giá</a>
        <Records
          kind="products"
          token={token}
          revision={revision}
          issue="missing_price"
        />
      </Panel>
    );
  else if (page === "categories" || page === "brands")
    content = <Taxonomy facets={facets.data} action={action} kind={page} />;
  else if (page === "sources")
    content = (
      <SourcePanel
        {...shared}
        sources={sources.data}
        admin={identity.data?.role === "admin"}
      />
    );
  else if (page === "approvals") content = <Approval {...shared} reportId={new URLSearchParams(routeQuery).get("report") || ""} />;
  else if (page === "agents") content = <Agents {...shared} />;
  else if (page === "workflows") content = <Workflows {...shared} />;
  else if (page === "runs")
    content = (
      <>
        <Panel title="Thực thi và telemetry">
          <p>
            Provider, model, token và chi phí chỉ có khi runtime đo được. Các
            lượt local giữ các trường chưa đo ở trạng thái trống.
          </p>
        </Panel>
        <RunHistory token={token} revision={revision} />
      </>
    );
  else if (page === "decisions")
    content = <DecisionPage token={token} revision={revision} />;
  else if (page === "quality")
    content = <QualityPage token={token} revision={revision} />;
  else if (page === "system")
    content = <SystemPage token={token} revision={revision} />;
  else
    content = (
      <Panel title={title}>
        <Records
          kind={page === "reference-prices" ? "prices" : page}
          token={token}
          revision={revision}
          action={action}
        />
      </Panel>
    );
  return (
    <div className="admin-shell">
      <a href="#admin-main" className="skip-link" onClick={event => { event.preventDefault(); document.getElementById("admin-main")?.focus(); }}>Đến nội dung chính</a>
      <aside id="admin-navigation" className={menu ? "admin-sidebar open" : "admin-sidebar"} onKeyDown={event => {
        if (event.key === "Escape") { showMenu(false); document.getElementById("admin-menu-toggle")?.focus(); }
      }}>
        <button type="button" className="button secondary admin-menu-button" aria-label="Đóng điều hướng" onClick={() => {
          showMenu(false); document.getElementById("admin-menu-toggle")?.focus();
        }}><X size={18} aria-hidden="true" />Đóng</button>
        <a className="admin-brand" href="#/admin/dashboard">
          <BarChart3 />
          RetailOps AI<small>Quản trị siêu thị</small>
        </a>
        <nav aria-label="Quản trị">
          {visibleGroups.map(g => <a key={g.label} href={`#/admin/${g.items[0][0]}`} aria-current={g.label === activeGroup.label ? "page" : undefined}>
            <g.icon size={18} strokeWidth={1.7} aria-hidden="true" />{g.label}
          </a>)}
        </nav>
        <a className="admin-store" href="#/store">
          Mở cửa hàng
        </a>
      </aside>
      <div className="admin-workspace">
        <header className="admin-header">
          <button
            aria-label="Mở điều hướng"
            id="admin-menu-toggle"
            aria-expanded={menu}
            aria-controls="admin-navigation"
            className="button secondary admin-menu-button"
            onClick={() => { showMenu(!menu); if (!menu) requestAnimationFrame(() => document.querySelector<HTMLAnchorElement>(".admin-sidebar a")?.focus()); }}
          >
            <Menu size={18} />
          </button>
          <span className="admin-user">
            RetailOps / Quản trị / {title} ·{" "}
            {identity.data ? `Vai trò: ${identity.data.role}` : "Đang kiểm tra quyền"}
          </span>
          <button className="button secondary" disabled={busy} onClick={async () => {
            if (await action("staff/logout", json({}))) setToken("");
          }}>
            Đăng xuất
          </button>
        </header>
        <main id="admin-main" tabIndex={-1} className="admin-content">
          <div className="admin-heading">
            <div>

              <h1>{title}</h1>
            </div>
            <span className="data-mode">Retail · VND</span>
            <button
              className="button secondary"
              onClick={() => refresh((v) => v + 1)}
            >
              Làm mới
            </button>
          </div>
          {activeGroup.items.length > 1 && <nav className="admin-context-nav" aria-label={`Tác vụ ${activeGroup.label}`}>
            {activeGroup.items.map(([id, text]) => <a key={id} href={`#/admin/${id}`} aria-current={id === page ? "page" : undefined}>{text}</a>)}
          </nav>}
          {notice && (
            <p role="status" className="admin-notice">
              {notice}
            </p>
          )}
          {error && (
            <p role="alert" className="admin-error">
              {error}
            </p>
          )}
          <fieldset disabled={busy} className="admin-body">
            {content}
          </fieldset>
        </main>
      </div>
    </div>
  );
}

function DecisionPage({
  token,
  revision,
}: {
  token: string;
  revision: number;
}) {
  type Decision = {
    id: string;
    title: string;
    count: number;
    owner: string;
    action: string;
    href: string;
    source: string;
  };
  return (
    <Load result={useStore<Decision[]>("staff/decisions", token, revision)}>
      {(items) => (
        <div className="admin-agent-grid">
          {items.map((d) => (
            <Panel title={d.title} key={d.id}>
              <strong className="admin-big">{d.count}</strong>
              <p>{d.source}</p>
              <p>{d.action}</p>
              <p>Phụ trách {d.owner}</p>
              <a
                className="button secondary"
                href={d.href.replace("records/products", "products-bi")}
              >
                Xem bằng chứng
              </a>
            </Panel>
          ))}
        </div>
      )}
    </Load>
  );
}
function QualityPage({ token, revision }: { token: string; revision: number }) {
  return (
    <Load result={useStore<BI>("staff/bi", token, revision)}>
      {(d) => (
        <Panel title="Chất lượng catalog retail">
          <Table
            rows={Object.entries(d.catalog).map(([metric, value]) => ({
              metric: ({total:'Tổng sản phẩm',published:'Đã công bố',ready:'Đủ điều kiện bán',missing_price:'Thiếu giá duyệt',missing_stock:'Chưa có tồn khả dụng',missing_image:'Thiếu ảnh',verified_images:'Ảnh đã kiểm',names_vi:'Có tên Việt',reference_prices:'Có giá tham chiếu'} as Record<string,string>)[metric] || metric,
              value,
            }))}
          />
          <p>
            Nguồn dữ liệu vẫn thiếu độ phủ tên Việt, ảnh và giá VND. Xem các bản
            nháp và provenance trước khi duyệt.
          </p>
          <a href="#/admin/sources">Mở Data Intelligence</a>
        </Panel>
      )}
    </Load>
  );
}
function SystemPage({ token, revision }: { token: string; revision: number }) {
  return (
    <Load result={useStore<Row>("staff/system", token, revision)}>
      {(data) => (
        <Panel title="Trạng thái dịch vụ">
          <Table
            rows={Object.entries(data).map(([service, status]) => ({
              service,
              status,
            }))}
          />
        </Panel>
      )}
    </Load>
  );
}
function RunHistory({ token, revision }: { token: string; revision: number }) {
  const [offset, setOffset] = useState(0);
  return (
    <Load
      result={useStore<Page>(
        `staff/runs?offset=${offset}&limit=20`,
        token,
        revision,
      )}
    >
      {(d) => (
        <Panel title="Lịch sử thực thi">
          <Table
            rows={d.items}
            columns={[
              "agent",
              "mode",
              "state",
              "started_at",
              "duration_ms",
              "provider",
              "model",
              "tokens",
              "cost",
              "retry_count",
              "fallback",
              "error",
              "result",
            ]}
          />
          <div className="admin-actions">
            <button disabled={!offset} onClick={() => setOffset(offset - 20)}>
              Trang trước
            </button>
            <button
              disabled={!d.has_more}
              onClick={() => setOffset(offset + 20)}
            >
              Trang sau
            </button>
          </div>
        </Panel>
      )}
    </Load>
  );
}
