import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Package, Search, ShoppingBasket, Store as StoreIcon } from "lucide-react"
import { store, useStore, vnd, json, label, type Account, type Facets, type Product, type Order, type Result, type Term } from "./storeApi"
import { AdminPortal as RetailAdmin } from "./AdminPortal"
import "./retail.css"

type Cart = { key: string; lines: { item: Product; quantity: number }[] }
const emptyCart = (): Cart => ({ key: crypto.randomUUID(), lines: [] })
export const staffRoute = /^\/(?:admin|commerce-admin|overview|automation|forecast|rfm|sales|customers|quality)(?:[/?]|$)/

export function Load<T>({ result, children }: { result: { data?: T; error?: string }; children: (data: T) => ReactNode }) {
  if (result.error) return <p role="alert" className="retail-alert">{result.error}</p>
  if (result.data === undefined) return <p role="status">Đang tải…</p>
  return <>{children(result.data)}</>
}

export function Terms({ items = [], tree = false }: { items?: Term[]; tree?: boolean }) {
  if (!tree) return <>{items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</>
  const nested = (parent: string | null, depth: number): ReactNode[] => items
    .filter(item => (item.parent_id ?? null) === parent)
    .flatMap(item => [
      <option key={item.id} value={item.id}>{"— ".repeat(depth)}{item.name}</option>,
      ...nested(item.id, depth + 1),
    ])
  return <>{nested(null, 0)}</>
}

function Photo({ item }: { item: Product }) {
  const [failed, fail] = useState(false)
  useEffect(() => fail(false), [item.image_url])
  const allowed = item.image_url?.startsWith("https://images.openfoodfacts.org/") || item.image_checked_at
  return <div className="retail-photo">{item.image_url && allowed && !failed ?
    <img src={item.image_url} alt={label(item)} loading="lazy" referrerPolicy="no-referrer" onError={() => fail(true)} />
    : <div><Package aria-hidden size={38} /><small>Chưa có ảnh sản phẩm</small></div>}</div>
}

function Price({ item }: { item: Product }) {
  return <div className="retail-price">
    {item.sale_vnd ? <strong>{vnd(item.sale_vnd)}</strong> : <span>Chưa có giá bán</span>}
    {item.reference_vnd && <small>Tham chiếu {vnd(item.reference_vnd)}{item.price_observed_on && ` · ${item.price_observed_on}`}</small>}
  </div>
}

function Listings({ add }: { add: (product: Product) => void }) {
  const [filter, setFilter] = useState({ q: "", category: "", brand: "", offset: 0 })
  const facets = useStore<Facets>("facets")
  const params = new URLSearchParams({ q: filter.q, offset: String(filter.offset), limit: "12" })
  if (filter.category) params.set("category", filter.category)
  if (filter.brand) params.set("brand", filter.brand)
  const listing = useStore<Result<Product>>(`products?${params}`)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setFilter({ q: String(data.get("q")), category: String(data.get("category")), brand: String(data.get("brand")), offset: 0 })
  }
  return <>
    <section className="retail-hero"><StoreIcon size={26} aria-hidden /><h1>Gian hàng siêu thị mini</h1>
      <p>Kiểm tra giá bán, quy cách và nguồn trước khi đặt giữ hàng.</p></section>
    <form className="retail-filters" onSubmit={submit}>
      <label>Sản phẩm<input name="q" placeholder="Tên, thương hiệu, SKU hoặc barcode" maxLength={120} /></label>
      <label>Danh mục<select name="category"><option value="">Tất cả</option><Terms items={facets.data?.categories} tree /></select></label>
      <label>Thương hiệu<select name="brand"><option value="">Tất cả</option><Terms items={facets.data?.brands} /></select></label>
      <button className="button primary"><Search size={16} /> Tìm kiếm</button>
    </form>
    <Load result={listing}>{page => <>
      {!page.items.length && <p className="retail-empty">Chưa có dữ liệu sản phẩm phù hợp.</p>}
      <div className="retail-grid">{page.items.map(item => <article key={item.id} className="retail-card">
        <a href={`#/store/products/${item.id}`}><Photo item={item} /><h2>{label(item)}</h2></a>
        <p>{[item.brand, item.package].filter(Boolean).join(" · ") || item.sku}</p><Price item={item} />
        {item.can_order ? <button className="button primary" onClick={() => add(item)}>Thêm vào giỏ</button> :
          <a href={`#/store/products/${item.id}`}>Xem thông tin</a>}
      </article>)}</div>
      <div className="retail-actions">
        {filter.offset > 0 && <button className="button secondary" onClick={() => setFilter({ ...filter, offset: filter.offset - 12 })}>Trang trước</button>}
        {page.has_more && <button className="button secondary" onClick={() => setFilter({ ...filter, offset: filter.offset + 12 })}>Trang sau</button>}
      </div>
    </>}</Load>
  </>
}

