import { useState, type FormEvent } from "react"
import { store, useStore, json, vnd } from "./storeApi"
import { Load, OrderSummary, orderLabel, orderIdText, orderDate, type OrderView } from "./RetailStore"
import { BusinessId, Drawer, StatusBadge, TableRegion } from "./ui"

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

function PaymentActions({order,refresh}:{order:OrderView;refresh:()=>void}) {
  const [key] = useState(()=>crypto.randomUUID()), [busy,setBusy]=useState(false), [error,setError]=useState("")
  const eligible=order.payment_method==="cod"&&order.payment_state!=="paid"&&["shipping","completed"].includes(order.order_state)
  return <>{eligible&&<form className="retail-form retail-payment-form" onSubmit={async e=>{
    e.preventDefault();setBusy(true);setError("");const data=new FormData(e.currentTarget)
    try {await store(`staff/payments/orders/${order.id}/cod`,json({key,version:order.version,amount_vnd:Number(data.get("amount_vnd")),reference:String(data.get("reference")),evidence:String(data.get("receipt_evidence"))}));refresh()}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }}><h3>Ghi nhận thu tiền COD</h3><p>Chỉ xác nhận khi đã nhận đủ tiền và có chứng từ. Giao thành công không tự ghi nhận thanh toán.</p>
    <label>Số tiền đã thu (VND)<input name="amount_vnd" type="number" required min={1} step={1} defaultValue={order.total_vnd+(order.shipping_fee_vnd||0)} disabled={busy}/></label>
    <label>Mã chứng từ thu tiền<input name="reference" required minLength={3} maxLength={100} pattern="[A-Za-z0-9][A-Za-z0-9._/-]+" disabled={busy}/></label>
    <label>Căn cứ thu tiền<input name="receipt_evidence" required minLength={3} maxLength={240} disabled={busy}/></label>
    <label><input type="checkbox" required disabled={busy}/>Tôi xác nhận đã thu đủ tiền theo chứng từ.</label>
    <button className="button primary" disabled={busy}>Xác nhận đã thu tiền</button>
  </form>}{order.payment_method==="vnpay"&&<button disabled={busy} onClick={async()=>{setBusy(true);try{await store(`staff/payments/orders/${order.id}/reconcile`,{method:"POST"});refresh()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>Đối soát VNPAY Sandbox</button>}{error&&<p role="alert">{error}</p>}</>
}

export function CheckoutAdmin() {
  const query = new URLSearchParams(location.hash.split('?')[1])
  const [q, setQ] = useState(query.get('q') || ""), [state, setState] = useState(query.get('state') || "all"), [offset, setOffset] = useState(0)
  const [id, select] = useState(""), [revision, refresh] = useState(0)
  const rows = useStore<(OrderView & { email: string })[]>(`staff/order-management?q=${encodeURIComponent(q)}&state=${state}&offset=${offset}`, "", revision)
  const totals = useStore<{environment:string;collected_vnd:number;outstanding_vnd:number;awaiting_fee_orders:number;review_required:number;scope:string;as_of:string}>("staff/payments/summary", "", revision)
  const detail = useStore<OrderView>(id ? `staff/order-management/${id}` : "", "", revision)
  return <section className="retail-panel"><h2>Xử lý đơn hàng</h2>
    <Load result={totals}>{t=><section aria-label="Thống kê thanh toán"><strong>{t.environment} · Thanh toán VND</strong><p>Đã thu: {vnd(t.collected_vnd)} · Chưa thu: {vnd(t.outstanding_vnd)} · Chờ phí: {t.awaiting_fee_orders} đơn · Cần kiểm tra: {t.review_required}</p><p>{t.scope} · Cập nhật {orderDate(t.as_of)}</p></section>}</Load>
    <div className="retail-form">
      <label>Tìm mã đơn, email, người nhận<input value={q} onChange={event => { setQ(event.target.value); setOffset(0) }}/></label>
      <label>Trạng thái<select value={state} onChange={event => { setState(event.target.value); setOffset(0) }}>
        {["all", "held", "pending_payment", "confirmed", "preparing", "shipping", "completed", "cancelled", "expired"].map(value => <option key={value} value={value}>{value === "all" ? "Tất cả" : orderLabel(value)}</option>)}
      </select></label>
    </div>
    <Load result={rows}>{orders => <>
      {!orders.length ? <p>Không có đơn phù hợp.</p> : <>
        <p className="retail-table-hint">Cuộn ngang để xem đủ cột trên màn hình nhỏ.</p>
        <TableRegion label="Danh sách đơn hàng">
          <table className="retail-order-table"><thead><tr>
            <th>Mã đơn</th><th>Ngày đặt</th><th>Khách hàng</th><th>Tiền hàng</th><th>Phí giao</th><th>Trạng thái</th><th>Thanh toán</th><th>Thao tác</th>
          </tr></thead><tbody>{orders.map(order => <tr key={order.id}>
            <td><BusinessId value={orderIdText(order.id)} /></td><td>{orderDate(order.created_at)}</td><td>{order.email}</td>
            <td>{vnd(order.total_vnd)}</td><td>{order.shipping_fee_vnd == null ? 'Chưa báo phí' : <>{vnd(order.shipping_fee_vnd)}<br/><small>{order.fee_accepted ? 'Đã chấp nhận' : 'Chờ khách chấp nhận'}</small></>}</td><td><StatusBadge domain="order" value={order.order_state} /></td><td>{orderLabel(order.payment_method)}<br/><StatusBadge domain="payment" value={order.payment_state} /></td>
            <td><button className="button secondary" onClick={() => select(order.id)}>Chi tiết / xử lý</button></td>
          </tr>)}</tbody></table>
        </TableRegion>
      </>}
      <div className="retail-actions">
        <button className="button secondary" disabled={!offset} onClick={() => setOffset(offset - 30)}>Trang trước</button>
        <span>Trang {offset / 30 + 1} · {orders.length} đơn</span>
        <button className="button secondary" disabled={orders.length < 30} onClick={() => setOffset(offset + 30)}>Trang sau</button>
      </div>
    </>}</Load>
    {id && <Drawer open title="Chi tiết và xử lý đơn hàng" onClose={() => select("")}><Load result={detail}>{order => <>
      <OrderSummary order={order}/>
      <PaymentActions key={`payment-${order.id}-${order.version}`} order={order} refresh={()=>refresh(value=>value+1)}/>
      <OrderActions key={`${order.id}-${order.version}`} order={order} refresh={() => refresh(value => value + 1)}/>
    </>}</Load></Drawer>}
  </section>
}
