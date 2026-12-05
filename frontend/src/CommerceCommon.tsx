import { useEffect, useState } from "react"
import { commerce, dateTime, gbp, money, orderAmount, statusLabel, type OrderDetail } from "./commerceApi"

export function useCommerce<T>(path: string, token = "", revision = 0) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    const controller = new AbortController()
    setState({})
    commerce<T>(path, { signal: controller.signal }, token).then(
      data => setState({ data }),
      error => { if (!controller.signal.aborted) setState({ error: error.message }) },
    )
    return () => controller.abort()
  }, [path, token, revision])
  return state
}

export function Result<T>({ state, children }: {
  state: { data?: T; error?: string }; children: (data: T) => React.ReactNode
}) {
  if (state.error) return <p className="shop-feedback" role="alert">{state.error}</p>
  if (state.data === undefined) return <p className="shop-feedback" role="status">Đang tải…</p>
  return children(state.data)
}

export function OrderContents({ order, staff = false }: { order: OrderDetail; staff?: boolean }) {
  return <>
    <p className="shop-order-meta"><span className="shop-pill">{statusLabel[order.status]}</span> {dateTime(order.created_at)}</p>
    <p className="shop-code">{order.id}</p>
    <ul className="shop-rows">{order.items.map(item => <li key={item.sku}>
      <span>{item.description} <small>{item.quantity} × {item.price_vnd ? money(item.price_vnd, "VND") : gbp(item.price_gbp)}</small></span>
      <strong>{item.subtotal_vnd ? money(item.subtotal_vnd, "VND") : gbp(item.subtotal_gbp)}</strong>
    </li>)}</ul>
    <p className="shop-order-total">Tổng đặt hàng demo <strong>{orderAmount(order)}</strong></p>
    <h3>Lịch sử trạng thái</h3>
    <ol className="shop-rows">{order.events.map(event => <li key={event.id}>
      <span>{event.previous_status && `${statusLabel[event.previous_status]} → `}{statusLabel[event.status]}
        {staff && <small>{event.event_type} · {event.actor} · {event.processed_at ? "n8n đã xử lý" :
          `Chờ xử lý · ${event.attempts ?? 0} lượt`}{event.last_error && ` · ${event.last_error}`}</small>}</span>
      <time dateTime={event.created_at}>{dateTime(event.created_at)}</time>
    </li>)}</ol>
  </>
}