function Detail({ id, add }: { id: string; add: (product: Product) => void }) {
  return <Load result={useStore<Product>(`products/${encodeURIComponent(id)}`)}>{item => <section className="retail-detail">
    <Photo key={item.id} item={item} /><div><a href="#/store">← Danh mục</a><h1>{label(item)}</h1>
      <p>{[item.brand, item.category, item.package].filter(Boolean).join(" · ")}</p>
      <Price item={item} />
      {item.name_vi && <p>Tên gốc: {item.name} · {item.name_vi_origin === "editorial_translation" ? "Tên Việt được biên tập/dịch từ dữ liệu nguồn; chưa được hãng xác nhận." : "Tên Việt do nguồn cung cấp."}</p>}
      {!!item.quality_warnings?.length && <p>{item.quality_warnings.join(" ")}</p>}
      <p>{item.description}</p>
      <p>SKU {item.sku}{item.barcode && ` · Barcode ${item.barcode}`}</p>
      <p>Nguồn <a href={item.source_item_url || item.source_url} rel="noreferrer" target="_blank">{item.source}</a> · {item.license}</p>
      {item.image_url?.startsWith("https://images.openfoodfacts.org/") && <p>
        Ảnh từ cộng đồng Open Food Facts · <a href="https://creativecommons.org/licenses/by-sa/3.0/" rel="noreferrer" target="_blank">CC BY-SA 3.0</a>
        {" · "}<a href={item.image_url} rel="noreferrer" target="_blank">Ảnh nguồn, giữ nguyên nội dung</a>
      </p>}
      <p>Thu thập ngày {item.observed_at.slice(0, 10)}</p>
      {item.reference_url && <p><a href={item.reference_url} rel="noreferrer" target="_blank">Quan sát giá tham chiếu</a></p>}
      {item.can_order ? <button className="button primary" onClick={() => add(item)}>Thêm vào giỏ</button> :
        <p>Chỉ xem thông tin. Đặt hàng cần giá bán đã duyệt và tồn thực chứng từ.</p>}
    </div></section>}</Load>
}

function SignIn({ refresh, account }: { refresh: () => void; account: Account | null }) {
  const [register, setRegister] = useState(false)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const data = Object.fromEntries(new FormData(event.currentTarget))
    try { await store(register ? "register" : "login", json(data)); refresh(); location.hash = "#/store/orders" }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  if (account) return <section className="retail-panel"><h1>Tài khoản</h1><p>{account.email}</p>
    <button className="button secondary" onClick={() => store("logout", { method: "POST" }).then(refresh, failure => setError(failure.message))}>Đăng xuất</button>
    {error && <p role="alert">{error}</p>}</section>
  return <section className="retail-panel retail-narrow"><h1>{register ? "Đăng ký" : "Đăng nhập"}</h1>
    <form className="retail-form" onSubmit={submit}>
      <label>Email<input name="email" type="email" required autoComplete="email" /></label>
      <label>Mật khẩu<input name="password" type="password" required minLength={12} maxLength={128}
        autoComplete={register ? "new-password" : "current-password"} /></label>
      <button className="button primary" disabled={busy}>{register ? "Tạo tài khoản" : "Đăng nhập"}</button>
    </form>
    <button className="button secondary" onClick={() => { setError(""); setRegister(!register) }}>
      {register ? "Quay lại đăng nhập" : "Tạo tài khoản mới"}</button>
    {error && <p role="alert">{error}</p>}
  </section>
}

