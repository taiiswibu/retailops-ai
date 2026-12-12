import { useEffect, useRef, useState, type FormEvent } from "react"
import { Activity, Bot, ClipboardList, History, MonitorCheck, Send, Workflow } from "lucide-react"
import { store, json } from "./storeApi"
import { formatDate } from "./ui/formatters"

type Plan = { task: string; routing: string; key: string; plan: string }
type Step = { name: string; status: "PASS" | "FAIL" | "BLOCKED" | "DONE"; detail: string }
type Job = { id: string; state: "running" | "succeeded" | "failed"; started_at: string; error: string | null
  result: { task: string; routing?: string; runner: string; steps: Step[]; execution_id?: string; qa_run_id?: string
    reports?: { agent: string; report_id: string }[] } }
const tasks: Record<string,string> = { health: "Kiểm tra hệ thống", qa: "Kiểm thử website", reporting: "Tạo ba báo cáo quản trị", recent: "Lịch sử Agent" }
const canonical: Record<string,string> = { health: "Kiểm tra hệ thống", qa: "Kiểm thử website", reporting: "Tạo báo cáo quản trị", recent: "Xem lịch sử Agent" }
const scopes: Record<string,string> = { health: "FastAPI, Storefront, PostgreSQL và n8n readiness", qa: "Bộ kiểm thử Playwright chỉ đọc", reporting: "Ba báo cáo nháp Sales, Admin và AI Ops trong 30 ngày; không gửi tự động", recent: "Metadata lượt chạy Agent gần đây" }
const routingLabel = (routing?: string) => routing === "llm_groq" ? "LLM · Groq" : routing === "llm_gemini" ? "LLM · Gemini" : routing === "fixed_fallback" ? "Fallback · Quy tắc" : "Tác vụ cố định"
const names: Record<string,string> = { sales: "Sales Agent", admin: "Admin / Inventory", "ai-ops": "AI Operations" }
const actions = [
  { icon: Activity, label: "Kiểm tra hệ thống", detail: "OpenClaw · Health tools" },
  { icon: ClipboardList, label: "Tạo báo cáo quản trị", detail: "n8n · Sales, Admin, AI Ops · 30 ngày" },
  { icon: MonitorCheck, label: "Kiểm thử website", detail: "OpenClaw · n8n · Playwright (chỉ đọc)" },
  { icon: History, label: "Xem lịch sử Agent", detail: "OpenClaw · Agent metadata" },
]

