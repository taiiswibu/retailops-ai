import { useEffect, useRef, useState, type FormEvent } from "react"
import { MessageCircle, Send } from "lucide-react"
import { store, json, label, vnd, type Product } from "./storeApi"
import { orderLabel } from "./RetailStore"
import { Dialog } from "./ui"
import { formatDate } from "./ui/formatters"

type Reply = {
  answer: string; items: Product[]; mode: "local" | "llm_tools"; provider: string | null; model: string | null
  as_of: string; fallback: string | null
  citations: { title: string; version: number; source: string; href: string }[]
  orders: { id: string; total_vnd: number; order_state: string; payment_state: string; shipping_state: string }[]
}
type Turn = { question: string; reply: Reply }

export function ShoppingChat() {
  const [open, setOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = () => setOpen(false)
    window.addEventListener("hashchange", close)
    return () => window.removeEventListener("hashchange", close)
  }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }) }, [turns, busy])
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const question = String(new FormData(form).get("question") || "").trim()
    if (!question || busy) return
    setBusy(true); setError("")
    try {
      const reply = await store<Reply>("support", json({ message: question }))
      setTurns(current => [...current, { question, reply }].slice(-6))
      form.reset()
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <aside className="shopping-widget" aria-label="Trợ lý mua hàng">
    <Dialog open={open} title="Trợ lý mua hàng" onClose={() => setOpen(false)}><section className="shopping-chat" aria-label="Cửa sổ trợ lý mua hàng">
      <div className="shopping-messages" role="log" aria-live="polite">
        <p>Tôi có thể tìm hàng theo ngân sách, so sánh và tra giá/tồn. Thử “Gợi ý sản phẩm dưới 30k”.</p>
        <p className="shopping-note">Giá và tồn có thể thay đổi. DEMO dùng dữ liệu mô phỏng. Phiên chat giữ tối đa 6 lượt trong cửa sổ này.</p>
        {turns.map(({ question, reply }, index) => <div className="shopping-turn" key={index}>
          <p className="shopping-question">{question}</p>
          <p className="shopping-answer">{reply.answer}</p>
          <details className="shopping-mode"><summary>Thông tin tra cứu · {formatDate(reply.as_of)}</summary>{reply.mode === "llm_tools" ? `${reply.provider} · ${reply.model} chọn công cụ; trả lời từ dữ liệu` : "Tra cứu quy tắc từ catalog"}
            {reply.fallback === "groq" && " · Dự phòng Groq"}</details>
          <div className="shopping-products">{reply.items.map(item => <a className="shopping-product" key={item.id}
            href={`#/store/products/${item.id}`}>
            {item.image_url ? <img src={item.image_url} alt={label(item)} loading="lazy" onError={e => { e.currentTarget.hidden = true }} /> : <span>Chưa có ảnh</span>}
            <div><strong>{label(item)}</strong><span>{[item.brand, item.package].filter(Boolean).join(" · ")}</span>
              <b>{item.sale_vnd !== null ? vnd(item.sale_vnd) : "Chưa có giá bán duyệt"}</b>
              <span>{item.can_order ? `Còn ${item.available} ${item.stock_unit || "sản phẩm"}` : `Chưa thể mua · tồn khả dụng ${item.available}`}</span>
              <span>Xem chi tiết →</span></div>
          </a>)}</div>
          {reply.orders.map(o => <p key={o.id}><a href="#/store/orders">Đơn {o.id}</a> · Tiền hàng {vnd(o.total_vnd)} · {orderLabel(o.order_state)} · {orderLabel(o.payment_state)} · {orderLabel(o.shipping_state)}</p>)}
          {!!reply.citations.length && <details><summary>Nguồn ({reply.citations.length})</summary><ul>{reply.citations.map((c,i) =>
            <li key={i}><a href={c.href}>{c.title}</a> · v{c.version} · {c.source}</li>)}</ul></details>}
        </div>)}
        {busy && <p role="status">Đang tra cứu…</p>}
        {error && <p role="alert">{error}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={ask}><label htmlFor="shopping-question">Bạn cần tìm gì?</label>
        <div><input id="shopping-question" name="question" required maxLength={400} placeholder="Tên sản phẩm, ngân sách, đơn của tôi…" disabled={busy} />
          <button className="button primary" disabled={busy}><Send size={18} aria-hidden /><span>Gửi</span></button></div></form>
    </section></Dialog>
    <button className="button primary shopping-launcher" onClick={() => setOpen(true)} aria-expanded={open} aria-haspopup="dialog">
      <MessageCircle size={22} aria-hidden /><span>Hỏi trợ lý</span></button>
  </aside>
}
