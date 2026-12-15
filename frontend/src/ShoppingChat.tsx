import { useEffect, useRef, useState, type FormEvent } from "react"
import { MessageCircle, Send, ShoppingBasket, Sparkles, Search, Wallet, GitCompare, Package } from "lucide-react"
import { store, json, label, vnd, type Product } from "./storeApi"
import { orderLabel } from "./RetailStore"
import { Dialog } from "./ui"
import { formatDate } from "./ui/formatters"

type ConversationItem = { id: string; kind: string; label: string; max_vnd: number | null }
export type ShoppingReply = {
  personalization?: { engine: string; memories_used: number; sources?: string[] }
  memory_proposal?: ConversationItem
  answer: string; items: Product[]; mode: "local" | "llm_tools"; provider: string | null; model: string | null
  as_of: string; fallback: string | null
  intent?: string; next_action?: "cart" | "orders" | "account" | null; suggested_quantity?: number
  agent_status?: "local" | "planned" | "reviewed" | "limited"
  skills?: string[]
  retrieval?: { mode: string; model?: string; query_cache_hit?: boolean; embedded_documents?: number; semantic_matches?: number; retrieval_ms?: number; reason?: string }[]
  citations: { title: string; version: number; source: string; href: string }[]
  orders: { id: string; total_vnd: number; order_state: string; payment_state: string; shipping_state: string }[]
}
type Turn = { question: string; reply: ShoppingReply }
const skillLabels: Record<string, string> = {
  conversation: "Hội thoại", product_advisor: "Tư vấn sản phẩm", product_search: "Tìm sản phẩm",
  comparison: "So sánh", budget_planner: "Ngân sách", cart_assistant: "Giỏ hàng",
  order_support: "Đơn hàng", store_policy: "Chính sách cửa hàng",
}

type Memory = {
  enabled: boolean; limit: number; items: { id: string; name: string | null; name_vi: string | null }[]
  conversation_limit?: number; conversation_items?: ConversationItem[]
}

function memoryLabel(item: ConversationItem) {
  return item.max_vnd === null ? item.label : `${item.label} · Tối đa ${vnd(item.max_vnd)}`
}

export function MemoryProposal({ proposal, busy, decide }: {
  proposal: ConversationItem; busy: boolean; decide: (accepted: boolean) => void
}) {
  return <div className="shopping-memory-proposal">
    <strong>{memoryLabel(proposal)}</strong>
    <div>
      <button type="button" className="button primary" disabled={busy} onClick={() => decide(true)}>Xác nhận lưu</button>
      <button type="button" className="button secondary" disabled={busy} onClick={() => decide(false)}>Từ chối</button>
    </div>
  </div>
}

