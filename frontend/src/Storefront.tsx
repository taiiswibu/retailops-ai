import { ArrowRight, CircleHelp, Package, Search, ShoppingBag, UserRound } from "lucide-react"
import { useEffect, useState, type FormEvent } from "react"
import { OrderContents, Result, useCommerce } from "./CommerceCommon"
import {
  commerce, dateTime, gbp, json, statusLabel,
  type Account, type Answer, type Document, type Order, type OrderDetail, type Product, type Ticket,
} from "./commerceApi"
import "./commerce.css"

type Line = { item: Product; quantity: number }
type Cart = { key: string; lines: Line[] }
const cartStorage = "retailops-demo-cart-v1"
const newCart = (lines: Line[] = []): Cart => ({ key: crypto.randomUUID(), lines })

function loadCart(): Cart {
  try {
    const saved = JSON.parse(localStorage.getItem(cartStorage) || "null") as Cart | null
    if (saved?.key && Array.isArray(saved.lines)) return saved
  } catch { /* Cart can be rebuilt if browser storage is unavailable. */ }
  return newCart()
}

function rememberCart(cart: Cart) {
  try { localStorage.setItem(cartStorage, JSON.stringify(cart)) } catch { /* Keep in memory. */ }
}

function Placeholder({ sku = "", large = false }: { sku?: string; large?: boolean }) {
  return <div className={`shop-placeholder tint-${Number(sku.slice(0, 5)) % 4 || 0}${large ? " large" : ""}`}>
    <Package aria-hidden="true" size={large ? 84 : 51} strokeWidth={1.1} />
    <span>Hình minh họa</span>
  </div>
}

function Catalog({ add }: { add: (item: Product) => void }) {
  const [search, setSearch] = useState({ q: "", budget: "", page: 0 })
  const params = new URLSearchParams({ q: search.q, offset: String(search.page * 12), limit: "12" })
  if (search.budget) params.set("max_gbp", search.budget)
  const catalog = useCommerce<{ items: Product[]; has_more: boolean }>(`products?${params}`)
  return <>
    <div className="shop-heading"><h1>Danh mục sản phẩm</h1><p>Mô tả từ UCI Online Retail II. Giá GBP lấy từ giao dịch lịch sử.</p></div>
    <form className="shop-filters" onSubmit={event => {
      event.preventDefault()
      const values = new FormData(event.currentTarget)
      setSearch({ q: String(values.get("q")), budget: String(values.get("budget")), page: 0 })
    }}>
      <label>Tên hoặc mã sản phẩm <input name="q" maxLength={100} placeholder="Ví dụ: mug" /></label>
      <label>Giá tối đa (GBP) <input name="budget" type="number" min="0" step="0.01" max="99999999" placeholder="Tất cả" /></label>
      <button className="button primary"><Search size={17} /> Tìm sản phẩm</button>
    </form>
    <Result state={catalog}>{data => <>
      {!data.items.length && <p className="shop-feedback">Chưa có sản phẩm khớp bộ lọc.</p>}
      <div className="shop-grid">{data.items.map(item => <article className="shop-product" key={item.sku}>
        <a className="shop-product-link" href={`#/store/products/${item.sku}`}><Placeholder sku={item.sku} />
          <small>{item.sku}</small><h2>{item.description}</h2></a>
        <footer><strong>{gbp(item.price_gbp)}</strong><button className="button secondary" onClick={() => add(item)}
          aria-label={`Thêm ${item.description} vào giỏ`}>Thêm vào giỏ</button></footer>
      </article>)}</div>
      {(data.has_more || search.page > 0) && <div className="shop-paging">
        <button className="button secondary" disabled={!search.page} onClick={() => setSearch({ ...search, page: search.page - 1 })}>Trang trước</button>
        <span>Trang {search.page + 1}</span>
        <button className="button secondary" disabled={!data.has_more} onClick={() => setSearch({ ...search, page: search.page + 1 })}>Trang sau</button>
      </div>}
    </>}</Result>
  </>
}

function ProductPage({ sku, add }: { sku: string; add: (item: Product) => void }) {
  const product = useCommerce<Product>(`products/${encodeURIComponent(sku)}`)
  return <Result state={product}>{item => <article className="shop-detail">
    <Placeholder sku={item.sku} large /><div>
      <a href="#/store/products">← Danh mục</a><p className="shop-code">{item.sku}</p>
      <h1>{item.description}</h1><p className="shop-price">{gbp(item.price_gbp)}</p>
      <p>UCI Online Retail II · {item.source_sheet}, dòng {item.source_row} · {item.observed_on}</p>
      <p className="shop-code">Snapshot {item.source_sha256}</p>
      <p>Giá tham chiếu demo. Tồn kho thực chưa xác định.</p>
      <button className="button primary" onClick={() => add(item)}>Thêm vào giỏ</button>
    </div>
  </article>}</Result>
}

