import { useState, type FormEvent } from "react"
import { store, useStore, json, vnd } from "./storeApi"
import { Load, OrderSummary, orderLabel, shortOrderId, orderDate, type OrderView } from "./RetailStore"

function nextActions(order: OrderView) {
  if (["completed", "cancelled", "expired"].includes(order.order_state)) return []
  const actions: Record<string, string[]> = {
    held: ["confirmed", "pending_payment"], pending_payment: ["confirmed"],
    confirmed: ["preparing"], preparing: ["shipping"], shipping: ["completed"],
  }
  const available = [...(actions[order.order_state] || [])]
    .filter(action => action !== "confirmed" || order.fulfillment === "pickup" || order.fee_accepted)
  if (order.status === "reserved") available.push("cancelled")
  if (order.fulfillment === "delivery" && ["held", "pending_payment"].includes(order.order_state)) available.unshift("quote")
  return available
}

function OrderActions({ order, refresh }: { order: OrderView; refresh: () => void }) {
  const actions = nextActions(order)
  const [action, setAction] = useState(actions[0] || "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const data = new FormData(event.currentTarget)
    try {
      if (action === "quote" && !String(data.get("fee") || "").trim()) throw new Error("Nhập phí giao rõ ràng, kể cả 0 nếu miễn phí")
      await store(`staff/order-management/${order.id}/${action}`, json({
        version: order.version, evidence: String(data.get("evidence")),
        ...(action === "quote" ? { shipping_fee_vnd: Number(data.get("fee")) } : {}),
      }))
      refresh()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  if (!actions.length) return <p>Đơn đã kết thúc, không còn thao tác xử lý.</p>
  return <>
    {order.fulfillment === "delivery" && !order.fee_accepted && ["held", "pending_payment"].includes(order.order_state) && <p>Khách cần chấp nhận phí giao trước khi xác nhận đơn.</p>}
    <form className="retail-form" onSubmit={submit}>
      <label>Thao tác<select name="action" value={action} disabled={busy} onChange={event => setAction(event.target.value)}>
        {actions.map(value => <option key={value} value={value}>{value === "quote" ? "Báo phí giao hàng" : orderLabel(value)}</option>)}
      </select></label>
      {action === "quote" && <label>Phí giao<input name="fee" type="number" min={0} max={9999999999} required disabled={busy}/></label>}
      <label>Căn cứ thao tác<input name="evidence" minLength={3} maxLength={240} required disabled={busy}/></label>
      <button className="button primary" disabled={busy}>Áp dụng thao tác</button>
    </form>
    {error && <p role="alert">{error}</p>}
  </>
}

export function CheckoutAdmin() {
  const [q, setQ] = useState(""), [state, setState] = useState("all"), [offset, setOffset] = useState(0)
  const [id, select] = useState(""), [revision, refresh] = useState(0)
  const rows = useStore<(OrderView & { email: string })[]>(`staff/order-management?q=${encodeURIComponent(q)}&state=${state}&offset=${offset}`, "", revision)
  const detail = useStore<OrderView>(id ? `staff/order-management/${id}` : "", "", revision)
  return <section className="retail-panel"><h2>Xử lý đơn hàng</h2>
    <div className="retail-form">
      <label>Tìm mã đơn, email, người nhận<input value={q} onChange={event => { setQ(event.target.value); setOffset(0) }}/></label>
      <label>Trạng thái<select value={state} onChange={event => { setState(event.target.value); setOffset(0) }}>
        {["all", "held", "pending_payment", "confirmed", "preparing", "shipping", "completed", "cancelled", "expired"].map(value => <option key={value} value={value}>{value === "all" ? "Tất cả" : orderLabel(value)}</option>)}
      </select></label>
    </div>
    <Load result={rows}>{orders => <>
      {!orders.length ? <p>Không có đơn phù hợp.</p> : <>
        <p className="retail-table-hint">Cuộn ngang để xem đủ cột trên màn hình nhỏ.</p>
        <div className="retail-table-wrap" role="region" aria-label="Danh sách đơn hàng" tabIndex={0}>
          <table className="retail-order-table"><thead><tr>
            <th>Mã đơn</th><th>Ngày đặt</th><th>Khách hàng</th><th>Tiền hàng</th><th>Trạng thái</th><th>Thanh toán</th><th>Thao tác</th>
          </tr></thead><tbody>{orders.map(order => <tr key={order.id}>
            <td>{shortOrderId(order.id)}</td><td>{orderDate(order.created_at)}</td><td>{order.email}</td>
            <td>{vnd(order.total_vnd)}</td><td>{orderLabel(order.order_state)}</td><td>{orderLabel(order.payment_state)}</td>
            <td><button className="button secondary" onClick={() => select(order.id)}>Chi tiết / xử lý</button></td>
          </tr>)}</tbody></table>
        </div>
      </>}
      <div className="retail-actions">
        <button className="button secondary" disabled={!offset} onClick={() => setOffset(offset - 30)}>Trang trước</button>
        <span>Trang {offset / 30 + 1} · {orders.length} đơn</span>
        <button className="button secondary" disabled={orders.length < 30} onClick={() => setOffset(offset + 30)}>Trang sau</button>
      </div>
    </>}</Load>
    {id && <Load result={detail}>{order => <>
      <OrderSummary order={order}/>
      <OrderActions key={`${order.id}-${order.version}`} order={order} refresh={() => refresh(value => value + 1)}/>
    </>}</Load>}
  </section>
}
