import { useState, type FormEvent } from "react"
import { OrderContents, Result, useCommerce } from "./CommerceCommon"
import { CatalogAdmin } from "./CatalogAdmin"
import { OrderPager } from "./Storefront"
import { commerce, dateTime, gbp, json, money, orderAmount, statusLabel, type Order, type OrderDetail, type OrderStatus, type Ticket } from "./commerceApi"

export function StaffLogin({ onLogin }: { onLogin: (token: string, role: string) => void }) {
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true); setError("")
    const token = String(new FormData(event.currentTarget).get("token")).trim()
    try {
      const { role } = await commerce<{ role: string }>("staff/me", {}, token)
      onLogin(token, role)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="shop"><main className="shop-main"><section className="shop-panel shop-narrow">
    <a className="shop-return" href="#/store">← Cửa hàng demo</a>
    <h1>Đăng nhập nhân viên</h1>
    <form className="shop-stack" onSubmit={login}>
      <label>Mã Admin hoặc Manager<input type="password" name="token" required maxLength={512} autoComplete="off" /></label>
      <button className="button primary" disabled={busy}>{busy ? "Đang kiểm tra…" : "Vào quản trị"}</button>
    </form>{error && <p role="alert">{error}</p>}
  </section></main></div>
}

function StaffOrder({ token, id }: { token: string; id: string }) {
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const order = useCommerce<OrderDetail>(`staff/orders/${encodeURIComponent(id)}`, token, revision)
  async function action(path: string, request: RequestInit) {
    setBusy(true); setError(""); setNotice("")
    try {
      await commerce(path, request, token)
      setNotice("Đã cập nhật đơn hàng."); setRevision(value => value + 1)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="shop-panel">
    <a href="#/commerce-admin">← Danh sách đơn</a><h2>Chi tiết đơn sandbox</h2>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    <Result state={order}>{data => <>
      <OrderContents order={data} staff />
      <div className="shop-actions">{data.allowed_transitions.map(status => <button key={status} className="button secondary" disabled={busy}
        onClick={() => action(`staff/orders/${id}`, json("PATCH", { expected_status: data.status, status }))}>{statusLabel[status]}</button>)}</div>
      <div className="shop-actions">
        {data.events.filter(event => !event.processed_at && (event.attempts ?? 0) >= 6).map(event =>
          <button key={event.id} className="button secondary" disabled={busy}
            onClick={() => action(`staff/order-events/${event.id}/retry`, { method: "POST" })}>Xếp lại {event.event_type}</button>)}
        <button className="button secondary" disabled={busy} onClick={() => setRevision(revision + 1)}>Tải lại audit</button>
      </div>
    </>}</Result>
  </section>
}

function StaffOrders({ token }: { token: string }) {
  const [filters, setFilters] = useState({ q: "", status: "" })
  const [page, setPage] = useState(0)
  const params = new URLSearchParams({ q: filters.q, limit: "21", offset: String(page * 20) })
  if (filters.status) params.set("status", filters.status)
  const state = useCommerce<Order[]>(`staff/orders?${params}`, token)
  return <section className="shop-panel"><h2>Đơn hàng sandbox</h2>
    <form className="shop-filters" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      setFilters({ q: String(data.get("q")), status: String(data.get("status")) }); setPage(0)
    }}>
      <label>Mã đơn hoặc email<input name="q" maxLength={254} /></label>
      <label>Trạng thái<select name="status"><option value="">Tất cả</option>
        {Object.entries(statusLabel).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select></label><button className="button primary">Lọc đơn</button>
    </form>
    <Result state={state}>{items => <>
      {items.length ? <ul className="shop-rows">{items.slice(0, 20).map(order => <li key={order.id}>
        <span><a className="shop-code" href={`#/commerce-admin/orders/${order.id}`}>{order.id}</a>
          <small>{order.email} · {dateTime(order.created_at)} · {statusLabel[order.status]}</small></span>
        <strong>{orderAmount(order)}</strong></li>)}</ul> : <p>Chưa có đơn khớp bộ lọc.</p>}
      <OrderPager page={page} setPage={setPage} next={items.length > 20} />
    </>}</Result>
  </section>
}

function StaffCustomers({ token }: { token: string }) {
  const [page, setPage] = useState(0)
  const customers = useCommerce<{ id: string; email: string; created_at: string }[]>(
    `staff/customers?limit=21&offset=${page * 20}`, token)
  return <section className="shop-panel"><h2>Khách đăng ký</h2><Result state={customers}>{items => <>
    {items.length ? <ul className="shop-rows">{items.slice(0, 20).map(item => <li key={item.id}>
      <span>{item.email}</span><time>{dateTime(item.created_at)}</time></li>)}</ul> : <p>Chưa có khách đăng ký.</p>}
    <OrderPager page={page} setPage={setPage} next={items.length > 20} />
  </>}</Result></section>
}

function StaffTickets({ token }: { token: string }) {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const state = useCommerce<Ticket[]>(`staff/tickets?limit=21&offset=${page * 20}`, token, revision)
  async function resolve(id: string) {
    setBusy(true); setError("")
    try {
      await commerce(`staff/tickets/${id}/resolve`, { method: "POST" }, token)
      setRevision(value => value + 1)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="shop-panel"><h2>Yêu cầu hỗ trợ</h2>{error && <p role="alert">{error}</p>}
    <Result state={state}>{items => <>
      {items.length ? <ul className="shop-rows">{items.slice(0, 20).map(item => <li key={item.id}>
        <span>{item.message}<small>{item.email} · {dateTime(item.created_at)}</small></span>
        {item.resolved_at ? <span>Đã xử lý</span> : <button className="button secondary" disabled={busy}
          onClick={() => resolve(item.id)}>Đánh dấu đã xử lý</button>}
      </li>)}</ul> : <p>Chưa có yêu cầu.</p>}
      <OrderPager page={page} setPage={setPage} next={items.length > 20} />
    </>}</Result>
  </section>
}

type Analytics = {
  as_of: string; customers: number; tickets: number; avg_resolution_seconds: number | null
  orders: number; ordered_gbp: string; completed_gbp: string; average_order_gbp: string | null
  ordered_vnd: string; completed_vnd: string; average_order_vnd: string | null
  statuses: Partial<Record<OrderStatus, number>> | null
  top_items: { sku: string; description: string; quantity: number }[]
}

function StaffAnalytics({ token }: { token: string }) {
  const data = useCommerce<Analytics>("staff/analytics", token)
  return <section className="shop-panel"><h2>Sandbox Analytics</h2>
    <Result state={data}>{result => <>
      <p>Toàn bộ sandbox đến {dateTime(result.as_of)}. Đơn đã đặt gồm cả đơn hủy.</p>
      {!result.orders && <p>Chưa có dữ liệu đơn hàng.</p>}
      <dl className="shop-metrics">
        <div><dt>Đơn đã đặt</dt><dd>{result.orders}</dd></div>
        <div><dt>Giá trị đã đặt (GBP)</dt><dd>{gbp(result.ordered_gbp)}</dd></div>
        <div><dt>Giá trị hoàn thành (GBP)</dt><dd>{gbp(result.completed_gbp)}</dd></div>
        <div><dt>Trung bình mỗi đơn (GBP)</dt><dd>{result.average_order_gbp === null ? "—" : gbp(result.average_order_gbp)}</dd></div>
        <div><dt>Giá trị đã đặt (VND)</dt><dd>{money(result.ordered_vnd, "VND")}</dd></div>
        <div><dt>Giá trị hoàn thành (VND)</dt><dd>{money(result.completed_vnd, "VND")}</dd></div>
        <div><dt>Trung bình mỗi đơn (VND)</dt><dd>{result.average_order_vnd === null ? "—" : money(result.average_order_vnd, "VND")}</dd></div>
        <div><dt>Khách đăng ký</dt><dd>{result.customers}</dd></div>
        <div><dt>Yêu cầu hỗ trợ</dt><dd>{result.tickets}</dd></div>
        <div><dt>Thời gian xử lý trung bình</dt><dd>{result.avg_resolution_seconds === null ? "—" : `${result.avg_resolution_seconds} giây`}</dd></div>
      </dl>
      {result.statuses && <><h3>Trạng thái đơn</h3><ul className="shop-rows">{Object.entries(result.statuses).map(([status, count]) =>
        <li key={status}>{statusLabel[status as OrderStatus]} <strong>{count}</strong></li>)}</ul></>}
      <h3>Sản phẩm được đặt nhiều</h3>
      {result.top_items.length ? <ul className="shop-rows">{result.top_items.map(item => <li key={item.sku}>
        <span>{item.description} <small>{item.sku}</small></span><strong>{item.quantity}</strong></li>)}</ul> :
        <p>Chưa có sản phẩm trong đơn còn hiệu lực.</p>}
    </>}</Result>
  </section>
}

function PolicyEditor({ token }: { token: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("")
    const values = new FormData(event.currentTarget)
    const id = String(values.get("id"))
    try {
      const response = await commerce<{ version: number }>(`staff/knowledge/${encodeURIComponent(id)}`, json("PUT",
        { title: values.get("title"), keywords: values.get("keywords"), content: values.get("content") }), token)
      setNotice(`Đã phát hành chính sách ${id} phiên bản ${response.version}.`)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="shop-panel"><h2>Phiên bản chính sách demo</h2>
    <p>Chỉ nhập nội dung công khai. Dùng cùng mã để phát hành phiên bản mới.</p>
    <form className="shop-stack" onSubmit={publish}>
      <label>Mã tài liệu<input name="id" pattern="[a-z][a-z0-9\-]{1,39}" required /></label>
      <label>Tiêu đề<input name="title" minLength={3} maxLength={100} required /></label>
      <label>Từ khóa<input name="keywords" minLength={3} maxLength={200} required /></label>
      <label>Nội dung<textarea name="content" minLength={10} maxLength={1200} required /></label>
      <button className="button primary" disabled={busy}>Phát hành phiên bản</button>
    </form>{error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
  </section>
}

export function CommerceAdmin({ token, role, path, logout }: { token: string; role: string; path: string; logout: () => void }) {
  const [, , page, id] = path.split("?")[0].split("/")
  return <div className="shop"><header className="shop-header"><div className="shop-header-inner">
    <a className="shop-brand" href="#/commerce-admin">RetailOps · Quản trị</a>
    <nav aria-label="Quản trị sandbox">
      <a href="#/commerce-admin">Đơn hàng</a><a href="#/commerce-admin/customers">Khách đăng ký</a>
      <a href="#/commerce-admin/tickets">Hỗ trợ</a><a href="#/commerce-admin/analytics">Analytics</a><a href="#/commerce-admin/catalog">Dữ liệu sản phẩm</a>
      {role === "admin" && <a href="#/commerce-admin/policies">Chính sách</a>}
    </nav>
  </div></header><main className="shop-main">
    <div className="shop-heading"><h1>Vận hành cửa hàng demo</h1>
      <div className="shop-actions"><a href="#/overview">Dashboard lịch sử</a><a href="#/store">Cửa hàng</a>
        <button className="button secondary" onClick={logout}>Đăng xuất</button></div>
    </div>
    {!page && <StaffOrders token={token} />}
    {page === "orders" && id && <StaffOrder key={id} token={token} id={id} />}
    {page === "customers" && <StaffCustomers token={token} />}
    {page === "tickets" && <StaffTickets token={token} />}
    {page === "analytics" && <StaffAnalytics token={token} />}
    {page === "catalog" && <CatalogAdmin token={token} admin={role === "admin"} />}
    {page === "policies" && (role === "admin" ? <PolicyEditor token={token} /> : <p role="alert">Cần quyền Admin.</p>)}
  </main></div>
}