export function AdminCopilot({ token }: { token: string }) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [input, setInput] = useState("")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const [plan, setPlan] = useState<Plan | null>(null)
  const lock = useRef(false)
  const activeId = jobs.find(job => job.state === "running")?.id
  useEffect(() => {
    let alive = true
    store<Job[]>("staff/copilot/recent", {}, token).then(rows => {
      if (alive) setJobs(current => [...current, ...rows.filter(row => !current.some(job => job.id === row.id))].slice(0,10))
    }).catch(e => { if (alive) setError((e as Error).message) })
    return () => { alive = false }
  }, [token])
  useEffect(() => {
    if (!activeId) return
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    async function poll() {
      try {
        const job = await store<Job>("staff/copilot/runs/" + activeId, {}, token)
        if (!alive) return
        setJobs(current => current.map(old => old.id === job.id ? job : old))
        if (job.state === "running") timer = setTimeout(poll, 2500)
      } catch (e) { if (alive) setError((e as Error).message) }
    }
    timer = setTimeout(poll, 2500)
    return () => { alive = false; if (timer) clearTimeout(timer) }
  }, [activeId, token])
  async function send(message: string, confirmed?: Plan) {
    if (!message.trim() || lock.current || activeId) return
    lock.current = true
    setPending(true); setError("")
    try {
      const job = await store<Job | { redirect: string }>("staff/copilot/run", json({ message, key: confirmed?.key ?? crypto.randomUUID(), ...(confirmed ? {plan: confirmed.plan} : {}) }), token)
      if ("redirect" in job) { location.hash = job.redirect; return }
      setJobs(old => [job, ...old.filter(item => item.id !== job.id)].slice(0, 10))
      setInput(""); setPlan(null)
    } catch (e) { setError((e as Error).message) }
    finally { lock.current = false; setPending(false) }
  }
  async function ask(e: FormEvent) {
    e.preventDefault()
    if (!input.trim() || lock.current || activeId) return
    lock.current = true; setPending(true); setError(""); setPlan(null)
    try {
      const proposed = await store<Plan | {redirect: string}>("staff/copilot/plan", json({message: input, key: crypto.randomUUID()}), token)
      if ("redirect" in proposed) { location.hash = proposed.redirect; return }
      setPlan(proposed)
    } catch (e) { setError((e as Error).message) }
    finally { lock.current = false; setPending(false) }
  }
  return <section className="admin-copilot">
    <div className="copilot-hero"><Bot size={32} aria-hidden/><div><h2>RetailOps Admin Copilot</h2><p>Điều phối vận hành · OpenClaw + n8n</p></div>
      <a href="#/admin/workflows"><Workflow size={17} aria-hidden/> Workflow Center</a></div>
    <p className="copilot-intro">Chọn công việc hoặc nhập yêu cầu. Copilot đề xuất tác vụ bằng LLM khi được cấu hình, hoặc dùng quy tắc dự phòng. Câu nhập tự do có thể được gửi tới provider đã bật; chỉ nhập yêu cầu nghiệp vụ, không nhập thông tin cá nhân hay bí mật. Xác nhận phạm vi trước khi gọi OpenClaw. Báo cáo Telegram phải được duyệt.</p>
    <div className="copilot-actions">{actions.map(({icon: Icon,label,detail}) =>
      <button key={label} type="button" disabled={pending || !!activeId} onClick={() => {setPlan(null); void send(label)}}>
        <Icon size={22} aria-hidden/><strong>{label}</strong><small>{detail}</small></button>)}
      <a className="copilot-approval" href="#/admin/approvals"><Send size={22} aria-hidden/><strong>Gửi báo cáo Telegram</strong><small>Kiểm tra nội dung và đích trước khi gửi</small></a>
    </div>
    <form className="copilot-compose" onSubmit={ask}><label htmlFor="admin-copilot-query">Yêu cầu quản trị</label><div>
      <input id="admin-copilot-query" value={input} onChange={e=>{setInput(e.target.value); setPlan(null)}} maxLength={240} placeholder="Ví dụ: Kiểm tra hệ thống giúp tôi" required disabled={pending || !!activeId}/>
      <button className="button primary" disabled={pending || !!activeId || !input.trim()}><Send size={17} aria-hidden/> Phân tích</button>
    </div></form>
    {plan && <div className="copilot-job" role="status"><strong>{routingLabel(plan.routing)} — {tasks[plan.task]}</strong><p>{scopes[plan.task]}</p><button type="button" className="button primary" disabled={pending || !!activeId} onClick={()=>void send(canonical[plan.task], plan)}>Xác nhận thực thi</button> <button type="button" className="button secondary" disabled={pending} onClick={()=>setPlan(null)}>Hủy đề xuất</button></div>}
    {error && <p role="alert">{error} {activeId && <button type="button" className="button secondary" onClick={()=>location.reload()}>Tải lại trạng thái</button>}</p>}
    <div className="copilot-history" aria-live="polite">
      <h3>Tiến trình &amp; kết quả</h3>
      {!jobs.length && <p>Chưa có yêu cầu. Chọn một tác vụ để bắt đầu.</p>}
      {jobs.map(job => <article key={job.id} className="copilot-job">
        <div className="copilot-query">{tasks[job.result.task] || "Tác vụ quản trị"} · {routingLabel(job.result.routing)}</div>
        <div className="copilot-job-head"><strong>{job.state === "running" ? "Đang xử lý" : job.state === "succeeded" ? "Đã có kết quả" : "Chưa hoàn tất"}</strong><small>{formatDate(job.started_at)}</small></div>
        {job.state === "running" && <p role="status">{job.result.runner === "host_pending" ? "Đang chờ worker Windows nhận tác vụ…" : "Đã nhận tác vụ, đang gọi OpenClaw và công cụ. Trạng thái sẽ tự cập nhật."}</p>}
        {job.state === "failed" && !job.result.steps?.length && <p>Chưa xác nhận kết quả. Kiểm tra worker và lịch sử trước khi chạy lại.</p>}
        {job.result.steps?.map((step,i)=><div key={i} className="copilot-step"><span>{step.name}{step.detail && <small>{step.detail}</small>}</span><b data-state={step.status}>{step.status}</b></div>)}
        {job.result.execution_id && <p>n8n execution: <a href={"http://127.0.0.1:5678/workflow/RetailOpsDay3Master/executions/"+job.result.execution_id} target="_blank" rel="noreferrer">#{job.result.execution_id}</a></p>}
        {job.result.reports?.map(report=><p key={report.report_id}><a href={"#/admin/approvals?report="+report.report_id}>{names[report.agent] || report.agent} — mở bản nháp và duyệt</a></p>)}
        {job.result.qa_run_id && <p><a href="#/admin/qa">Mở Browser QA &amp; Incident</a> · {job.result.qa_run_id}</p>}
        <small className="copilot-id">Run ID: {job.id}</small>
      </article>)}
    </div>
  </section>
}
