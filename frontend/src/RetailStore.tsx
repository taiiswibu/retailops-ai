import { lazy, Suspense, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import { ArrowLeft, ArrowRight, Check, ChevronRight, ClipboardList, Package, Search, ShoppingBasket, SlidersHorizontal, Store as StoreIcon, UserRound } from "lucide-react"
import { store, useStore, vnd, json, label, type Account, type Facets, type Product, type Order, type Result, type Term } from "./storeApi"
import "./retail.css"
import { MemoryProposal, ShoppingChat, type ShoppingReply } from "./ShoppingChat"
import { Button, CopyOrderId, Drawer, EmptyState, ErrorState, LoadingState, Pagination, StatusBadge } from "./ui"
import { formatBusinessId, formatDate, formatError, formatOrderLabel } from "./ui/formatters"
import { EnvironmentNote, type EnvironmentStatus } from "./EnvironmentNote"

type Cart = { key: string; lines: { item: Product; quantity: number }[] }
const emptyCart = (): Cart => ({ key: crypto.randomUUID(), lines: [] })
export const staffRoute = /^\/(?:admin|commerce-admin|overview|automation|forecast|rfm|sales|customers|quality)(?:[/?]|$)/
const RetailAdmin = lazy(() => import('./AdminPortal').then(module => ({ default: module.AdminPortal })))

export function Load<T>({ result, children, onRetry }: { result: { data?: T; error?: string }; children: (data: T) => ReactNode; onRetry?: () => void }) {
  if (result.error) return <ErrorState message={formatError(result.error)} onRetry={onRetry} />
  if (result.data === undefined) return <LoadingState />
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

export function Photo({ item }: { item: Product }) {
  const [failed, fail] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {fail(false);setLoaded(!!image.current?.complete && image.current.naturalWidth > 0)}, [item.image_url])
  const allowed = item.image_url?.startsWith("https://images.openfoodfacts.org/") || item.image_checked_at
  return <div className="retail-photo">{item.image_url && allowed && !failed ?
    <><img ref={image} src={item.image_url} alt={label(item)} loading="lazy" referrerPolicy="no-referrer" onLoad={() => setLoaded(true)} onError={() => fail(true)} />{!loaded && <div className="store-photo-loading" aria-hidden><Package size={28} /><small>Đang tải ảnh…</small></div>}</>
    : <div><Package aria-hidden size={38} /><small>Chưa có ảnh sản phẩm</small></div>}</div>
}

function Price({ item }: { item: Product }) {
  return <div className="retail-price">
    {item.sale_vnd ? <><strong>{vnd(item.sale_vnd)}</strong><small>/ {item.stock_unit || "sản phẩm"}</small>{item.price_kind === "portfolio_assumed" && <small> · Giá giả định PORTFOLIO</small>}</> : <span>Chưa có giá bán</span>}
  </div>
}

function Purchase({ item, add }: { item: Product; add: (product: Product, quantity: number) => void }) {
  const [quantity, setQuantity] = useState(1)
  const limit = Math.min(99, item.available)
  return <div className="retail-purchase">
    <p>{item.can_order ? `Còn hàng · ${item.available} ${item.stock_unit || "sản phẩm"}` : "Chưa thể đặt hàng"}</p>
    <label>Số lượng mua<input aria-label={`Số lượng mua ${label(item)}`} type="number" min={1} max={Math.max(1, limit)} value={quantity} disabled={!item.can_order}
      onChange={event => { const n = Number(event.target.value); if (Number.isInteger(n) && n >= 1 && n <= limit) setQuantity(n) }} /></label>
    <button className="button primary" disabled={!item.can_order || quantity > limit} onClick={() => add(item, quantity)}>Thêm vào giỏ</button>
    <button className="button secondary" disabled={!item.can_order || quantity > limit} onClick={() => { add(item, quantity); location.hash = "#/store/cart" }}>Mua ngay</button>
    {!item.can_order && <p>{reason(item)}</p>}
  </div>
}

function Listings({ add }: { add: (product: Product, quantity: number) => void }) {
  const query = new URLSearchParams(location.hash.split("?")[1])
  const offset = Number(query.get("offset"))
  const filter = { q: (query.get("q") || "").slice(0, 120), category: query.get("category") || "", brand: query.get("brand") || "", offset: Number.isFinite(offset) ? Math.min(9996, Math.max(0, Math.floor(offset / 12) * 12)) : 0 }
  const categoryBar = useRef<HTMLElement>(null)
  const [revision, retry] = useState(0)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const facets = useStore<Facets>("facets")
  useEffect(() => {categoryBar.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" })}, [filter.category, facets.data])
  const params = new URLSearchParams({ q: filter.q, offset: String(filter.offset), limit: "12" })
  if (filter.category) params.set("category", filter.category)
  if (filter.brand) params.set("brand", filter.brand)
  const listing = useStore<Result<Product>>(`products?${params}`, "", revision)
  function navigate(values: Partial<typeof filter>) {
    const next = { ...filter, ...values }
    const search = new URLSearchParams()
    for (const key of ["q", "category", "brand", "offset"] as const) if (next[key]) search.set(key, String(next[key]))
    location.hash = `#/store${search.size ? `?${search}` : ""}`
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    navigate({ category: String(data.get("category")), brand: String(data.get("brand")), offset: 0 })
  }
  function clearFilters() {
    navigate({ q: "", category: "", brand: "", offset: 0 })
    requestAnimationFrame(() => document.querySelector<HTMLInputElement>('.store-search input')?.focus())
  }
  return <>
    <nav ref={categoryBar} className="store-categories" aria-label="Danh mục sản phẩm">
      <button aria-pressed={!filter.category} onClick={() => navigate({ category: "", offset: 0 })}>Tất cả sản phẩm</button>
      {facets.data?.categories.filter(category => !category.parent_id).map(category => <button key={category.id} aria-pressed={filter.category === category.id}
        onClick={() => navigate({ category: category.id, offset: 0 })}>{category.name}</button>)}
    </nav>
    <div className="store-list-heading"><div><h1>{filter.q ? `Kết quả cho “${filter.q}”` : facets.data?.categories.find(c => c.id === filter.category)?.name || "Gian hàng siêu thị mini"}</h1>
      <p>Chọn đúng sản phẩm, xem giá rồi thêm vào giỏ</p></div>
      <a className="store-text-link" href="#/store/cart">Xem giỏ hàng<ArrowRight size={18} aria-hidden /></a></div>
    <button className="store-filter-toggle" aria-expanded={filtersOpen} aria-controls="store-filters" onClick={() => setFiltersOpen(v => !v)}><SlidersHorizontal size={18} aria-hidden />Bộ lọc sản phẩm<span>{filter.category || filter.brand ? "Đang lọc" : "Danh mục · Thương hiệu"}</span></button>
    <form id="store-filters" className="retail-filters store-filters" data-open={filtersOpen} onSubmit={submit} aria-label="Bộ lọc sản phẩm">
      <SlidersHorizontal size={18} aria-hidden />
      <label>Danh mục<select name="category" defaultValue={filter.category}><option value="">Tất cả danh mục</option><Terms items={facets.data?.categories} tree /></select></label>
      <label>Thương hiệu<select name="brand" defaultValue={filter.brand}><option value="">Tất cả thương hiệu</option><Terms items={facets.data?.brands} /></select></label>
      <button className="button secondary">Áp dụng</button>
      {(filter.q || filter.category || filter.brand) && <Button variant="secondary" onClick={clearFilters}>Xóa bộ lọc</Button>}
      <span className="store-page-label">Trang {Math.floor(filter.offset / 12) + 1}</span>
    </form>
    {facets.error && <ErrorState message="Chưa tải được danh mục và thương hiệu. Bạn vẫn có thể tìm theo tên hoặc mã." onRetry={() => location.reload()} />}
    <Load result={listing} onRetry={() => retry(v => v + 1)}>{page => <>
      {!page.items.length && <EmptyState headingLevel={2} title="Không tìm thấy sản phẩm" action={<Button variant="secondary" onClick={clearFilters}>Xóa bộ lọc</Button>}>
        Thử tên, SKU hoặc barcode khác, hoặc xóa bộ lọc để xem tất cả sản phẩm.
      </EmptyState>}
      <div className="retail-grid">{page.items.map(item => <article key={item.id} className="retail-card">
        <a href={`#/store/products/${item.id}`}><Photo item={item} /><h2>{label(item)}</h2></a>
        <p className="store-product-meta">{[item.brand, item.package].filter(Boolean).join(" · ") || "Chưa có thông tin quy cách"}</p>
        <div className="store-card-bottom"><Price item={item} />
          <p className={`store-availability${item.can_order ? " available" : ""}`}>{item.can_order ? <><Check size={14} aria-hidden />Có thể đặt hàng</> : "Chưa thể đặt hàng"}</p>
          <button className="button primary" disabled={!item.can_order} onClick={() => add(item, 1)} aria-label={`Thêm vào giỏ: ${label(item)}`}><ShoppingBasket size={18} aria-hidden /><span>Thêm vào giỏ</span></button>
        </div>
      </article>)}</div>
      {!!page.items.length && <Pagination page={Math.floor(filter.offset / 12) + 1} hasNext={page.has_more} onPage={page => navigate({ offset: (page - 1) * 12 })} />}
    </>}</Load>
  </>
}

function Detail({ id, add }: { id: string; add: (product: Product, quantity: number) => void }) {
  const [revision, retry] = useState(0)
  return <><a className="store-back" href="#/store"><ArrowLeft size={18} aria-hidden />Tiếp tục chọn sản phẩm</a><Load result={useStore<Product>(`products/${encodeURIComponent(id)}`, "", revision)} onRetry={() => retry(v => v + 1)}>{item => <section className="retail-detail">
    <Photo key={item.id} item={item} /><div><p className="store-product-meta">{item.category || "Thông tin sản phẩm"}</p><h1>{label(item)}</h1>
      <p>{[item.brand, item.category, item.package].filter(Boolean).join(" · ")}</p>
      <Price item={item} />
      <Purchase item={item} add={add} />
      <details className="retail-extra"><summary>Thông tin bổ sung và nguồn</summary>
      {item.name_vi && <p>Tên gốc: {item.name} · {item.name_vi_origin === "editorial_translation" ? "Tên Việt được biên tập/dịch từ dữ liệu nguồn; chưa được hãng xác nhận." : "Tên Việt do nguồn cung cấp."}</p>}
      {!!item.quality_warnings?.length && <p>{item.quality_warnings.join(" ")}</p>}
      <p>{item.description}</p>
      <p>SKU {item.sku}{item.barcode && ` · Barcode ${item.barcode}`}</p>
      <p>Nguồn <a href={item.source_item_url || item.source_url} rel="noreferrer" target="_blank">{item.source}</a> · {item.license}</p>
      {item.image_url?.startsWith("https://images.openfoodfacts.org/") && <p>
        Ảnh từ cộng đồng Open Food Facts · <a href="https://creativecommons.org/licenses/by-sa/3.0/" rel="noreferrer" target="_blank">CC BY-SA 3.0</a>
        {" · "}<a href={item.image_url} rel="noreferrer" target="_blank">Ảnh nguồn, giữ nguyên nội dung</a>
      </p>}
      <p>Thu thập ngày {formatDate(item.observed_at, false)}</p>
      {item.reference_url && <p><a href={item.reference_url} rel="noreferrer" target="_blank">Quan sát giá tham chiếu</a></p>}
      {item.reference_vnd && <p>Giá tham chiếu {vnd(item.reference_vnd)} · {item.price_observed_on}</p>}
      </details>
    </div></section>}</Load></>
}

function SignIn({ refresh, account }: { refresh: () => void; account: Account | null }) {
  const [mode, setMode] = useState<"login" | "register" | "forgot">("login")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [recoveryRequested, setRecoveryRequested] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const data = Object.fromEntries(new FormData(event.currentTarget))
    if (mode === "forgot") { setRecoveryRequested(true); setBusy(false); return }
    if (mode === "register" && data.password !== data.password_confirm) {
      setError("Mật khẩu nhập lại không khớp")
      setBusy(false)
      return
    }
    delete data.password_confirm
    try { await store(mode === "register" ? "register" : "login", json(data)); refresh(); location.hash = "#/store/orders" }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  if (account) return <section className="retail-panel retail-narrow store-account"><UserRound size={28} aria-hidden /><h1>Tài khoản của bạn</h1><p>{account.email}</p><div className="store-account-links"><a href="#/store/orders"><ClipboardList size={20} aria-hidden />Đơn của tôi<ChevronRight size={18} aria-hidden /></a><a href="#/store/addresses"><Package size={20} aria-hidden />Sổ địa chỉ<ChevronRight size={18} aria-hidden /></a></div>
    <button className="button secondary" onClick={() => store("logout", { method: "POST" }).then(refresh, failure => setError(failure.message))}>Đăng xuất</button>
    {error && <p role="alert">{error}</p>}</section>
  const register = mode === "register"
  const forgot = mode === "forgot"
  return <section className="retail-panel retail-narrow store-account"><UserRound size={28} aria-hidden /><h1>{forgot ? "Quên mật khẩu" : register ? "Tạo tài khoản" : "Đăng nhập"}</h1><p>{forgot ? "Nhập email để xem hướng dẫn khôi phục quyền truy cập." : register ? "Lưu thông tin nhận hàng và theo dõi đơn của bạn." : "Đăng nhập để đặt hàng và xem đơn của bạn."}</p>
    <form className="retail-form" onSubmit={submit}>
      <label>Email<input name="email" type="email" required autoComplete="email" /></label>
      {!forgot && <label>Mật khẩu<input name="password" type="password" required minLength={12} maxLength={128}
        autoComplete={register ? "new-password" : "current-password"} /></label>}
      {register && <><label>Nhập lại mật khẩu<input name="password_confirm" type="password" required minLength={12} maxLength={128} autoComplete="new-password" /></label><small>Mật khẩu từ 12 đến 128 ký tự</small></>}
      {forgot && <small className="store-account-help">Hệ thống hiện chưa bật email reset tự động. Hãy mở Hỗ trợ mua hàng để nhân viên xác minh và hướng dẫn đặt lại thủ công.</small>}
      <button className="button primary" disabled={busy} aria-busy={busy}>{busy ? "Đang xử lý…" : forgot ? "Xem hướng dẫn khôi phục" : register ? "Tạo tài khoản" : "Đăng nhập"}</button>
    </form>
    {forgot && recoveryRequested && <p className="store-account-help" role="status">Không gửi email tự động vì tính năng này chưa được cấu hình. <a href="#/store/support">Mở Hỗ trợ mua hàng</a> để gửi yêu cầu cho nhân viên sau khi xác minh tài khoản.</p>}
    {forgot && !recoveryRequested && <a className="store-account-link" href="#/store/support">Cần hỗ trợ đăng nhập?</a>}
    <button className="button secondary" onClick={() => { setError(""); setRecoveryRequested(false); setMode(mode === "login" ? "register" : "login") }}>
      {forgot ? "Quay lại đăng nhập" : register ? "Quay lại đăng nhập" : "Tạo tài khoản mới"}</button>
    {!forgot && <button className="store-account-link" onClick={() => { setError(""); setRecoveryRequested(false); setMode("forgot") }}>Quên mật khẩu?</button>}
    {error && <p role="alert">{error}</p>}
  </section>
}

function CartPage({ cart, change, account }: { cart: Cart; change: (cart: Cart) => void; account: Account | null }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [fresh, setFresh] = useState<Product[]>([])
  const [ready, setReady] = useState(false)
  const [method, setMethod] = useState("pickup")
  const [paymentMethod, setPaymentMethod] = useState("cod")
  const paymentOptions = useStore<{vnpay_sandbox:boolean}>("payments/options")
  const [selected, setSelected] = useState("")
  const addresses = useStore<{id:string;recipient:string;phone:string;address_line:string;locality:string}[]>(account ? "addresses" : "")
  useEffect(() => { let active=true; setReady(false); Promise.all(cart.lines.map(l=>store<Product>(`products/${l.item.id}`)))
    .then(items=>{if(active){setFresh(items);setReady(true)}}).catch(e=>{if(active)setError(e.message)}); return()=>{active=false} },[cart.key])
  const total = cart.lines.reduce((sum,l)=>sum+(fresh.find(p=>p.id===l.item.id)?.sale_vnd||0)*l.quantity,0)
  const blocked = !ready || cart.lines.some(l=>{const p=fresh.find(p=>p.id===l.item.id);return !p?.can_order||p.available<l.quantity})
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("")
    const form=new FormData(event.currentTarget)
    try {
      const recipient=Object.fromEntries(["recipient","phone","address_line","locality"].map(k=>[k,form.get(k)]))
      await store("orders", json({ key: cart.key, items: cart.lines.map(l => ({ product_id: l.item.id, quantity: l.quantity })),
        fulfillment:method,payment_method:paymentMethod,expected_total_vnd:total,...(selected?{address_id:selected}:{recipient}) }))
      change(emptyCart()); location.hash = "#/store/orders"
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="store-cart"><div className="store-list-heading"><div><h1>Giỏ hàng</h1><p>Kiểm tra sản phẩm trước khi xác nhận đơn</p></div><a className="store-text-link" href="#/store"><ArrowLeft size={18} aria-hidden />Tiếp tục mua hàng</a></div>
    {!cart.lines.length ? <EmptyState headingLevel={2} title="Giỏ chưa có sản phẩm" action={<a className="button primary" href="#/store">Chọn sản phẩm<ArrowRight size={18} aria-hidden /></a>}>Tìm món bạn cần và thêm vào giỏ để bắt đầu.</EmptyState> : <div className="store-checkout-layout"><div className="retail-panel store-cart-items"><h2>Sản phẩm đã chọn <span>({cart.lines.reduce((n, line) => n + line.quantity, 0)})</span></h2><ul className="retail-rows">{cart.lines.map(line => {
      const item=fresh.find(p=>p.id===line.item.id)||line.item
      return <li key={item.id} className="retail-cart-line"><a href={`#/store/products/${item.id}`} aria-label={`Xem ${label(item)}`}><Photo item={item}/></a><span><strong>{label(item)}</strong><br/>Đơn giá: {item.sale_vnd?vnd(item.sale_vnd):"Chưa có giá bán duyệt"}<br/>{!item.can_order&&reason(item)}</span>
      <label>Số lượng<input aria-label={`Số lượng ${label(item)}`} type="number" min={1} max={99} value={line.quantity} disabled={busy}
      onChange={e=>{const n=Number(e.target.value);if(Number.isInteger(n)&&n>=1&&n<=99)change({key:crypto.randomUUID(),lines:cart.lines.map(l=>l.item.id===item.id?{...l,quantity:n}:l)})}} /></label>
      <strong>Thành tiền: {item.sale_vnd?vnd(item.sale_vnd*line.quantity):"Chưa xác định"}</strong>
      <button className="button secondary" aria-label={`Bỏ ${label(item)} khỏi giỏ`} disabled={busy} onClick={()=>change({key:crypto.randomUUID(),lines:cart.lines.filter(l=>l.item.id!==item.id)})}>Bỏ</button></li>})}</ul>
      <p className="store-muted">Giá và hàng khả dụng được kiểm tra lại khi bạn đặt đơn.</p>
      {blocked && ready && <p role="alert">Có sản phẩm không đủ hàng hoặc chưa có giá bán. Điều chỉnh số lượng hoặc bỏ sản phẩm để tiếp tục.</p>}</div>
      <section className="retail-panel store-checkout-summary"><h2>Xác nhận đơn</h2><dl className="store-totals"><div><dt>Tiền hàng</dt><dd>{ready?vnd(total):"Đang kiểm tra…"}</dd></div><div><dt>Phí giao hàng</dt><dd>{method === "pickup" ? "Không áp dụng" : "Chờ báo phí"}</dd></div><div className="store-total"><dt>{method === "pickup" ? "Tổng thanh toán" : "Tạm tính tiền hàng"}</dt><dd>{ready?vnd(total):"Đang kiểm tra…"}</dd></div></dl>
      {account ? <form className="retail-form retail-checkout" onSubmit={submit} aria-label="Thông tin đặt hàng">
        <label>Phương thức nhận<select value={method} onChange={e=>setMethod(e.target.value)}><option value="pickup">Nhận tại cửa hàng · không phí giao</option><option value="delivery">Giao đến địa chỉ · chờ báo phí riêng</option></select></label>
        <label>Phương thức thanh toán<select value={paymentMethod} onChange={e=>setPaymentMethod(e.target.value)}><option value="cod">Thanh toán khi nhận hàng (COD)</option><option value="vnpay" disabled={!paymentOptions.data?.vnpay_sandbox}>VNPAY Sandbox{paymentOptions.data?.vnpay_sandbox?"":" · chưa cấu hình merchant"}</option></select></label>
        <label>Địa chỉ đã lưu<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Nhập thông tin mới</option>{addresses.data?.map(a=><option value={a.id} key={a.id}>{a.recipient} · {a.address_line}, {a.locality}</option>)}</select></label>
        {!selected&&<AddressFields/>}<a href="#/store/addresses">Quản lý sổ địa chỉ</a>
        <p>{method==="delivery"?"Tổng hiện tại chỉ gồm tiền hàng. Nhân viên báo phí; bạn phải duyệt phí trước khi xác nhận giao.":"Nhận tại cửa hàng, thanh toán khi nhận. Chưa thu tiền trực tuyến."}</p>
        <label className="store-consent"><input type="checkbox" required/>Tôi đã kiểm tra sản phẩm, số lượng, thông tin nhận và tiền hàng.</label>
        <button className="button primary" disabled={busy||blocked} aria-busy={busy}>{busy ? "Đang đặt hàng…" : "Đặt hàng"}</button>
      </form>:<><p>Đăng nhập để lưu đơn và theo dõi việc nhận hàng.</p><a className="button primary" href="#/store/account">Đăng nhập để đặt giữ hàng<ArrowRight size={18} aria-hidden /></a></>}
      <p className="store-muted">DEMO · Không thu tiền thật</p></section></div>}
    {error&&<ErrorState message={formatError(error)} onRetry={() => location.reload()} />}
  </section>
}

function AddressFields() {return <><label>Người nhận<input name="recipient" required minLength={2} maxLength={120}/></label><label>Điện thoại<input name="phone" required type="tel" minLength={8} maxLength={20} autoComplete="tel"/></label><label>Địa chỉ<input name="address_line" required minLength={3} maxLength={240} autoComplete="street-address"/></label><label>Tỉnh/thành, phường/xã<input name="locality" required minLength={2} maxLength={120}/></label></>}

function AddressBook(){const [revision,refresh]=useState(0);const [error,setError]=useState("");const [editing,setEditing]=useState<Record<string,string>|null>(null);const result=useStore<Record<string,string>[]>("addresses","",revision)
return <section className="retail-panel"><h1>Sổ địa chỉ</h1><form key={editing?.id||"new"} className="retail-form" onSubmit={async e=>{e.preventDefault();try{await store(editing?`addresses/${editing.id}`:"addresses",json(Object.fromEntries(new FormData(e.currentTarget)),editing?"PUT":"POST"));setEditing(null);refresh(v=>v+1)}catch(e){setError((e as Error).message)}}}>
{editing?<>{["recipient","phone","address_line","locality"].map(k=><label key={k}>{({recipient:"Người nhận",phone:"Điện thoại",address_line:"Địa chỉ",locality:"Tỉnh/thành, phường/xã"} as Record<string,string>)[k]}<input name={k} defaultValue={editing[k]} required/></label>)}</>:<AddressFields/>}<button>Lưu địa chỉ</button></form>{error&&<p role="alert">{error}</p>}<Load result={result}>{rows=><ul>{rows.map(a=><li key={a.id}>{a.recipient} · {a.address_line}, {a.locality} <button onClick={()=>setEditing(a)}>Sửa</button><button onClick={async()=>{try{await store(`addresses/${a.id}`,{method:"DELETE"});refresh(v=>v+1)}catch(e){setError((e as Error).message)}}}>Xóa</button></li>)}</ul>}</Load></section>}

export const orderLabel = formatOrderLabel
function reason(item:Product){return [!item.sale_vnd && "Chưa có giá bán được duyệt.", item.available <= 0 && "Hết hàng hoặc chưa có tồn đủ điều kiện bán."].filter(Boolean).join(" ") || "Sản phẩm chưa đủ điều kiện đặt hàng."}

// Compatibility alias for existing consumers; full ID until the API supplies a unique business code.
export const orderIdText = formatBusinessId
export const orderDate = (date?: string) => date ? formatDate(date) : "Chưa có ngày đặt"
function Orders(){
  const [revision,refresh]=useState(0),[selected,select]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false)
  const list=useStore<(Order&{order_state:string;payment_state:string;items:{name:string;quantity:number}[]})[]>("orders","",revision)
  const detail=useStore<OrderView>(selected?`orders/${selected}`:"","",revision)
  async function action(path:string,body?:unknown){setBusy(true);setError("");try{await store(path,body?json(body):{method:"POST"});refresh(v=>v+1)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
  return <section className="retail-panel store-orders"><div className="store-list-heading"><div><h1>Đơn của tôi</h1><p>Theo dõi đơn và thông tin nhận hàng</p></div><a className="store-text-link" href="#/store">Tiếp tục mua hàng<ArrowRight size={18} aria-hidden /></a></div>{error&&<p role="alert">{error}</p>}
    <Load result={list} onRetry={() => refresh(v => v + 1)}>{rows=>rows.length ? <ul className="retail-rows">{rows.map(o=><li key={o.id}>
      <div><strong>Đơn {orderIdText(o.id)}</strong><p>Ngày đặt: {orderDate(o.created_at)}</p>
      <p>{o.items.map((i,index)=><span key={index}>{index>0&&" · "}{i.name} × {i.quantity}</span>)}</p>
      <p>Tiền hàng: <strong>{vnd(o.total_vnd)}</strong></p><div className="retail-actions"><StatusBadge value={o.order_state} domain="order" /><StatusBadge value={o.payment_state} domain="payment" /></div></div>
      <div className="retail-actions"><button className="button secondary" onClick={()=>select(o.id)}>Xem chi tiết</button>
      {o.status==="reserved"&&<button disabled={busy} onClick={()=>action(`orders/${o.id}/cancel`)}>Hủy giữ hàng</button>}</div>
    </li>)}</ul>:<EmptyState headingLevel={2} title="Chưa có đơn hàng" action={<a className="button primary" href="#/store">Chọn sản phẩm</a>}>Đơn đã đặt sẽ xuất hiện ở đây.</EmptyState>}</Load>
    <Drawer open={!!selected} title="Chi tiết đơn hàng" onClose={() => select("")}>
    <Load result={detail} onRetry={() => refresh(v => v + 1)}>{o=><><OrderSummary order={o}/>{o.payment_method==="vnpay"&&o.payment_state!=="paid"&&!["cancelled","expired","completed"].includes(o.order_state)&&<button className="button primary" disabled={busy} onClick={async()=>{setBusy(true);try{const r=await store<{payment_url:string}>(`orders/${o.id}/payment`,{method:"POST"});location.assign(r.payment_url)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>Mở VNPAY Sandbox</button>}{o.fulfillment==="delivery"&&!o.fee_accepted&&o.shipping_fee_vnd!==null&&o.status==="reserved"&&<button className="button primary" disabled={busy} onClick={()=>action(`orders/${o.id}/accept-fee`,{version:o.version,evidence:"Khách xác nhận phí"})}>Chấp nhận phí {vnd(o.shipping_fee_vnd)}</button>}{error && <p role="alert">{error}</p>}</>}</Load></Drawer>
  </section>
}
export type OrderView={id:string;created_at:string;total_vnd:number;status:string;order_state:string;payment_state:string;payment_method:string;payments:{method:string;amount_vnd:number;reference:string;actor:string;evidence:string;review_required:boolean;created_at:string}[];payment_checks:{source:string;result:string;actor:string;created_at:string}[];shipping_state:string;fulfillment:string;version:number;shipping_fee_vnd:number|null;fee_accepted:boolean;recipient:Record<string,string>|null;expires_at:string;items:{sku:string;name:string;price_vnd:number;quantity:number}[];events:{state:string;actor:string;evidence:string;created_at:string}[]}
export function OrderSummary({order:o}:{order:OrderView}){return <section><h2>Chi tiết đơn hàng</h2><CopyOrderId key={o.id} value={o.id} /><p>Ngày đặt: {orderDate(o.created_at)}</p><p>Thanh toán: {orderLabel(o.payment_method)}</p><p>{orderLabel(o.order_state)} · {orderLabel(o.payment_state)} · {orderLabel(o.shipping_state)}</p><p>{o.fulfillment==="pickup"?"Nhận tại cửa hàng":"Giao đến địa chỉ"} · {Object.values(o.recipient||{}).join(" · ")}</p><ul>{o.items.map(i=><li key={i.sku}>{i.name} × {i.quantity} · {vnd(i.price_vnd*i.quantity)}</li>)}</ul><p>Tiền hàng {vnd(o.total_vnd)} · Phí giao {o.fulfillment==="pickup"?vnd(0):o.shipping_fee_vnd===null?"Chưa báo phí":vnd(o.shipping_fee_vnd)} · <strong>Tổng {o.fulfillment==="pickup"?vnd(o.total_vnd):o.shipping_fee_vnd===null?"Chờ báo phí":vnd(o.total_vnd+o.shipping_fee_vnd)}</strong></p><p>Hạn giữ: {formatDate(o.expires_at)}</p><h3>Lịch sử thanh toán</h3>{!o.payments.length&&<p>Chưa có chứng từ thu tiền.</p>}<ul>{o.payments.map((p,i)=><li key={i}>{orderLabel(p.method)} · {vnd(p.amount_vnd)} · {p.reference} · {p.actor} · {p.evidence} · {orderDate(p.created_at)}{p.review_required&&<strong> · Cần nhân viên kiểm tra/hoàn tiền; không tự khôi phục đơn.</strong>}</li>)}</ul><details className="retail-extra"><summary>Lịch sử và mã đầy đủ</summary><p>{o.id}</p><ul>{o.payment_checks.map((c,i)=><li key={"p"+i}>{c.source} · {c.result} · {c.actor} · {orderDate(c.created_at)}</li>)}</ul><ul>{o.events.map((e,i)=><li key={i}>{orderLabel(e.state)} · {e.actor} · {e.evidence} · {formatDate(e.created_at)}</li>)}</ul></details></section>}

function Support() {
  const [answer, setAnswer] = useState<ShoppingReply>()
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setLoading(true)
    const form = new FormData(event.currentTarget)
    try { setAnswer(await store<ShoppingReply>("support", json({ message: form.get("message"), max_vnd: form.get("budget") ? Number(form.get("budget")) : null }))) }
    catch (failure) { setError((failure as Error).message) }
    finally { setLoading(false) }
  }
  async function decide(accepted: boolean) {
    if (!answer?.memory_proposal || loading) return
    setLoading(true); setError("")
    try {
      await store(`memory/conversation/${answer.memory_proposal.id}/decision`, json({ accepted }))
      setAnswer({ ...answer, answer: accepted ? "Đã lưu sở thích." : "Đã từ chối đề xuất.", memory_proposal: undefined })
    } catch (failure) { setError((failure as Error).message) }
    finally { setLoading(false) }
  }
  return <section className="retail-panel retail-narrow store-support"><h1>Hỗ trợ mua hàng</h1><p>Tìm sản phẩm theo nhu cầu hoặc ngân sách từ catalog đang công bố.</p>
    <form className="retail-form" onSubmit={ask}><label>Câu hỏi<textarea name="message" required maxLength={400} /></label>
      <label>Ngân sách tối đa VND <input type="number" name="budget" min={0} max={9999999999} /></label>
      <button className="button primary" disabled={loading}>Tra cứu catalog</button></form>
    {error && <p role="alert">{error}</p>}
    {answer && <div><p role="status">{answer.answer}</p>
      {answer.memory_proposal && <MemoryProposal proposal={answer.memory_proposal} busy={loading} decide={accepted => void decide(accepted)} />}
      {answer.personalization?.sources?.length && <p>Sở thích bạn đã lưu · {answer.personalization.sources.join(", ")}</p>}
      {answer.items.length > 0 && <details className="retail-extra"><summary>Cách tra cứu</summary><p>{answer.mode === "llm_tools" ? `${answer.provider} · ${answer.model} chọn công cụ; trả lời từ dữ liệu` : "Tra cứu từ catalog hiện tại"}</p></details>}<ul className="retail-rows">{answer.items.map(item => <li key={item.id}>
      <span><a href={`#/store/products/${item.id}`}>{label(item)}</a><br />{item.source}</span><Price item={item} />
    </li>)}</ul></div>}
  </section>
}

export function RetailApp({ environment }: { environment?: EnvironmentStatus }) {
  const [path, setPath] = useState(() => location.hash.slice(1))
  const [version, setVersion] = useState(0)
  const [notice, setNotice] = useState("")
  const main = useRef<HTMLElement>(null)
  const [cart, setCart] = useState<Cart>(()=>{try{const saved=JSON.parse(localStorage.getItem("retailops-cart-v1")||"null");if(saved&&typeof saved.key==="string"&&/^[0-9a-f-]{36}$/i.test(saved.key)&&Array.isArray(saved.lines)&&saved.lines.length<=30&&saved.lines.every((l:Cart["lines"][number])=>l.item?.id&&Number.isInteger(l.quantity)&&l.quantity>0&&l.quantity<=99))return saved}catch{}return emptyCart()})
  useEffect(()=>{try{localStorage.setItem("retailops-cart-v1",JSON.stringify(cart))}catch{}},[cart])
  const session = useStore<Account | null>("session", "", version)
  const account = session.data ?? null
  // Route changes keep the current browser session and the in-memory cart.
  useEffect(() => {
    const onHash = () => { setPath(location.hash.slice(1)); setNotice(""); window.scrollTo(0, 0) }
    window.addEventListener("hashchange", onHash)
    return () => window.removeEventListener("hashchange", onHash)
  }, [])
  const route = path.split("?")[0]
  useEffect(() => { main.current?.focus({ preventScroll: true }) }, [path])
  useEffect(() => {
    if (!notice) return
    const timeout = window.setTimeout(() => setNotice(""), 4500)
    return () => window.clearTimeout(timeout)
  }, [notice])
  const id = route.match(/^\/store\/products\/([0-9a-f-]{36})$/i)?.[1]
  if (staffRoute.test(path)) return <Suspense fallback={<LoadingState />}><RetailAdmin environment={environment} /></Suspense>
  function add(item: Product, quantity: number) {
    setCart(current => {
      const row = current.lines.find(l => l.item.id === item.id)
      const lines = row ? current.lines.map(l => l === row ? { ...l, item, quantity: Math.min(l.quantity + quantity, item.available, 99) } : l) :
        [...current.lines, { item, quantity: Math.min(quantity, item.available, 99) }]
      return { key: crypto.randomUUID(), lines }
    })
    setNotice(`Đã thêm ${label(item)} vào giỏ`)
  }
  async function addFromChat(item: Product, quantity: number) {
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 99) throw new Error("Số lượng cần từ 1 đến 99.")
    const fresh = await store<Product>(`products/${encodeURIComponent(item.id)}`)
    const existing = cart.lines.find(line => line.item.id === fresh.id)
    if (!fresh.can_order || (existing?.quantity || 0) + quantity > Math.min(99, fresh.available)) {
      throw new Error("Sản phẩm không đủ hàng cho số lượng này. Vui lòng kiểm tra lại giỏ.")
    }
    if (!existing && cart.lines.length >= 30) throw new Error("Giỏ đã có tối đa 30 sản phẩm khác nhau.")
    add(fresh, quantity)
  }
  const count = cart.lines.reduce((n,l) => n+l.quantity, 0)
  return <div className="retail-shell storefront">
    <a className="skip-link" href="#store-main" onClick={event => {event.preventDefault();main.current?.focus()}}>Đến nội dung chính</a>
    <header className="retail-bar store-header"><a className="store-brand" href="#/store"><ShoppingBasket size={32} strokeWidth={1.8} aria-hidden /><span>RetailOps<strong>Siêu thị mini</strong></span></a>
      <form className="store-search" role="search" key={path} onSubmit={event => {event.preventDefault();const q = String(new FormData(event.currentTarget).get("q") || "").trim();location.hash = `#/store${q ? `?q=${encodeURIComponent(q)}` : ""}`}}>
        <label className="store-sr-only" htmlFor="store-search">Sản phẩm</label><input id="store-search" type="search" name="q" placeholder="Tìm sản phẩm, thương hiệu, mã vạch…" maxLength={120} defaultValue={new URLSearchParams(path.split("?")[1]).get("q") || ""} />
        <button type="submit" aria-label="Tìm kiếm"><Search size={20} aria-hidden /></button></form>
      <nav aria-label="Cửa hàng"><a href="#/store/orders" aria-current={route === "/store/orders" ? "page" : undefined}><ClipboardList size={20} aria-hidden /><span>Đơn của tôi</span></a>
        <a href="#/store/account" aria-current={route === "/store/account" ? "page" : undefined}><UserRound size={20} aria-hidden /><span>Tài khoản</span></a>
        <a className="store-cart-link" href="#/store/cart" aria-current={route === "/store/cart" ? "page" : undefined}><ShoppingBasket size={22} aria-hidden /><span>Giỏ hàng <b>{count}</b></span></a></nav></header>
    <main ref={main} id="store-main" tabIndex={-1} className="retail-main">
      <div className="store-notice" role="status">{notice && <><Check size={18} aria-hidden /><span>{notice}</span><a href="#/store/cart">Xem giỏ</a></>}</div>
      {id ? <Detail key={id} id={id} add={add} /> : route === "/store/cart" ? <CartPage cart={cart} change={setCart} account={account} /> :
        route === "/store/support" ? <Support key={account?.id || "guest"} /> : route === "/store/orders" ?
          account ? <Orders /> : <section className="retail-panel retail-narrow store-account"><ClipboardList size={28} aria-hidden /><h1>Đơn của tôi</h1><p>Đăng nhập để xem và theo dõi đơn của bạn.</p><a className="button primary" href="#/store/account">Đăng nhập</a></section> :
        route.startsWith("/store/policies/") ? <StorePolicy topic={route.split("/").pop() || ""} /> :
        route === "/store/addresses" ? account ? <AddressBook/> : <section className="retail-panel retail-narrow"><h1>Sổ địa chỉ</h1><p>Đăng nhập để quản lý địa chỉ nhận hàng.</p><a className="button primary" href="#/store/account">Đăng nhập</a></section> : route === "/store/account" ? <SignIn account={account} refresh={() => setVersion(v => v + 1)} /> : <Listings key={path} add={add} />}
    </main>
    <footer className="retail-footer store-footer"><div><a className="store-footer-brand" href="#/store"><ShoppingBasket size={24} aria-hidden />RetailOps Siêu thị</a><p>Chọn hàng, kiểm tra giỏ và theo dõi đơn tại một nơi.</p><small>Việt Nam · Giá bán bằng VND</small><EnvironmentNote environment={environment} /></div><nav aria-label="Thông tin cửa hàng"><strong>Mua sắm</strong><a href="#/store">Tất cả sản phẩm</a><a href="#/store/orders">Đơn của tôi</a><a href="#/store/addresses">Sổ địa chỉ</a></nav><nav aria-label="Hỗ trợ và dữ liệu"><strong>Thông tin & hỗ trợ</strong><a href="#/store/support">Hỗ trợ mua hàng</a><a href="/api/v1/store/open-data">Dữ liệu mở ODbL</a><a href="#/admin">Dành cho nhân viên</a></nav></footer>
    <nav className="store-mobile-nav" aria-label="Điều hướng nhanh"><a href="#/store" aria-current={!id && !["/store/cart","/store/orders","/store/account","/store/addresses","/store/support"].includes(route) ? "page" : undefined}><StoreIcon size={22} aria-hidden />Sản phẩm</a><a href="#/store/orders" aria-current={route === "/store/orders" ? "page" : undefined}><ClipboardList size={22} aria-hidden />Đơn của tôi</a><a href="#/store/cart" aria-current={route === "/store/cart" ? "page" : undefined}><span><ShoppingBasket size={22} aria-hidden /><b>{count}</b></span>Giỏ hàng</a><ShoppingChat key={account?.id || "guest"} onAdd={addFromChat} signedIn={!!account} /></nav>
  </div>
}

function StorePolicy({ topic }: { topic: string }) {
  return <Load result={useStore<{title:string;content:string;version:number;source:string}>(`policies/${encodeURIComponent(topic)}`)}>{p =>
    <section className="retail-panel"><h1>{p.title}</h1><p>{p.content}</p><p>Nguồn: {p.source} · phiên bản {p.version}</p></section>}</Load>
}