export function ShoppingChat({ onAdd, signedIn }: { onAdd: (item: Product, quantity: number) => Promise<void>; signedIn: boolean }) {
  const [open, setOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [pending, setPending] = useState("")
  const [adding, setAdding] = useState(false)
  const [cartNotice, setCartNotice] = useState("")
  const [memory, setMemory] = useState<Memory | null>(null)
  const [memoryBusy, setMemoryBusy] = useState(false)
  const [memoryNotice, setMemoryNotice] = useState("")
  const [budget, setBudget] = useState("")
  const memoryLock = useRef(false)
  const requestLock = useRef(false)
  const cartLock = useRef(false)
  const input = useRef<HTMLInputElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const latestTurn = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = () => setOpen(false)
    window.addEventListener("hashchange", close)
    return () => window.removeEventListener("hashchange", close)
  }, [])
  useEffect(() => {
    if (!open) return
    if (busy) end.current?.scrollIntoView({ block: "nearest" })
    else latestTurn.current?.scrollIntoView({ block: "start" })
  }, [open, turns, busy])
  useEffect(() => {
    if (!open || !signedIn) return
    const signal = new AbortController()
    store<Memory>("memory", { signal: signal.signal }).then(value => { if (!signal.signal.aborted) setMemory(value) }, failure => { if (!signal.signal.aborted) setError(failure.message) })
    return () => signal.abort()
  }, [open, signedIn])
  async function changeMemory(path: string, options: RequestInit, notice?: string) {
    if (memoryLock.current || requestLock.current) return
    memoryLock.current = true; setMemoryBusy(true); setError(""); setMemoryNotice("")
    try {
      const next = await store<Memory>(path, options)
      setMemory(next)
      if (!next.enabled || notice || path === "memory/items") {
        setTurns(current => current.map(turn => ({ ...turn, reply: { ...turn.reply, memory_proposal: undefined } })))
      }
      if (notice) setMemoryNotice(notice)
    }
    catch (e) { setError((e as Error).message) }
    finally { memoryLock.current = false; setMemoryBusy(false) }
  }
  async function send(question: string, personalized = false) {
    question = question.trim()
    if (!question || requestLock.current || memoryLock.current) return
    requestLock.current = true
    setBusy(true); setPending(question); setError(""); setCartNotice(""); setMemoryNotice("")
    try {
      const reply = personalized
        ? await store<ShoppingReply>("memory/recommendations", json({ max_vnd: budget.trim() ? Number(budget) : null }))
        : await store<ShoppingReply>("support", json({ message: question }))
      setTurns(current => [...current, { question, reply }].slice(-6))
      if (input.current) input.current.value = ""
    } catch (e) { setError((e as Error).message) }
    finally { requestLock.current = false; setPending(""); setBusy(false) }
  }
  function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void send(String(new FormData(event.currentTarget).get("question") || ""))
  }
  async function addItem(item: Product, quantity: number) {
    if (cartLock.current) return
    cartLock.current = true
    setAdding(true); setCartNotice("")
    try {
      await onAdd(item, quantity)
      setCartNotice(`Đã thêm ${quantity} × ${label(item)} vào giỏ. Bạn có thể kiểm tra giỏ trước khi đặt hàng.`)
    } catch (e) { setCartNotice((e as Error).message) }
    finally { cartLock.current = false; setAdding(false) }
  }
  const actions = { cart: { href: "#/store/cart", label: "Kiểm tra giỏ và đặt hàng" }, orders: { href: "#/store/orders", label: "Xem đơn của tôi" }, account: { href: "#/store/account", label: "Đăng nhập" } }
  const conversationItems = memory?.conversation_items ?? []
  return <aside className="shopping-widget" aria-label="Trợ lý mua hàng">
    <Dialog open={open} title="RetailOps Copilot" onClose={() => setOpen(false)}><section className="shopping-chat" aria-label="Cửa sổ trợ lý mua hàng">
      {signedIn && <details className="shopping-memory"><summary>Bộ nhớ cá nhân</summary>
        <p>Lưu sản phẩm yêu thích và sở thích mua sắm bạn xác nhận. Nội dung chat và lịch sử đơn hàng không được lưu vào bộ nhớ cá nhân.</p>
        {memory && <><button type="button" className="button secondary" disabled={busy || memoryBusy} onClick={() => { if (memory.enabled && !window.confirm("Tắt và xóa toàn bộ sở thích đã lưu?")) return; void changeMemory("memory", json({ enabled: !memory.enabled }, "PUT")) }}>{memory.enabled ? "Tắt và xóa bộ nhớ" : "Bật bộ nhớ cá nhân"}</button>
          {memory.enabled && <><p><strong>Sở thích từ hội thoại · {conversationItems.length}/{memory.conversation_limit ?? 20}</strong></p>
            {conversationItems.length > 0 ? <ul>{conversationItems.map(item => <li key={item.id}>{memoryLabel(item)} <button type="button" aria-label={`Xóa sở thích ${item.label}`} disabled={busy || memoryBusy} onClick={() => void changeMemory(`memory/conversation/${item.id}`, { method: "DELETE" })}>Xóa</button></li>)}</ul>
              : <p>Thử nhắn “Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ”.</p>}
            <p><strong>Sản phẩm yêu thích · {memory.items.length}/{memory.limit}</strong></p>
            {memory.items.length > 0 && <ul>{memory.items.map(item => <li key={item.id}>{item.name_vi || item.name || "Sản phẩm không còn công bố"} <button type="button" disabled={busy || memoryBusy} onClick={() => void changeMemory(`memory/preferences/${item.id}`, { method: "DELETE" })}>Xóa</button></li>)}</ul>}
            <button type="button" disabled={busy || memoryBusy || !(memory.items.length || conversationItems.length)} onClick={() => { if (window.confirm("Xóa tất cả sở thích và sản phẩm yêu thích?")) void changeMemory("memory/items", { method: "DELETE" }) }}>Xóa tất cả</button>
            <label>Ngân sách tối đa (VND) <input type="number" min="0" max="9999999999" step="1" value={budget} onChange={e => setBudget(e.target.value)} /></label>
            <button type="button" className="button secondary" disabled={busy || memoryBusy || !memory.items.length || (!!budget && (!Number.isSafeInteger(Number(budget)) || Number(budget)<0 || Number(budget)>9999999999))} onClick={() => void send("Gợi ý theo sản phẩm yêu thích" + (budget ? ` dưới ${budget} VND` : ""), true)}>Gợi ý từ sản phẩm yêu thích</button></>}
        </>}
      </details>}
      <div className="shopping-messages" role="log" aria-live="polite">
        {!turns.length && !pending && <div className="shopping-welcome">
          <span className="shopping-avatar"><Sparkles size={22} aria-hidden /></span>
          <div><strong>RetailOps Copilot</strong><span>Hôm nay bạn muốn mua gì?</span></div>
        </div>}
        {!turns.length && !pending && <div className="shopping-suggestions shopping-quick-grid" aria-label="Gợi ý câu hỏi">
          {[
            { icon: Search, title: "Tìm món phù hợp", question: "Gợi ý đồ ăn nhẹ khi xem phim" },
            { icon: Wallet, title: "Mua theo ngân sách", question: "Gợi ý sản phẩm dưới 30k" },
            { icon: GitCompare, title: "So sánh sản phẩm", question: "So sánh Pepsi với 7Up" },
            { icon: Package, title: "Kiểm tra đơn hàng", question: "Đơn của tôi" },
          ].map(({ icon: Icon, title, question }) =>
            <button key={question} type="button" disabled={busy} onClick={() => void send(question)}><Icon size={19} aria-hidden /><span>{title}</span></button>)}
        </div>}
        {turns.map(({ question, reply }, index) => <div className="shopping-turn" key={index} ref={index === turns.length - 1 ? latestTurn : undefined}>
          <p className="shopping-question">{question}</p>
          <div className="shopping-assistant-label"><Sparkles size={16} aria-hidden /> RetailOps</div>
          <p className="shopping-answer">{reply.answer}</p>
          {reply.personalization && <small>{reply.personalization.sources?.length
            ? `Sở thích bạn đã lưu · ${reply.personalization.sources.join(", ")}`
            : `Dựa trên ${reply.personalization.memories_used} sản phẩm yêu thích`}</small>}
          {memory?.enabled && index === turns.length - 1 && reply.memory_proposal && <MemoryProposal proposal={reply.memory_proposal} busy={busy || memoryBusy}
            decide={accepted => void changeMemory(`memory/conversation/${reply.memory_proposal?.id}/decision`, json({ accepted }), accepted ? "Đã lưu sở thích." : "Đã từ chối đề xuất.")} />}
          {(reply.items.length > 0 || reply.orders.length > 0 || reply.citations.length > 0 || reply.mode === "llm_tools" || reply.agent_status === "limited") && <details className="shopping-mode"><summary>Thông tin tra cứu · {reply.retrieval?.some(trace => trace.mode === "hybrid") ? "Hybrid RAG" : reply.mode === "llm_tools" ? "AI + Catalog" : "Catalog"} · {formatDate(reply.as_of)}</summary>{reply.mode === "llm_tools" ? `${reply.provider} · ${reply.model} · ${reply.agent_status === "reviewed" ? "Lập kế hoạch và đánh giá kết quả" : "Lập kế hoạch theo ngữ cảnh"}` : reply.agent_status === "limited" ? "AI chưa sẵn sàng; tra cứu cơ bản" : "Xử lý local từ dữ liệu"}
            {reply.fallback === "groq" && " · Dự phòng Groq"}
            {!!reply.skills?.length && <p>Kỹ năng: {reply.skills.map(skill => skillLabels[skill] || skill).join(" · ")}</p>}
            {reply.retrieval?.map((trace, index) => <p key={index}>{trace.mode === "hybrid" ? `Hybrid RAG · ${trace.semantic_matches ?? 0} kết quả ngữ nghĩa · ${trace.retrieval_ms ?? 0} ms · Cache ${trace.query_cache_hit ? "hit" : "miss"}` : "Tra cứu từ khóa PostgreSQL"}</p>)}
          </details>}
          <div className="shopping-products">{reply.items.map(item => {
            const quantity = reply.suggested_quantity ?? 1
            return <div className="shopping-product-card" key={item.id}>
              <a className="shopping-product" href={`#/store/products/${item.id}`}>
                {item.image_url ? <img src={item.image_url} alt={label(item)} loading="lazy" onError={e => { e.currentTarget.hidden = true }} /> : <span>Chưa có ảnh</span>}
                <div><strong>{label(item)}</strong><span>{[item.brand, item.package].filter(Boolean).join(" · ")}</span>
                  <b>{item.sale_vnd !== null ? vnd(item.sale_vnd) : "Chưa có giá bán duyệt"}</b>
                  <span>{item.can_order ? `Còn ${item.available} ${item.stock_unit || "sản phẩm"}` : "Chưa thể mua"}</span>
                  <span>Xem chi tiết →</span></div>
              </a>
              {memory?.enabled && <button type="button" className="button secondary" disabled={busy || memoryBusy || memory.items.some(pref => pref.id === item.id)} onClick={() => void changeMemory("memory/preferences", json({ product_id: item.id }))}>{memory.items.some(pref => pref.id === item.id) ? "Đã lưu sở thích" : "Lưu sở thích"}</button>}
              {item.can_order && <button type="button" className="button primary shopping-add" disabled={adding || quantity > item.available}
                onClick={() => void addItem(item, quantity)} aria-label={`Thêm ${quantity} vào giỏ: ${label(item)}`}>
                <ShoppingBasket size={16} aria-hidden />Thêm {quantity} vào giỏ</button>}
            </div>
          })}</div>
          {reply.next_action && actions[reply.next_action] && <p><a className="button secondary" href={actions[reply.next_action].href}>{actions[reply.next_action].label}</a></p>}
          {reply.orders.map(o => <p key={o.id}><a href="#/store/orders">Đơn {o.id}</a> · Tiền hàng {vnd(o.total_vnd)} · {orderLabel(o.order_state)} · {orderLabel(o.payment_state)} · {orderLabel(o.shipping_state)}</p>)}
          {!!reply.citations.length && <details><summary>Nguồn ({reply.citations.length})</summary><ul>{reply.citations.map((c,i) =>
            <li key={i}><a href={c.href}>{c.title}</a> · v{c.version} · {c.source}</li>)}</ul></details>}
        </div>)}
        {pending && <p className="shopping-question">{pending}</p>}
        {busy && <p role="status" className="shopping-loading"><Sparkles size={17} aria-hidden /> Đang tra cứu…</p>}
        {cartNotice && <p role="status">{cartNotice} <a href="#/store/cart">Mở giỏ hàng</a></p>}
        {memoryNotice && <p role="status">{memoryNotice}</p>}
        {error && <p role="alert">{error}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={ask}><label htmlFor="shopping-question">Hỏi về sản phẩm, giá và tồn kho</label>
        <div><input ref={input} id="shopping-question" name="question" required maxLength={400} placeholder="Tên sản phẩm, ngân sách, đơn của tôi…" disabled={busy} />
          <button className="button primary" disabled={busy}><Send size={18} aria-hidden /><span>Gửi</span></button></div></form>
    </section></Dialog>
    <button className="button primary shopping-launcher" onClick={() => setOpen(true)} aria-expanded={open} aria-haspopup="dialog">
      <MessageCircle size={22} aria-hidden /><span>Hỏi trợ lý</span></button>
  </aside>
}