function SignIn({ setAccount }: { setAccount: (account: Account) => void }) {
  const [registration, setRegistration] = useState(false)
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true); setMessage("")
    const values = new FormData(event.currentTarget)
    try {
      setAccount(await commerce<Account>(registration ? "auth/register" : "auth/login", json("POST", {
        email: String(values.get("email")), password: String(values.get("password")),
      })))
      window.location.hash = "#/store/orders"
    } catch (error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="shop-panel shop-narrow">
    <h1>{registration ? "Tạo tài khoản demo" : "Đăng nhập"}</h1>
    <form className="shop-stack" onSubmit={submit}>
      <label>Email<input name="email" type="email" maxLength={254} autoComplete="email" required /></label>
      <label>Mật khẩu<input name="password" type="password" minLength={12} maxLength={128}
        autoComplete={registration ? "new-password" : "current-password"} required /></label>
      <button className="button primary" disabled={busy}>{busy ? "Đang xử lý…" : registration ? "Đăng ký" : "Đăng nhập"}</button>
    </form>
    {message && <p role="alert">{message}</p>}
    <button className="button secondary" onClick={() => { setMessage(""); setRegistration(!registration) }}>
      {registration ? "Đã có tài khoản" : "Tạo tài khoản"}</button>
  </section>
}

