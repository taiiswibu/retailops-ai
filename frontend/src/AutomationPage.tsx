import { useEffect, useState, type FormEvent } from "react"
import type { Filters, Period, Quality } from "./api"
import { count, coverageText, money, periodText } from "./format"

type Agent = { name: string; title: string; purpose: string }
type Finding = { id: string; title: string; owner: string; priority: string; status: string; action: string;
  limitation: string; evidence: { label: string; value: string | number | null; unit: string }[] }
type Document = { title: string; source: string; note?: string; narration?: string; limitations: string[];
  snapshot?: { source_sha256: string }; period?: Period;
  comparison?: { current: Record<string, string | number | null>; comparable: boolean; net_delta_gbp: string };
  findings?: Finding[]; ordered_findings?: string[]; metrics?: Record<string, number | null>;
  quality?: Pick<Quality, "reconciliation" | "accepted" | "rejected">; action?: string; owner?: string;
  providers?: Attempt[]; priority?: string }
type Summary = { id: string; title: string; state: string; version: number; created_at: string }
type Report = Summary & { content: Document; versions: { version: number; author: string; content: Document }[];
  deliveries: { version: number; status: string; mode: string; message_id: string | null; error_code: string | null }[];
  decisions: { version: number; actor: string; decision: string; reason: string | null }[];
  audit: { version: number; actor: string; action: string; at: string }[] }
type Attempt = { provider: string; model: string; latency_ms?: number; avg_ms?: number; outcome?: string;
  input_tokens: number | null; output_tokens: number | null; calls?: number; schema_errors?: number }
type Run = { id: string; agent: string; status: string; started_at: string; error_code: string | null; attempts: Attempt[] }
type Workflow = { id: string; workflow: string; execution_id: string; status: string; started_at: string; error_code: string | null }
const tabs = ["AI Agents", "Duyệt báo cáo", "Lịch sử báo cáo", "Workflow", "Agent Monitoring"] as const
type Tab = typeof tabs[number]

const states: Record<string, string> = {
  draft: "Bản nháp", pending: "Chờ duyệt", approved: "Đã duyệt", rejected: "Đã từ chối",
  queued: "Đang chờ workflow gửi", sending: "Đang gửi", sent: "Đã gửi", failed: "Thất bại",
  unknown: "Chưa rõ kết quả", succeeded: "Thành công", running: "Đang chạy",
}
const metricLabels: Record<string, string> = {
  jobs_failed: "Job agent lỗi", pending: "Báo cáo chờ duyệt", workflows_failed: "Workflow lỗi", deliveries_unknown: "Lượt gửi cần xác minh",
  succeeded: "Agent thành công", failed: "Agent thất bại", avg_ms: "Độ trễ agent trung bình (ms)",
  gross_gbp: "Giá trị bán", cancellation_gbp: "Giá trị hủy", net_gbp: "Ròng tạm tính",
  sale_invoices: "Hóa đơn bán", aov_gbp: "AOV",
}
const kpis = ["gross_gbp", "cancellation_gbp", "net_gbp", "sale_invoices", "aov_gbp"]

function state(value: string) { return states[value] ?? value }
function time(value: string) { return new Date(value).toLocaleString("vi-VN") }

function Metrics({ values }: { values: Record<string, string | number | null> }) {
  return <dl className="automation-metrics">{Object.entries(values).map(([key, value]) =>
    <div key={key}><dt>{metricLabels[key] ?? key}</dt><dd>{value === null ? "Chưa có" : key.endsWith("_gbp") ? money(value) : count(Number(value))}</dd></div>)}</dl>
}

function Attempts({ attempts }: { attempts: Attempt[] }) {
  return <ul>{attempts.map((row, index) => <li key={index}>{row.provider} · {row.model}
    {row.outcome != null && <> · {row.outcome}</>}
    {row.calls != null && <> · {row.calls} lượt · {row.schema_errors} lỗi schema</>}
    {" · "}{row.latency_ms ?? row.avg_ms ?? "—"} ms · token vào/ra {row.input_tokens ?? "—"}/{row.output_tokens ?? "—"}
  </li>)}</ul>
}

