import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import { Package, Search, ShoppingBasket, Store as StoreIcon } from "lucide-react"
import { store, useStore, vnd, json, label, type Account, type Facets, type Product, type Order, type Result, type Term } from "./storeApi"
import { AdminPortal as RetailAdmin } from "./AdminPortal"
import "./retail.css"
import { ShoppingChat } from "./ShoppingChat"
import { Button, CopyOrderId, EmptyState, ErrorState, LoadingState } from "./ui"
import { formatBusinessId, formatDate, formatError, formatOrderLabel } from "./ui/formatters"

type Cart = { key: string; lines: { item: Product; quantity: number }[] }
const emptyCart = (): Cart => ({ key: crypto.randomUUID(), lines: [] })
export const staffRoute = /^\/(?:admin|commerce-admin|overview|automation|forecast|rfm|sales|customers|quality)(?:[/?]|$)/

export function Load<T>({ result, children }: { result: { data?: T; error?: string }; children: (data: T) => ReactNode }) {
  if (result.error) return <ErrorState message={formatError(result.error)} />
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
  const form = useRef<HTMLFormElement>(null)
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
  function clearFilters() {
    form.current?.reset()
    setFilter({ q: "", category: "", brand: "", offset: 0 })
    form.current?.querySelector<HTMLInputElement>('[name="q"]')?.focus()
  }
  return <>
    <section className="retail-hero"><StoreIcon size={26} aria-hidden /><h1>Gian hàng siêu thị mini</h1>
      <p>Tìm sản phẩm theo tên hoặc thương hiệu, xem giá và chọn hàng cho giỏ của bạn.</p></section>
    <form ref={form} className="retail-filters" onSubmit={submit}>
      <label>Sản phẩm<input name="q" placeholder="Tên, thương hiệu, SKU hoặc barcode" maxLength={120} /></label>
      <label>Danh mục<select name="category"><option value="">Tất cả</option><Terms items={facets.data?.categories} tree /></select></label>
      <label>Thương hiệu<select name="brand"><option value="">Tất cả</option><Terms items={facets.data?.brands} /></select></label>
      <button className="button primary"><Search size={16} /> Tìm kiếm</button>
    </form>
    <Load result={listing}>{page => <>
      {!page.items.length && <EmptyState title="Không tìm thấy sản phẩm" action={<Button variant="secondary" onClick={clearFilters}>Xóa bộ lọc</Button>}>
        Thử tên, SKU hoặc barcode khác, hoặc xóa bộ lọc để xem tất cả sản phẩm.
      </EmptyState>}
      <div className="retail-grid">{page.items.map(item => <article key={item.id} className="retail-card">
        <a href={`#/store/products/${item.id}`}><Photo item={item} /><h2>{label(item)}</h2></a>
        <p>{[item.brand, item.package].filter(Boolean).join(" · ") || "Quy cách chưa được nguồn cung cấp"}</p><Price item={item} />
        <Purchase item={item} add={add} />
      </article>)}</div>
      <div className="retail-actions">
        {filter.offset > 0 && <button className="button secondary" onClick={() => setFilter({ ...filter, offset: filter.offset - 12 })}>Trang trước</button>}
        {page.has_more && <button className="button secondary" onClick={() => setFilter({ ...filter, offset: filter.offset + 12 })}>Trang sau</button>}
      </div>
    </>}</Load>
  </>
}