function CartPage({ cart, setCart, account }: { cart: Cart; setCart: (cart: Cart) => void; account: Account | null }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function checkout() {
    setBusy(true); setError("")
    try {
      const order = await commerce<Order>("orders", json("POST", { key: cart.key,
        items: cart.lines.map(line => ({ sku: line.item.sku, quantity: line.quantity })) }))
      setCart(newCart())
      window.location.hash = `#/store/orders/${order.id}`
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  function quantity(sku: string, value: number) {
    setCart(newCart(cart.lines.flatMap(line => line.item.sku !== sku ? [line] :
      value ? [{ ...line, quantity: Math.min(99, value) }] : [])))
  }
  const estimate = cart.lines.reduce((total, line) => total + Math.round(Number(line.item.price_gbp) * 100) * line.quantity, 0) / 100
  return <section className="shop-panel">
    <h1>Giỏ hàng</h1>
    {!cart.lines.length ? <p>Giỏ đang trống. <a href="#/store/products">Xem danh mục</a></p> : <>
      <ul className="shop-rows">{cart.lines.map(({ item, quantity: units }) => <li key={item.sku}>
        <span><a href={`#/store/products/${item.sku}`}>{item.description}</a><small>{gbp(item.price_gbp)}</small></span>
        <div className="shop-stepper">
          <button disabled={busy} className="button secondary" aria-label={`Giảm số lượng ${item.description}`}
            onClick={() => quantity(item.sku, units - 1)}>−</button>
          <output aria-label={`Số lượng ${item.description}`}>{units}</output>
          <button disabled={busy || units === 99} className="button secondary" aria-label={`Tăng số lượng ${item.description}`}
            onClick={() => quantity(item.sku, units + 1)}>+</button>
        </div>
      </li>)}</ul>
      <p className="shop-order-total">Tạm tính <strong>{gbp(estimate)}</strong></p>
      <p>Máy chủ xác nhận giá khi đặt đơn. Demo không thu tiền và không giao hàng.</p>
      {account ? <button className="button primary" disabled={busy} onClick={checkout}>
        {busy ? "Đang tạo đơn…" : "Đặt hàng demo"}</button> :
        <a className="button primary" href="#/store/account">Đăng nhập để đặt hàng</a>}
      {error && <p role="alert">{error}</p>}
    </>}
  </section>
}

function Orders({ id }: { id?: string }) {
  const [page, setPage] = useState(0)
  const state = useCommerce<Order[] | OrderDetail>(id ? `orders/${encodeURIComponent(id)}` : `orders?limit=21&offset=${page * 20}`)
  return <section className="shop-panel"><h1>{id ? "Chi tiết đơn hàng" : "Đơn hàng của tôi"}</h1>
    <Result state={state}>{value => Array.isArray(value) ? <>
      {value.length ? <ul className="shop-rows">{value.slice(0, 20).map(order => <li key={order.id}>
        <span><a className="shop-code" href={`#/store/orders/${order.id}`}>{order.id}</a>
          <small>{dateTime(order.created_at)} · {statusLabel[order.status]}</small></span><strong>{gbp(order.total_gbp)}</strong>
      </li>)}</ul> : <p>Bạn chưa có đơn hàng demo.</p>}
      <OrderPager page={page} setPage={setPage} next={value.length > 20} />
    </> : <><OrderContents order={value} />
      <a className="button secondary" href={`#/store/help?order=${value.id}`}>Hỏi về đơn hàng này</a></>}</Result>
  </section>
}

export function OrderPager({ page, setPage, next }: { page: number; setPage: (page: number) => void; next: boolean }) {
  if (!page && !next) return null
  return <div className="shop-paging">
    <button className="button secondary" disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</button>
    <span>Trang {page + 1}</span>
    <button className="button secondary" disabled={!next} onClick={() => setPage(page + 1)}>Trang sau</button>
  </div>
}

function Support({ account, selected, orderId }: { account: Account | null; selected?: string; orderId?: string }) {
  const [reply, setReply] = useState<Answer>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [revision, setRevision] = useState(0)
  const [ticketOpen, setTicketOpen] = useState(false)
  const [sent, setSent] = useState("")
  const knowledge = useCommerce<Document[]>("knowledge")
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const values = new FormData(event.currentTarget)
    try { setReply(await commerce<Answer>("support/ask", json("POST", {
      message: String(values.get("question")), order_id: values.get("mode") === "order" ? orderId : undefined, mode: String(values.get("mode")),
    }))); setTicketOpen(false) }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  async function ticket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const values = new FormData(event.currentTarget)
    try {
      const result = await commerce<Ticket>("support/tickets", json("POST", { message: String(values.get("message")) }))
      setSent(`Đã gửi yêu cầu ${result.id}`); setRevision(revision + 1); setTicketOpen(false)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="shop-support">
    <section className="shop-panel"><h1>Hỗ trợ khách hàng</h1>
      <p>Hỏi về sản phẩm, ngân sách, chính sách demo hoặc đơn hàng của bạn.</p>
      <form className="shop-stack" onSubmit={ask}>
        <label>Chủ đề<select name="mode" defaultValue={orderId ? "order" : "auto"}>
          <option value="auto">Tự nhận diện</option><option value="catalog">Sản phẩm</option>
          <option value="faq">Chính sách</option><option value="order">Đơn hàng</option>
        </select></label>
        <label>Câu hỏi<textarea name="question" maxLength={400} required rows={3}
          defaultValue={orderId ? "Trạng thái đơn hàng của tôi?" : ""} placeholder="Ví dụ: Có giao hàng thật không?" /></label>
        <button className="button primary" disabled={busy}>{busy ? "Đang xử lý…" : "Gửi câu hỏi"}</button>
      </form>
      {reply && <div className="shop-answer" aria-live="polite"><p>{reply.text}</p>
        {!!reply.citations.length && <ul>{reply.citations.map(citation => <li key={citation.chunk_id || citation.id}>
          <a href={citation.href}>{citation.title}</a> <small>{citation.source}{citation.version && ` · v${citation.version}`}</small>
        </li>)}</ul>}
        {reply.status === "sign_in" && <a href="#/store/account">Đăng nhập</a>}
      </div>}
      {account ? <button className="button secondary" onClick={() => setTicketOpen(!ticketOpen)}>Gửi yêu cầu hỗ trợ</button> :
        <p><a href="#/store/account">Đăng nhập</a> để gửi yêu cầu hỗ trợ.</p>}
      {ticketOpen && <form className="shop-stack" onSubmit={ticket}>
        <label>Nội dung yêu cầu<textarea name="message" minLength={5} maxLength={1000} required /></label>
        <button className="button primary" disabled={busy}>Xác nhận gửi</button>
      </form>}
      {sent && <p role="status">{sent}</p>}
      {error && <p role="alert">{error}</p>}
      {account && <TicketList revision={revision} />}
    </section>
    <aside className="shop-panel"><h2>Chính sách demo</h2>
      <Result state={knowledge}>{docs => docs.map(doc => <details key={doc.chunk_id} open={selected === doc.id || undefined}>
        <summary>{doc.title}</summary><p>{doc.content}</p><small>{doc.source} · v{doc.version}</small>
      </details>)}</Result>
    </aside>
  </div>
}

function TicketList({ revision }: { revision: number }) {
  const [page, setPage] = useState(0)
  const state = useCommerce<Ticket[]>(`support/tickets?limit=21&offset=${page * 20}`, "", revision)
  return <><h2>Yêu cầu của tôi</h2><Result state={state}>{items => <>
    {items.length ? <ul className="shop-rows">{items.slice(0, 20).map(item => <li key={item.id}>
      <span>{item.message}<small>{dateTime(item.created_at)}</small></span><span>{item.resolved_at ? "Đã xử lý" : "Đang chờ"}</span>
    </li>)}</ul> : <p>Chưa có yêu cầu hỗ trợ.</p>}
    <OrderPager page={page} setPage={setPage} next={items.length > 20} />
  </>}</Result></>
}

export function Storefront({ path }: { path: string }) {
  const [cart, setCart] = useState(loadCart)
  const [account, setAccount] = useState<Account | null>(null)
  const [sessionError, setSessionError] = useState("")
  const [sessionLoading, setSessionLoading] = useState(true)
  const [notice, setNotice] = useState("")
  const [route, query] = path.split("?")
  const [, , page, id] = route.split("/")
  const orderId = new URLSearchParams(query).get("order") || undefined
  useEffect(() => {
    const controller = new AbortController()
    commerce<Account | null>("auth/session", { signal: controller.signal }).then(setAccount, error => {
      if (!controller.signal.aborted) setSessionError(error.message)
    }).finally(() => { if (!controller.signal.aborted) setSessionLoading(false) })
    return () => controller.abort()
  }, [])
  const saveCart = (value: Cart) => {
    rememberCart(value)
    setCart(value)
    if (!value.lines.length) setNotice("")
  }
  function add(item: Product) {
    const found = cart.lines.find(line => line.item.sku === item.sku)
    if (found?.quantity === 99 || (!found && cart.lines.length === 30)) {
      setNotice("Giỏ đã đạt giới hạn cho lần đặt này."); return
    }
    saveCart(newCart(found ? cart.lines.map(line => line === found ? { ...line, quantity: line.quantity + 1 } : line) :
      [...cart.lines, { item, quantity: 1 }]))
    setNotice(`Đã thêm ${item.description} vào giỏ.`)
  }
  async function logout() {
    try { await commerce("auth/logout", { method: "POST" }); setAccount(null) }
    catch (error) { setSessionError((error as Error).message) }
  }
  return <div className="shop">
    <header className="shop-header"><div className="shop-header-inner">
      <a className="shop-brand" href="#/store"><span><ShoppingBag size={21} /></span><strong>RetailOps Store</strong></a>
      <nav aria-label="Cửa hàng">
        <a href="#/store/products" aria-current={page === "products" ? "page" : undefined}>Sản phẩm</a>
        <a href="#/store/help"><CircleHelp size={18} /> Hỗ trợ</a>
        <a href={account ? "#/store/orders" : "#/store/account"}><UserRound size={18} /> {account ? "Đơn hàng" : "Tài khoản"}</a>
        <a href="#/store/cart"><ShoppingBag size={18} /> Giỏ ({cart.lines.reduce((sum, item) => sum + item.quantity, 0)})</a>
      </nav>
    </div></header>
    <main className="shop-main" id="shop-content">
      {notice && <p className="shop-notice" role="status">{notice} <button onClick={() => setNotice("")} aria-label="Đóng thông báo">×</button></p>}
      {sessionError && <p role="alert">{sessionError}</p>}
      {!page && <><section className="shop-hero">
        <div><span className="shop-pill">Cửa hàng demo</span><h1>Khám phá danh mục RetailOps</h1>
          <p>Chọn sản phẩm từ danh mục UCI, đặt đơn thử và theo dõi từng bước xử lý.</p>
          <a className="button primary" href="#/store/products">Xem sản phẩm <ArrowRight size={19} /></a>
        </div><Placeholder sku="10003" large />
      </section><div className="shop-home-links"><a href="#/store/orders"><UserRound /> Đơn hàng của tôi <ArrowRight size={17} /></a>
        <a href="#/store/help"><CircleHelp /> Hỏi về sản phẩm và chính sách <ArrowRight size={17} /></a></div></>}
      {page === "products" && (id ? <ProductPage sku={id} add={add} /> : <Catalog add={add} />)}
      {page === "cart" && <CartPage cart={cart} setCart={saveCart} account={account} />}
      {page === "account" && (account ? <section className="shop-panel"><h1>Tài khoản demo</h1><p>{account.email}</p>
        <button className="button secondary" onClick={logout}>Đăng xuất</button></section> : <SignIn setAccount={setAccount} />)}
      {page === "orders" && (sessionLoading ? <p role="status">Đang kiểm tra phiên…</p> :
        account ? <><Orders key={id || "list"} id={id} /><div className="shop-account-links"><a href="#/store/account">Tài khoản</a>
          <button className="button secondary" onClick={logout}>Đăng xuất</button></div></> :
          <p className="shop-feedback"><a href="#/store/account">Đăng nhập</a> để xem đơn của bạn.</p>)}
      {page === "help" && <Support key={orderId || "help"} account={account} selected={id} orderId={orderId} />}
      {page && !["products", "cart", "account", "orders", "help"].includes(page) && <p>Không tìm thấy trang.</p>}
    </main>
    <footer className="shop-footer"><span>RetailOps · Sandbox · GBP</span><span>Không thu tiền hoặc giao hàng thật</span><a href="#/commerce-admin">Nhân viên</a></footer>
  </div>
}