function Evidence({ document }: { document: Document }) {
  const ordered = document.ordered_findings?.map(id => document.findings?.find(item => item.id === id)) ?? []
  return <div className="automation-stack">
    {document.period && <p>Lịch sử UCI · {periodText(document.period)}
      {" · "}{coverageText[document.period.coverage]}</p>}
    {document.snapshot && <small className="automation-wrap">Snapshot {document.snapshot.source_sha256}</small>}
    {document.comparison && <>
      {Number(document.comparison.current.lines) > 0
        ? <Metrics values={Object.fromEntries(kpis.map(key => [key, document.comparison!.current[key]]))} />
        : <p>Không có dòng giao dịch trong bộ lọc.</p>}
      <p>{document.comparison.comparable
        ? `Chênh lệch ròng với kỳ trước ${money(document.comparison.net_delta_gbp)}`
        : "Kỳ đối chiếu chưa đủ điều kiện so sánh."}</p>
    </>}
    {document.narration && <p>Thứ tự phát hiện · {document.narration === "local-template" ? "Template local" : document.narration}</p>}
    {ordered.map(item => item && <details key={item.id}>
      <summary>{item.title} · {item.owner} · {item.priority}</summary>
      <p>{item.action}</p>
      <ul>{item.evidence.map(evidence => <li key={evidence.label}>{evidence.label} · {evidence.value ?? "Chưa có"} {evidence.unit}</li>)}</ul>
      <p>{item.limitation}</p>
    </details>)}
    {document.metrics && <Metrics values={document.metrics} />}
    {document.quality && <p>Đối soát {document.quality.reconciliation} · {count(document.quality.accepted)} dòng hợp lệ,
      {" "}{count(Object.values(document.quality.rejected).reduce((total, value) => total + value, 0))} dòng bị loại.</p>}
    {document.action && <p>{document.owner} · {document.priority} · {document.action}</p>}
    {!!document.providers?.length && <Attempts attempts={document.providers} />}
    <ul>{document.limitations.map(item => <li key={item}>{item}</li>)}</ul>
    {document.note && <p className="automation-wrap">Ghi chú quản lý · {document.note}</p>}
  </div>
}

