import { useEffect, useRef, useState, type FormEvent } from "react"
import { MessageCircle, Send, ShoppingBasket } from "lucide-react"
import { store, json, label, vnd, type Product } from "./storeApi"
import { orderLabel } from "./RetailStore"
import { Dialog } from "./ui"
import { formatDate } from "./ui/formatters"

type Reply = {
  answer: string; items: Product[]; mode: "local" | "llm_tools"; provider: string | null; model: string | null
  as_of: string; fallback: string | null
  intent?: string; next_action?: "cart" | "orders" | "account" | null; suggested_quantity?: number
  agent_status?: "local" | "planned" | "reviewed" | "limited"
  skills?: string[]
  citations: { title: string; version: number; source: string; href: string }[]
  orders: { id: string; total_vnd: number; order_state: string; payment_state: string; shipping_state: string }[]
}
type Turn = { question: string; reply: Reply }
const skillLabels: Record<string, string> = {
  conversation: "Hội thoại", product_advisor: "Tư vấn sản phẩm", product_search: "Tìm sản phẩm",
  comparison: "So sánh", budget_planner: "Ngân sách", cart_assistant: "Giỏ hàng",
  order_support: "Đơn hàng", store_policy: "Chính sách cửa hàng",
}

export function ShoppingChat({ onAdd }: { onAdd: (item: Product, quantity: number) => Promise<void> }) {
  const [open, setOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [pending, setPending] = useState("")
  const [adding, setAdding] = useState(false)
  const [cartNotice, setCartNotice] = useState("")
  const requestLock = useRef(false)
  const cartLock = useRef(false)
  const input = useRef<HTMLInputElement>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = () => setOpen(false)
    window.addEventListener("hashchange", close)
    return () => window.removeEventListener("hashchange", close)
  }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }) }, [turns, busy])
  async function send(question: string) {
    question = question.trim()
    if (!question || requestLock.current) return
    requestLock.current = true
    setBusy(true); setPending(question); setError(""); setCartNotice("")
    try {
      const reply = await store<Reply>("support", json({ message: question }))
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
  return <aside className="shopping-widget" aria-label="Trợ lý mua hàng">
    <Dialog open={open} title="Trợ lý mua hàng" onClose={() => setOpen(false)}><section className="shopping-chat" aria-label="Cửa sổ trợ lý mua hàng">
      <div className="shopping-messages" role="log" aria-live="polite">
        <p>Chào bạn! Mình là trợ lý mua hàng RetailOps. Bạn cần món ăn, đồ uống hay muốn kiểm tra đơn hàng?</p>
        <p className="shopping-note">Giá và tồn được tra lại khi mua. DEMO dùng giá/tồn mô phỏng. Mình giữ tối đa 6 lượt chat trong cửa sổ này.</p>
        <div className="shopping-suggestions" aria-label="Gợi ý câu hỏi">
          {["Tui đói bụng, ăn gì?", "Tìm nước ngọt", "Gợi ý sản phẩm dưới 30k", "So sánh Pepsi với 7Up", "Đơn của tôi", "Xem giỏ hàng"].map(question =>
            <button key={question} type="button" className="button secondary" disabled={busy} onClick={() => void send(question)}>{question}</button>)}
        </div>
        {turns.map(({ question, reply }, index) => <div className="shopping-turn" key={index}>
          <p className="shopping-question">{question}</p>
          <p className="shopping-answer">{reply.answer}</p>
          {(reply.items.length > 0 || reply.orders.length > 0 || reply.citations.length > 0 || reply.mode === "llm_tools" || reply.agent_status === "limited") && <details className="shopping-mode"><summary>Thông tin tra cứu · {formatDate(reply.as_of)}</summary>{reply.mode === "llm_tools" ? `${reply.provider} · ${reply.model} · ${reply.agent_status === "reviewed" ? "Lập kế hoạch và đánh giá kết quả" : "Lập kế hoạch theo ngữ cảnh"}` : reply.agent_status === "limited" ? "AI chưa sẵn sàng; tra cứu cơ bản" : "Xử lý local từ dữ liệu"}
            {reply.fallback === "groq" && " · Dự phòng Groq"}
            {!!reply.skills?.length && <p>Kỹ năng: {reply.skills.map(skill => skillLabels[skill] || skill).join(" · ")}</p>}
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
              {item.can_order && <button type="button" className="button secondary shopping-add" disabled={adding || quantity > item.available}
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
        {busy && <p role="status">Đang tra cứu…</p>}
        {cartNotice && <p role="status">{cartNotice} <a href="#/store/cart">Mở giỏ hàng</a></p>}
        {error && <p role="alert">{error}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={ask}><label htmlFor="shopping-question">Bạn cần tìm gì?</label>
        <div><input ref={input} id="shopping-question" name="question" required maxLength={400} placeholder="Tên sản phẩm, ngân sách, đơn của tôi…" disabled={busy} />
          <button className="button primary" disabled={busy}><Send size={18} aria-hidden /><span>Gửi</span></button></div></form>
    </section></Dialog>
    <button className="button primary shopping-launcher" onClick={() => setOpen(true)} aria-expanded={open} aria-haspopup="dialog">
      <MessageCircle size={22} aria-hidden /><span>Hỏi trợ lý</span></button>
  </aside>
}