function CartPage({ cart, change, account }: { cart: Cart; change: (cart: Cart) => void; account: Account | null }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit() {
    setBusy(true); setError("")
    try {
      await store("orders", json({ key: cart.key, items: cart.lines.map(l => ({ product_id: l.item.id, quantity: l.quantity })) }))
      change(emptyCart()); location.hash = "#/store/orders"
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="retail-panel"><h1>Giỏ hàng</h1>
    {!cart.lines.length ? <p>Giỏ chưa có sản phẩm.</p> :
      <><ul className="retail-rows">{cart.lines.map(line => <li key={line.item.id}><span>{label(line.item)} · {vnd(line.item.sale_vnd ?? 0)}</span>
        <label>Số lượng<input type="number" min={1} max={99} value={line.quantity} disabled={busy}
          onChange={e => { const n = Number(e.target.value); if (n >= 1 && n <= 99) change({ key: crypto.randomUUID(),
            lines: cart.lines.map(l => l.item.id === line.item.id ? { ...l, quantity: n } : l) }) }} /></label>
        <button className="button secondary" disabled={busy} onClick={() => change({ key: crypto.randomUUID(), lines: cart.lines.filter(l => l !== line) })}>Bỏ</button>
      </li>)}</ul>
      <p>Tạm tính <strong>{vnd(cart.lines.reduce((sum, l) => sum + (l.item.sale_vnd ?? 0) * l.quantity, 0))}</strong></p>
      <p>Hệ thống kiểm lại giá và tồn khi đặt giữ hàng. Hiện chưa thu tiền trực tuyến.</p>
      {account ? <button className="button primary" disabled={busy} onClick={submit}>Đặt giữ hàng</button> :
        <a href="#/store/account">Đăng nhập để đặt giữ hàng</a>}</>}
    {error && <p role="alert">{error}</p>}
  </section>
}

function Orders() {
  const [version, refresh] = useState(0)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const state = useStore<Order[]>("orders", "", version)
  async function cancel(id: string) {
    setBusy(true); setError("")
    try { await store(`orders/${id}/cancel`, { method: "POST" }); refresh(version + 1) }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="retail-panel"><h1>Đơn của tôi</h1>
    {error && <p role="alert">{error}</p>}
    <Load result={state}>{orders => orders.length ? <ul className="retail-rows">{orders.map(order => <li key={order.id}>
      <span>{order.id}<br /><strong>{vnd(order.total_vnd)}</strong> · {{reserved:"Đang giữ hàng",cancelled:"Đã hủy",expired:"Hết hạn giữ hàng",confirmed:"Đã xác nhận xuất"}[order.status]}{order.expires_at && order.status === "reserved" && ` · hết hạn ${new Date(order.expires_at).toLocaleString("vi-VN")}`}</span>
      {order.status === "reserved" && <button className="button secondary" disabled={busy} onClick={() => cancel(order.id)}>Hủy giữ hàng</button>}
    </li>)}</ul> : <p>Chưa có đơn hàng.</p>}</Load>
  </section>
}

function Support() {
  const [answer, setAnswer] = useState<{ answer: string; items: Product[] }>()
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setLoading(true)
    const form = new FormData(event.currentTarget)
    try { setAnswer(await store("support", json({ message: form.get("message"), max_vnd: form.get("budget") ? Number(form.get("budget")) : null }))) }
    catch (failure) { setError((failure as Error).message) }
    finally { setLoading(false) }
  }
  return <section className="retail-panel"><h1>Hỗ trợ mua hàng</h1>
    <form className="retail-form" onSubmit={ask}><label>Câu hỏi<textarea name="message" required maxLength={400} /></label>
      <label>Ngân sách tối đa VND <input type="number" name="budget" min={0} max={9999999999} /></label>
      <button className="button primary" disabled={loading}>Tra cứu catalog</button></form>
    {error && <p role="alert">{error}</p>}
    {answer && <div role="status"><p>{answer.answer}</p><ul className="retail-rows">{answer.items.map(item => <li key={item.id}>
      <span><a href={`#/store/products/${item.id}`}>{label(item)}</a><br />{item.source}</span><Price item={item} />
    </li>)}</ul></div>}
  </section>
}

export function RetailApp() {
  const [path, setPath] = useState(() => location.hash.slice(1))
  const [version, setVersion] = useState(0)
  const [notice, setNotice] = useState("")
  const [cart, setCart] = useState(emptyCart)
  const session = useStore<Account | null>("session", "", version)
  const account = session.data ?? null
  // Route changes keep the current browser session and the in-memory cart.
  useEffect(() => {
    const onHash = () => { setPath(location.hash.slice(1)); setNotice(""); window.scrollTo(0, 0) }
    window.addEventListener("hashchange", onHash)
    return () => window.removeEventListener("hashchange", onHash)
  }, [])
  const route = path.split("?")[0]
  const id = route.match(/^\/store\/products\/([0-9a-f-]{36})$/i)?.[1]
  if (staffRoute.test(path)) return <RetailAdmin />
  function add(item: Product) {
    setCart(current => {
      const row = current.lines.find(l => l.item.id === item.id)
      const lines = row ? current.lines.map(l => l === row ? { ...l, quantity: Math.min(l.quantity + 1, 99) } : l) :
        [...current.lines, { item, quantity: 1 }]
      return { key: crypto.randomUUID(), lines }
    })
    setNotice(`Đã thêm ${label(item)} vào giỏ`)
  }
  return <div className="retail-shell">
    <header className="retail-bar"><a href="#/store"><ShoppingBasket size={22} /> RetailOps Siêu thị</a>
      <nav aria-label="Cửa hàng"><a href="#/store">Sản phẩm</a><a href="#/store/support">Hỗ trợ</a>
        <a href={account ? "#/store/orders" : "#/store/account"}>{account ? "Đơn của tôi" : "Tài khoản"}</a>
        <a href="#/store/cart">Giỏ ({cart.lines.reduce((n,l) => n+l.quantity, 0)})</a></nav></header>
    <main className="retail-main">
      {notice && <p role="status" className="retail-alert">{notice}</p>}
      {id ? <Detail key={id} id={id} add={add} /> : route === "/store/cart" ? <CartPage cart={cart} change={setCart} account={account} /> :
        route === "/store/support" ? <Support /> : route === "/store/orders" ?
          account ? <Orders /> : <p><a href="#/store/account">Đăng nhập</a> để xem đơn.</p> :
        route === "/store/account" ? <SignIn account={account} refresh={() => setVersion(v => v + 1)} /> : <Listings add={add} />}
    </main>
    <footer className="retail-footer"><span>RetailOps · Việt Nam · VND</span><a href="/api/v1/store/open-data">Dữ liệu mở ODbL</a><a href="#/admin">Nhân viên</a></footer>
  </div>
}