export function AutomationPage({ token, setToken, filters }: {
  token: string; setToken: (token: string) => void; filters: Filters
}) {
  const [tab, setTab] = useState<Tab>("AI Agents")
  const [agents, setAgents] = useState<Agent[]>([])
  const [reports, setReports] = useState<Summary[]>([])
  const [report, setReport] = useState<Report | null>(null)
  const [runs, setRuns] = useState<Run[]>([])
  const [workflows, setWorkflows] = useState<Workflow[]>([])
  const [metrics, setMetrics] = useState<Document | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [note, setNote] = useState("")
  const [reason, setReason] = useState("")
  const [mode, setMode] = useState<string | null>(null)
  const [dispatchHint, setDispatchHint] = useState("")

  async function api<T>(path: string, options?: RequestInit): Promise<T> {
    const response = await fetch(`/api/v1/automation/${path}`, {
      ...options, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new Error(typeof body.detail === "string" ? body.detail : `Yêu cầu lỗi (${response.status})`)
    }
    return response.json()
  }

  async function load(active: Tab) {
    switch (active) {
      case "AI Agents": setAgents(await api<Agent[]>("agents")); break
      case "Duyệt báo cáo":
      case "Lịch sử báo cáo": setReports(await api<Summary[]>("reports")); break
      case "Workflow": setWorkflows(await api<Workflow[]>("workflows")); break
      case "Agent Monitoring": {
        const [recent, aggregate] = await Promise.all([api<Run[]>("runs"), api<Document>("metrics")])
        setRuns(recent); setMetrics(aggregate)
      }
    }
  }

  async function perform(task: () => Promise<void>) {
    setBusy(true)
    setError("")
    try { await task() }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Không hoàn tất được yêu cầu") }
    finally { setBusy(false) }
  }

  useEffect(() => {
    if (!token) return
    void perform(() => load(tab))
  }, [token, tab])

  useEffect(() => {
    if (!token) { setMode(null); return }
    let current = true
    void api<{ mode: string }>("master/settings").then(settings => {
      if (current) setMode(settings.mode)
    }).catch(() => { if (current) setMode(null) })
    return () => { current = false }
  }, [token])

  const activeDelivery = report && ["queued", "sending"].includes(report.state) ? report.id : null
  useEffect(() => {
    if (!token || !activeDelivery) return
    let current = true
    let timer: number
    async function poll() {
      try {
        const updated = await api<Report>(`reports/${activeDelivery}`)
        if (!current) return
        setReport(previous => previous?.id === updated.id ? updated : previous)
        setReports(previous => previous.map(item => item.id === updated.id ? updated : item))
        if (!["queued", "sending"].includes(updated.state)) { setDispatchHint(""); return }
      } catch { if (!current) return }
      timer = window.setTimeout(poll, 2000)
    }
    timer = window.setTimeout(poll, 1000)
    return () => { current = false; window.clearTimeout(timer) }
  }, [token, activeDelivery])

  async function open(id: string) {
    const current = await api<Report>(`reports/${id}`)
    setReport(current); setNote(current.content.note ?? ""); setReason(""); setDispatchHint("")
  }

  async function generate(agent: string) {
    const result = await api<{ report_id: string }>(`agents/${agent}/runs`, {
      method: "POST", body: JSON.stringify({
        intent: crypto.randomUUID(), filters: Object.fromEntries(Object.entries(filters).filter(([, value]) => value)),
      }),
    })
    await open(result.report_id)
    setTab("Duyệt báo cáo")
  }

  async function change(action: "submit" | "approve" | "reject" | "send" | "edit" | "dispatch") {
    if (!report) return
    const path = `reports/${report.id}`
    const body = { version: report.version, ...(action === "edit" ? { note } : action === "reject" ? { reason } : {}) }
    const target = action === "dispatch" ? `master/${path}/dispatch` : action === "edit" ? path : `${path}/${action}`
    const result = await api<{ dispatch?: string }>(target, {
      method: action === "edit" ? "PATCH" : "POST", body: JSON.stringify(body),
    })
    await open(report.id)
    await load(tab)
    if (result.dispatch === "unavailable") setDispatchHint("Báo cáo đã vào hàng đợi. n8n chưa nhận tín hiệu, bạn có thể chuyển lại.")
    else if (result.dispatch === "manual") setDispatchHint("Báo cáo đã vào hàng đợi. Cần chạy workflow gửi trong n8n.")
  }

  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setToken(String(new FormData(event.currentTarget).get("access")).trim())
  }

  function logout() {
    setToken(""); setReport(null); setReports([]); setAgents([]); setRuns([]); setWorkflows([]); setMetrics(null); setError("")
  }

  if (!token) return <form onSubmit={login} className="panel automation-panel automation-stack">
    <h2>Truy cập Automation</h2>
    <label>Mã truy cập Admin hoặc Manager<input required name="access" type="password" autoComplete="off" /></label>
    <button className="button primary" type="submit">Mở Automation</button>
  </form>

  const showReport = report && (tab === "Duyệt báo cáo" || tab === "Lịch sử báo cáo")
  const canEdit = showReport && tab === "Duyệt báo cáo" &&
    ["draft", "pending", "approved", "rejected", "failed"].includes(report.state)

  return <section className="automation-stack">
    <div className="automation-actions" aria-label="Chức năng Automation">
      {tabs.map(item => <button className={`button ${tab === item ? "primary" : "secondary"}`} key={item}
        aria-pressed={tab === item} disabled={busy} onClick={() => setTab(item)}>{item}</button>)}
      <button className="button secondary" disabled={busy} onClick={() => void perform(async () => {
        await load(tab); if (showReport) await open(report.id)
      })}>Làm mới</button>
      <button className="button secondary" disabled={busy} onClick={logout}>Thoát</button>
    </div>
    {busy && <p role="status">Đang xử lý…</p>}
    {error && <p role="alert" className="filter-error">{error}</p>}
    {tab === "AI Agents" && <section className="panel automation-panel automation-stack">
      <h2>Chạy từng báo cáo bằng template local</h2>
      <ul className="automation-list">{agents.map(agent => <li key={agent.name}><div>
        <strong>{agent.title}</strong><p>{agent.purpose}</p></div>
        <button className="button secondary" disabled={busy} onClick={() => void perform(() => generate(agent.name))}>
          Chạy {agent.title}</button></li>)}</ul>
      {!busy && !error && !agents.length && <p>Chưa có agent.</p>}
    </section>}
    {(tab === "Duyệt báo cáo" || tab === "Lịch sử báo cáo") && <>
      <section className="panel automation-panel automation-stack">
        <h2>Báo cáo</h2>
        {!reports.length && !busy && <p>Chưa có báo cáo.</p>}
        <ul className="automation-list">{reports.map(item => <li key={item.id}><div>
          <strong>{item.title}</strong><p>{state(item.state)} · v{item.version} · {time(item.created_at)}</p></div>
          <button className="button secondary" aria-pressed={report?.id === item.id} disabled={busy}
            onClick={() => void perform(() => open(item.id))}>Xem báo cáo</button></li>)}</ul>
      </section>
      {showReport && <section className="panel automation-panel automation-stack" aria-label="Chi tiết báo cáo">
        <h2>{report.title}</h2><p>{state(report.state)} · Phiên bản {report.version}</p>
        <Evidence document={report.content} />
        {mode && <p>Kênh gửi · {mode === "mock" ? "Mô phỏng, Telegram sẽ không có tin nhắn" : "Telegram chat riêng"}</p>}
        {dispatchHint && <p role="status">{dispatchHint}</p>}
        {canEdit && <label>Ghi chú quản lý<textarea maxLength={650} value={note}
          onChange={event => setNote(event.target.value)} /></label>}
        {tab === "Duyệt báo cáo" && <div className="automation-actions">
          {canEdit && <button className="button secondary" disabled={busy || note === (report.content.note ?? "")}
            onClick={() => void perform(() => change("edit"))}>Lưu phiên bản mới</button>}
          {report.state === "draft" && <button className="button primary" disabled={busy}
            onClick={() => void perform(() => change("submit"))}>Trình duyệt</button>}
          {report.state === "pending" && <>
            <button className="button primary" disabled={busy || note !== (report.content.note ?? "")}
              onClick={() => void perform(() => change("approve"))}>Duyệt phiên bản</button>
            <label>Lý do từ chối<input maxLength={650} value={reason} onChange={event => setReason(event.target.value)} /></label>
            <button className="button secondary" disabled={busy || !reason.trim()}
              onClick={() => void perform(() => change("reject"))}>Từ chối</button>
          </>}
          {report.state === "approved" && <button className="button primary"
            disabled={busy || note !== (report.content.note ?? "")}
            onClick={() => void perform(() => change("send"))}>{mode === "mock" ? "Gửi thử (mock)" : "Gửi báo cáo đã duyệt"}</button>}
          {report.state === "queued" && <button className="button secondary" disabled={busy}
            onClick={() => void perform(() => change("dispatch"))}>Chuyển lại tới n8n</button>}
        </div>}
        {report.state === "unknown" && <p>Xác minh lịch sử chat và audit trước khi xử lý tiếp.</p>}
        {report.deliveries.map(row => <p key={row.version}>
          v{row.version} · {state(row.status)} · {row.mode === "mock" ? "Mô phỏng" : "Telegram"} · {row.message_id ?? row.error_code ?? "Chờ kết quả"}</p>)}
        <details><summary>Phiên bản và lịch sử duyệt</summary>
          {report.versions.map(item => <details key={item.version}><summary>Phiên bản {item.version} · {item.author}</summary>
            <Evidence document={item.content} /></details>)}
          <ul>{report.decisions.map(row => <li key={row.version}>v{row.version} · {state(row.decision)} · {row.actor}
            {row.reason && <> · {row.reason}</>}</li>)}</ul>
          <ol>{report.audit.map((row, index) => <li key={index}>{time(row.at)} · v{row.version} · {row.actor} · {state(row.action)}</li>)}</ol>
        </details>
      </section>}
    </>}
    {tab === "Workflow" && <section className="panel automation-panel automation-stack">
      <h2>Lượt chạy workflow</h2>
      {!workflows.length && !busy && <p>Chưa có lượt chạy.</p>}
      <ul className="automation-list">{workflows.map(run => <li key={run.id}><div>
        <strong>{run.workflow} · {state(run.status)}</strong>
        <p>{time(run.started_at)} · lượt {run.execution_id}{run.error_code && ` · ${run.error_code}`}</p>
      </div></li>)}</ul>
    </section>}
    {tab === "Agent Monitoring" && <section className="panel automation-panel automation-stack">
      <h2>Giám sát agent</h2>
      {metrics && <Evidence document={metrics} />}
      {!runs.length && !busy && <p>Chưa có lượt chạy.</p>}
      <ul className="automation-list">{runs.map(run => <li key={run.id}><div>
        <strong>{run.agent} · {state(run.status)}</strong>
        <p>{time(run.started_at)}{run.error_code && ` · ${run.error_code}`}</p>
        {run.attempts.length > 0 && <Attempts attempts={run.attempts} />}
      </div></li>)}</ul>
    </section>}
  </section>
}