function Detail({ id, add }: { id: string; add: (product: Product, quantity: number) => void }) {
  return <Load result={useStore<Product>(`products/${encodeURIComponent(id)}`)}>{item => <section className="retail-detail">
    <Photo key={item.id} item={item} /><div><a href="#/store">← Danh mục</a><h1>{label(item)}</h1>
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
  if (account) return <section className="retail-panel"><h1>Tài khoản</h1><p>{account.email}</p><a href="#/store/addresses">Sổ địa chỉ</a>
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
  return <section className="retail-panel"><h1>Giỏ hàng và xác nhận đơn</h1>
    {!cart.lines.length ? <p>Giỏ chưa có sản phẩm.</p> : <><ul className="retail-rows">{cart.lines.map(line => {
      const item=fresh.find(p=>p.id===line.item.id)||line.item
      return <li key={item.id} className="retail-cart-line"><a href={`#/store/products/${item.id}`} aria-label={`Xem ${label(item)}`}><Photo item={item}/></a><span><strong>{label(item)}</strong><br/>Đơn giá: {item.sale_vnd?vnd(item.sale_vnd):"Chưa có giá bán duyệt"}<br/>{!item.can_order&&reason(item)}</span>
      <label>Số lượng<input type="number" min={1} max={99} value={line.quantity} disabled={busy}
      onChange={e=>{const n=Number(e.target.value);if(Number.isInteger(n)&&n>=1&&n<=99)change({key:crypto.randomUUID(),lines:cart.lines.map(l=>l.item.id===item.id?{...l,quantity:n}:l)})}} /></label>
      <strong>Thành tiền: {item.sale_vnd?vnd(item.sale_vnd*line.quantity):"Chưa xác định"}</strong>
      <button className="button secondary" disabled={busy} onClick={()=>change({key:crypto.randomUUID(),lines:cart.lines.filter(l=>l.item.id!==item.id)})}>Bỏ</button></li>})}</ul>
      <p>Tổng tiền hàng: <strong>{ready?vnd(total):"Đang kiểm tra…"}</strong></p>
      {account ? <form className="retail-form retail-checkout" onSubmit={submit}>
        <label>Phương thức nhận<select value={method} onChange={e=>setMethod(e.target.value)}><option value="pickup">Nhận tại cửa hàng · không phí giao</option><option value="delivery">Giao đến địa chỉ · chờ báo phí riêng</option></select></label>
        <label>Phương thức thanh toán<select value={paymentMethod} onChange={e=>setPaymentMethod(e.target.value)}><option value="cod">Thanh toán khi nhận hàng (COD)</option><option value="vnpay" disabled={!paymentOptions.data?.vnpay_sandbox}>VNPAY Sandbox{paymentOptions.data?.vnpay_sandbox?"":" · chưa cấu hình merchant"}</option></select></label>
        <label>Địa chỉ đã lưu<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Nhập thông tin mới</option>{addresses.data?.map(a=><option value={a.id} key={a.id}>{a.recipient} · {a.address_line}, {a.locality}</option>)}</select></label>
        {!selected&&<AddressFields/>}<a href="#/store/addresses">Quản lý sổ địa chỉ</a>
        <p>{method==="delivery"?"Tổng hiện tại chỉ gồm tiền hàng. Nhân viên báo phí; bạn phải duyệt phí trước khi xác nhận giao.":"Nhận tại cửa hàng, thanh toán khi nhận. Chưa thu tiền trực tuyến."}</p>
        <label><input type="checkbox" required/>Tôi đã kiểm tra sản phẩm, số lượng, thông tin nhận và tiền hàng.</label>
        <button className="button primary" disabled={busy||blocked}>Đặt hàng</button>
      </form>:<a href="#/store/account">Đăng nhập để đặt giữ hàng</a>}</>}
    {error&&<p role="alert">{error}</p>}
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
  return <section className="retail-panel"><h1>Đơn của tôi</h1>{error&&<p role="alert">{error}</p>}
    <Load result={list}>{rows=>rows.length ? <ul className="retail-rows">{rows.map(o=><li key={o.id}>
      <div><strong>Đơn {orderIdText(o.id)}</strong><p>Ngày đặt: {orderDate(o.created_at)}</p>
      <p>{o.items.map((i,index)=><span key={index}>{index>0&&" · "}{i.name} × {i.quantity}</span>)}</p>
      <p>Tiền hàng: <strong>{vnd(o.total_vnd)}</strong> · {orderLabel(o.order_state)} · {orderLabel(o.payment_state)}</p></div>
      <div className="retail-actions"><button className="button secondary" onClick={()=>select(o.id)}>Xem chi tiết</button>
      {o.status==="reserved"&&<button disabled={busy} onClick={()=>action(`orders/${o.id}/cancel`)}>Hủy giữ hàng</button>}</div>
    </li>)}</ul>:<p>Chưa có đơn hàng. <a href="#/store">Chọn sản phẩm</a></p>}</Load>
    {selected&&<Load result={detail}>{o=><><OrderSummary order={o}/>{o.payment_method==="vnpay"&&o.payment_state!=="paid"&&!["cancelled","expired","completed"].includes(o.order_state)&&<button disabled={busy} onClick={async()=>{setBusy(true);try{const r=await store<{payment_url:string}>(`orders/${o.id}/payment`,{method:"POST"});location.assign(r.payment_url)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>Mở VNPAY Sandbox</button>}{o.fulfillment==="delivery"&&!o.fee_accepted&&o.shipping_fee_vnd!==null&&o.status==="reserved"&&<button disabled={busy} onClick={()=>action(`orders/${o.id}/accept-fee`,{version:o.version,evidence:"Khách xác nhận phí"})}>Chấp nhận phí {vnd(o.shipping_fee_vnd)}</button>}</>}</Load>}
  </section>
}
export type OrderView={id:string;created_at:string;total_vnd:number;status:string;order_state:string;payment_state:string;payment_method:string;payments:{method:string;amount_vnd:number;reference:string;actor:string;evidence:string;review_required:boolean;created_at:string}[];payment_checks:{source:string;result:string;actor:string;created_at:string}[];shipping_state:string;fulfillment:string;version:number;shipping_fee_vnd:number|null;fee_accepted:boolean;recipient:Record<string,string>|null;expires_at:string;items:{sku:string;name:string;price_vnd:number;quantity:number}[];events:{state:string;actor:string;evidence:string;created_at:string}[]}
export function OrderSummary({order:o}:{order:OrderView}){return <section><h2>Chi tiết đơn hàng</h2><CopyOrderId key={o.id} value={o.id} /><p>Ngày đặt: {orderDate(o.created_at)}</p><p>Thanh toán: {orderLabel(o.payment_method)}</p><p>{orderLabel(o.order_state)} · {orderLabel(o.payment_state)} · {orderLabel(o.shipping_state)}</p><p>{o.fulfillment==="pickup"?"Nhận tại cửa hàng":"Giao đến địa chỉ"} · {Object.values(o.recipient||{}).join(" · ")}</p><ul>{o.items.map(i=><li key={i.sku}>{i.name} × {i.quantity} · {vnd(i.price_vnd*i.quantity)}</li>)}</ul><p>Tiền hàng {vnd(o.total_vnd)} · Phí giao {o.fulfillment==="pickup"?vnd(0):o.shipping_fee_vnd===null?"Chưa báo phí":vnd(o.shipping_fee_vnd)} · <strong>Tổng {o.fulfillment==="pickup"?vnd(o.total_vnd):o.shipping_fee_vnd===null?"Chờ báo phí":vnd(o.total_vnd+o.shipping_fee_vnd)}</strong></p><p>Hạn giữ: {formatDate(o.expires_at)}</p><h3>Lịch sử thanh toán</h3>{!o.payments.length&&<p>Chưa có chứng từ thu tiền.</p>}<ul>{o.payments.map((p,i)=><li key={i}>{orderLabel(p.method)} · {vnd(p.amount_vnd)} · {p.reference} · {p.actor} · {p.evidence} · {orderDate(p.created_at)}{p.review_required&&<strong> · Cần nhân viên kiểm tra/hoàn tiền; không tự khôi phục đơn.</strong>}</li>)}</ul><details className="retail-extra"><summary>Lịch sử và mã đầy đủ</summary><p>{o.id}</p><ul>{o.payment_checks.map((c,i)=><li key={"p"+i}>{c.source} · {c.result} · {c.actor} · {orderDate(c.created_at)}</li>)}</ul><ul>{o.events.map((e,i)=><li key={i}>{orderLabel(e.state)} · {e.actor} · {e.evidence} · {formatDate(e.created_at)}</li>)}</ul></details></section>}

function Support() {
  const [answer, setAnswer] = useState<{ answer: string; items: Product[]; mode:string; provider:string|null; model:string|null }>()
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
    {answer && <div role="status"><p>{answer.answer}</p><p>{answer.mode === "llm_tools" ? `${answer.provider} · ${answer.model} chọn công cụ; trả lời từ dữ liệu` : "Local fallback · tra cứu quy tắc"}</p><ul className="retail-rows">{answer.items.map(item => <li key={item.id}>
      <span><a href={`#/store/products/${item.id}`}>{label(item)}</a><br />{item.source}</span><Price item={item} />
    </li>)}</ul></div>}
  </section>
}

export function RetailApp() {
  const [path, setPath] = useState(() => location.hash.slice(1))
  const [version, setVersion] = useState(0)
  const [notice, setNotice] = useState("")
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
  const id = route.match(/^\/store\/products\/([0-9a-f-]{36})$/i)?.[1]
  if (staffRoute.test(path)) return <RetailAdmin />
  function add(item: Product, quantity: number) {
    setCart(current => {
      const row = current.lines.find(l => l.item.id === item.id)
      const lines = row ? current.lines.map(l => l === row ? { ...l, quantity: Math.min(l.quantity + quantity, item.available, 99) } : l) :
        [...current.lines, { item, quantity: Math.min(quantity, item.available, 99) }]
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
        route.startsWith("/store/policies/") ? <StorePolicy topic={route.split("/").pop() || ""} /> :
        route === "/store/addresses" ? account ? <AddressBook/> : <p>Đăng nhập để quản lý địa chỉ.</p> : route === "/store/account" ? <SignIn account={account} refresh={() => setVersion(v => v + 1)} /> : <Listings add={add} />}
    </main>
    <footer className="retail-footer"><span>RetailOps · Việt Nam · VND</span><a href="/api/v1/store/open-data">Dữ liệu mở ODbL</a><a href="#/admin">Nhân viên</a></footer>
    <ShoppingChat key={account?.id || "guest"} />
  </div>
}

function StorePolicy({ topic }: { topic: string }) {
  return <Load result={useStore<{title:string;content:string;version:number;source:string}>(`policies/${encodeURIComponent(topic)}`)}>{p =>
    <section className="retail-panel"><h1>{p.title}</h1><p>{p.content}</p><p>Nguồn: {p.source} · phiên bản {p.version}</p></section>}</Load>
}
