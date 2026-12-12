import { useState, type FormEvent } from "react"
import { DataCollection } from './DataCollection'
import { Load, Terms, Photo } from "./RetailStore"
import { store, useStore, json, label, vnd, type Facets, type Product, type Quality, type Result, type Source } from "./storeApi"
import { Drawer, EmptyState, FilterBar, Input, nativeDateHint, Pagination, SearchField, Select, StatusBadge } from "./ui"
import { formatDate, formatProductIdentity, formatQuantity } from "./ui/formatters"

type Job = { id: string; state: string; products: number; created_at: string; error: string | null; requests: number; rejected: number | null; duplicates: number | null }

type Action = (path: string, init: RequestInit) => Promise<boolean>

type History = { audit: { action: string; version: number; actor: string; detail: string; created_at: string }[]
  prices: { amount_vnd: number; version: number; approved_at: string }[] }

function text(data: FormData, key: string) { return String(data.get(key) || "").trim() || null }

export function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true)
    const form = new FormData(event.currentTarget)
    try {
      await store("staff/login", json({ username: String(form.get("username")), password: String(form.get("password")) }))
      onLogin("session")
    }
    catch (error) { setError((error as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="retail-panel retail-narrow"><h1>Đăng nhập nhân viên</h1>
    <form className="retail-form" onSubmit={submit}>
      <label>Tài khoản<input name="username" required autoComplete="username" maxLength={64} autoCapitalize="none" /></label>
      <label>Mật khẩu<input type="password" name="password" required autoComplete="current-password" minLength={12} maxLength={128} /></label>
      <button className="button primary" disabled={busy}>Vào quản trị</button>
    </form>{error && <p role="alert">{error}</p>}<a href="#/store">Về cửa hàng</a>
  </section>
}

function CatalogUrlField({ label, name, value }: { label: string; name: string; value?: string | null }) {
  return <div className="catalog-url-field"><label>{label}<input type="url" name={name} defaultValue={value ?? ""} /></label>
    {value && <details><summary>URL đầy đủ đang lưu · {label}</summary><p className="catalog-url-value">{value}</p></details>}
  </div>
}

function ProductForm({ item, facets, sources, action }: { item?: Product; facets?: Facets; sources?: Source[]; action: Action }) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const ref = text(data, "reference_vnd")
    const mutation = {
      name: text(data, "name"), name_vi: text(data, "name_vi"), brand_id: text(data, "brand_id"),
      category_id: text(data, "category_id"), package: text(data, "package"), description: text(data, "description"),
      image_url: text(data, "image_url"), source_item_url: text(data, "source_item_url"), source_id: text(data, "source_id"),
      reference_vnd: ref ? Number(ref) : null, reference_url: text(data, "reference_url"),
      price_observed_on: text(data, "price_observed_on"), observed_at: item?.observed_at,
    }
    const passed = await action(item ? `staff/products/${item.id}` : "staff/products", json(item ?
      { ...mutation, expected_version: item.current_version } :
      { ...mutation, sku: text(data, "sku")?.toUpperCase(), barcode: text(data, "barcode") }, item ? "PUT" : "POST"))
    if (passed && !item) form.reset()
  }
  return <form className="retail-form catalog-product-form" onSubmit={submit}>
    {!item && <><label>SKU<input name="sku" required maxLength={40} /></label>
      <label>Barcode GTIN<input name="barcode" inputMode="numeric" maxLength={14} /></label></>}
    <label>Tên trên chứng từ hoặc nguồn<input name="name" required maxLength={240} defaultValue={item?.name} /></label>
    <label>Tên tiếng Việt<input name="name_vi" maxLength={240} defaultValue={item?.name_vi ?? ""} /></label>
    <label>Thương hiệu<select name="brand_id" defaultValue={item?.brand_id ?? ""}>
      <option value="">Chưa xác định</option><Terms items={facets?.brands} /></select></label>
    <label>Danh mục<select name="category_id" defaultValue={item?.category_id ?? ""}>
      <option value="">Chưa phân loại</option><Terms items={facets?.categories} tree /></select></label>
    <label>Quy cách<input name="package" maxLength={120} defaultValue={item?.package ?? ""} /></label>
    <label>Nguồn đã khai báo<select name="source_id" required defaultValue={item?.source_id ?? ""}>
      <option value="">Chọn nguồn</option>{sources?.map(source => <option key={source.id} value={source.id}>{source.name}</option>)}</select></label>
    <CatalogUrlField label="URL ảnh" name="image_url" value={item?.image_url} />
    <CatalogUrlField label="URL sản phẩm nguồn" name="source_item_url" value={item?.source_item_url} />
    <label>Giá tham chiếu VND<input type="number" min={1} max={9999999999} name="reference_vnd" defaultValue={item?.reference_vnd ?? ""} /></label>
    <Input label="Ngày quan sát" type="date" name="price_observed_on" defaultValue={item?.price_observed_on ?? ""} hint={nativeDateHint} />
    <CatalogUrlField label="URL quan sát giá" name="reference_url" value={item?.reference_url} />
    <label className="span">Mô tả<textarea name="description" maxLength={1800} defaultValue={item?.description ?? ""} /></label>
    <button className="button primary">{item ? "Lưu phiên bản nháp" : "Thêm sản phẩm nháp"}</button>
  </form>
}

function ReviewForm({ item, action }: { item: Product; action: Action }) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const operation = String(data.get("operation"))
    const evidence = text(data, "evidence")
    const version = operation === "price" ? item.published_version : item.current_version
    const body = operation === "receipt" ? { evidence, quantity: Number(data.get("amount")) } :
      operation === "price" ? { evidence, version, amount_vnd: Number(data.get("amount")) } : { evidence, version }
    if (await action(`staff/products/${item.id}/${operation}`, json(body))) form.reset()
  }
  return <form className="retail-form" onSubmit={submit}>
    <label>Thao tác<select name="operation">
      <option value="publish">Duyệt và phát hành</option><option value="retire">Ngừng bán</option>
      <option value="price" disabled={!item.published_version}>Xác nhận giá bán VND</option>
      <option value="verify-image" disabled={!item.image_url}>Kiểm tra ảnh nguồn</option>
    </select></label>
    <label>Giá bán VND<input name="amount" type="number" min={1} max={9999999999} /></label>
    <label>Mã chứng từ hoặc ghi chú duyệt<input name="evidence" required maxLength={240} /></label>
    <button className="button secondary">Xác nhận thao tác</button>
    <a href="#/admin/purchases">Nhập kho qua đơn nhập và phiếu nhận hàng</a>
  </form>
}

function ItemHistory({ id, token, revision }: { id: string; token: string; revision: number }) {
  return <Load result={useStore<History>(`staff/products/${id}/history`, token, revision)}>{data => <>
    <h3>Lịch sử cập nhật</h3>
    {data.audit.length ? <ul className="retail-rows">{data.audit.map((event, index) => <li key={index}>
      <span>{event.action} · phiên bản {event.version ?? "—"} · {event.actor}</span><small>{event.detail}</small>
    </li>)}</ul> : <p>Chưa có thao tác.</p>}
    <h3>Giá bán từng được duyệt</h3>
    {data.prices.length ? <ul className="retail-rows">{data.prices.map((price, index) => <li key={index}>
      {vnd(price.amount_vnd)} · phiên bản {price.version} · {formatDate(price.approved_at)}
    </li>)}</ul> : <p>Chưa có giá bán được duyệt.</p>}</>}</Load>
}

export function Taxonomy({ facets, action, kind }: { facets?: Facets; action: Action; kind?: "categories" | "brands" }) {
  async function submit(event: FormEvent<HTMLFormElement>, type: "categories" | "brands") {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const id = text(data, "id")
    const body = type === "categories" ? { name: text(data, "name"), parent_id: text(data, "parent_id") } : { name: text(data, "name") }
    if (await action(`staff/${type}${id ? `/${id}` : ""}`, json(body, id ? "PUT" : "POST"))) form.reset()
  }
  return <section className="retail-panel"><h2>Danh mục và thương hiệu</h2>
    {kind !== "brands" && <form className="retail-form" onSubmit={event => submit(event, "categories")}>
      <label>Danh mục cần sửa<select name="id"><option value="">Tạo mới</option><Terms items={facets?.categories} tree /></select></label>
      <label>Tên danh mục<input name="name" required maxLength={120} /></label>
      <label>Danh mục cha<select name="parent_id"><option value="">Cấp gốc</option><Terms items={facets?.categories} tree /></select></label>
      <button className="button secondary">Lưu danh mục</button>
    </form>}
    {kind !== "categories" && <form className="retail-form" onSubmit={event => submit(event, "brands")}>
      <label>Thương hiệu cần sửa<select name="id"><option value="">Tạo mới</option><Terms items={facets?.brands} /></select></label>
      <label>Tên thương hiệu<input name="name" required maxLength={120} /></label>
      <button className="button secondary">Lưu thương hiệu</button>
    </form>}
  </section>
}

export function SourcePanel({ token, revision, action, sources, admin = true }: { token: string; revision: number; action: Action; sources?: Source[]; admin?: boolean }) {
  const jobs = useStore<Job[]>("staff/source-runs", token, revision)
  const quality = useStore<Quality>("staff/quality", token, revision)
  const [invalid, setInvalid] = useState("")
  async function newSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    if (await action("staff/sources", json(Object.fromEntries(new FormData(form))))) form.reset()
  }
  async function importFeed(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setInvalid("")
    const form = event.currentTarget
    const data = new FormData(form)
    const selected = sources?.find(source => source.id === data.get("source"))
    const file = data.get("file")
    if (!(file instanceof File) || !selected || file.size > 1024 * 1024) { setInvalid("Chọn nguồn và tệp JSON tối đa 1 MB."); return }
    let items
    try { items = JSON.parse(await file.text()) }
    catch { setInvalid("Không đọc được JSON."); return }
    if (!Array.isArray(items)) { setInvalid("Tệp cần chứa mảng sản phẩm."); return }
    const { name, url, license, evidence } = selected
    if (await action("staff/import", json({ source: { name, url, license, evidence }, items }))) form.reset()
  }
  return <div className="retail-admin">
    <DataCollection token={token} admin={admin} />
    <details><summary>Nâng cao: chất lượng, feed có quyền và lịch sử cũ</summary>
    <section className="retail-panel"><h2>Chất lượng dữ liệu</h2>
      <Load result={quality}>{data => <p>{data.published}/{data.total} mục đã công bố · {data.names_vi} tên Việt · {data.verified_images}/{data.image_urls} ảnh đã kiểm HTTP · {data.reference_prices} giá tham chiếu · {data.ready_to_sell} SKU đủ điều kiện bán.<br />
        {data.brands} có thương hiệu · {data.categories} có danh mục · {data.packages} có quy cách.</p>}</Load>
    </section>
    <section className="retail-panel"><h2>Nguồn và nhập danh mục</h2>
      <ul className="retail-rows">{sources?.map(source => <li key={source.id}><span>{source.name}</span><span>{source.license}</span></li>)}</ul>
      {admin && <form className="retail-form" onSubmit={newSource}>
        <label>Tên nguồn<input name="name" required maxLength={120} /></label>
        <label>URL tham chiếu<input name="url" required type="url" /></label>
        <label>Điều kiện tái sử dụng<input name="license" required maxLength={120} /></label>
        <label>Chứng từ hoặc bằng chứng quyền<input name="evidence" required maxLength={240} /></label>
        <button className="button secondary">Khai báo nguồn</button>
      </form>}
      <form className="retail-form" onSubmit={importFeed}>
        <label>Nguồn đã duyệt<select name="source" required><option value="">Chọn nguồn</option>
          {sources?.map(source => <option key={source.id} value={source.id}>{source.name}</option>)}</select></label>
        <label>Tệp danh mục (.json)<input name="file" type="file" required accept=".json,application/json" /></label>
        <button className="button primary">Nhập vào bản nháp</button>
      </form>
      <p>Mảng JSON gồm SKU, tên gốc và các trường có nguồn. Xem hợp đồng tại <a href="/docs">API</a>.</p>
      {invalid && <p role="alert">{invalid}</p>}
    </section>
    <section className="retail-panel"><h2>Lịch sử thu thập</h2>
      <button className="button secondary" onClick={() => action("staff/catalog/runs", { method: "POST" })}>Xếp job nguồn mở</button>
      <Load result={jobs}>{rows => rows.length ? <ul className="retail-rows">{rows.map(row => <li key={row.id}>
        <span>{row.created_at.slice(0, 10)} · {row.state} · {row.products} mục · {row.requests} request
          {row.rejected !== null && ` · loại ${row.rejected}, trùng ${row.duplicates}`}{row.error && ` · ${row.error}`}</span>
        {(row.state === "ready" || row.state === "published") && <button className="button secondary"
          onClick={() => action(`staff/source-runs/${row.id}/stage`, { method: "POST" })}>Đưa vào bản nháp</button>}
      </li>)}</ul> : <p>Chưa có job.</p>}</Load>
    </section>
    </details>
  </div>
}

export function CatalogPanel({ token, revision, action, facets, sources, admin }: { token: string; revision: number; action: Action; facets?: Facets; sources?: Source[]; admin: boolean }) {
  const [query, setQuery] = useState({ params: "", offset: 0 })
  const [expanded, setExpanded] = useState("")
  const [selected, select] = useState<Record<string, number>>({})
  const [selectedPrices, setSelectedPrices] = useState<Record<string, { sku: string; label: string; version: number; amount: string; reference_vnd: number | null; package: string | null; stock_unit: string; reference_url: string | null; price_observed_on: string | null }>>({})
  const [priceEvidence, setPriceEvidence] = useState("")
  const [priceReason, setPriceReason] = useState("")
  const [pricePreview, setPricePreview] = useState("")
  const priceSignature = JSON.stringify({selectedPrices,priceEvidence,priceReason})
  const pricePreviewReady = pricePreview === priceSignature
  const referencePending = new URLSearchParams(query.params).get("reference_pending") === "true"
  const pageSize = referencePending ? 100 : 20
  const rows = useStore<Result<Product>>(`staff/products?${query.params}&limit=${pageSize}&offset=${query.offset}`, token, revision)
  function priceDraft(item: Product) {
    return { sku: item.sku, label: label(item), version: item.published_version!, amount: "", reference_vnd: item.reference_vnd,
      package:item.package,stock_unit:item.stock_unit,reference_url:item.reference_url,price_observed_on:item.price_observed_on }
  }
  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const params = new URLSearchParams()
    new FormData(event.currentTarget).forEach((value, key) => { if (value) params.set(key, String(value)) })
    select({}); setQuery({ params: params.toString(), offset: 0 })
  }
  async function release(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const explanation = text(new FormData(event.currentTarget), "evidence")
    if (await action("staff/release", json({ evidence: explanation,
      items: Object.entries(selected).map(([id, version]) => ({ id, version })) }))) select({})
  }
  async function approvePrices(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const evidence = `${priceEvidence.trim()}; Lý do: ${priceReason.trim()}`
    const items = Object.entries(selectedPrices).map(([product_id, item]) => ({
      product_id, version: item.version, amount_vnd: Number(item.amount),
    }))
    if (!priceEvidence.trim() || !priceReason.trim() || evidence.length > 240 || items.some(item => !Number.isInteger(item.amount_vnd) || item.amount_vnd <= 0 || item.amount_vnd > 9999999999)) return
    if (!pricePreviewReady) {setPricePreview(priceSignature); return}
    if (await action("staff/prices/bulk", json({ items, evidence }))) {
      setSelectedPrices({})
      setPriceEvidence("")
      setPriceReason(""); setPricePreview("")
    }
  }
  return <div className="retail-admin">

    <section className="retail-panel"><details><summary>Thêm sản phẩm</summary>
      <ProductForm action={action} facets={facets} sources={sources} /></details></section>
    <section className="retail-panel"><h2>Danh sách sản phẩm</h2>
      <FilterBar onSubmit={filter}>
        <SearchField label="Tìm tên hoặc mã" name="q" maxLength={120} />
        <Select label="Danh mục" name="category"><option value="">Tất cả</option><Terms items={facets?.categories} tree /></Select>
        <Select label="Thương hiệu" name="brand"><option value="">Tất cả</option><Terms items={facets?.brands} /></Select>
        <Select label="Trạng thái" name="state"><option value="">Tất cả</option><option value="draft">Nháp</option>
          <option value="published">Đã công bố</option><option value="retired">Ngừng bán</option></Select>
        {admin && <label><input type="checkbox" name="reference_pending" value="true" /> Có giá tham chiếu, chờ duyệt giá bán</label>}
        {admin && <label><input type="checkbox" name="sale_missing" value="true" /> Chưa có giá bán, kể cả thiếu tham chiếu</label>}
        <button className="button primary">Lọc</button>
      </FilterBar>
      {Object.keys(selected).length > 0 && <form className="retail-form" onSubmit={release}>
        <label>Bằng chứng duyệt lô<input name="evidence" required maxLength={240} /></label>
        <button className="button primary">Công bố {Object.keys(selected).length} mục đã chọn</button>
      </form>}
      {admin && Object.keys(selectedPrices).length > 0 && <form className="retail-form catalog-price-approval" onSubmit={approvePrices}>
        <h3>Duyệt giá bán hàng loạt</h3>
        <button type="button" className="button secondary" onClick={() => setSelectedPrices({})}>Bỏ chọn tất cả giá</button>
        <p>Admin nhập giá VND theo từng SKU. Giá tham chiếu chỉ là bằng chứng, không được tự chuyển thành giá bán.</p>
        <button type="button" className="button secondary" onClick={() => setSelectedPrices(current =>
          Object.fromEntries(Object.entries(current).map(([id, item]) => [id, {
            ...item, amount: item.reference_vnd !== null ? String(item.reference_vnd) : item.amount,
          }]))
        )}>Điền giá tham chiếu vào bản nháp để chỉnh sửa</button>
        {Object.entries(selectedPrices).map(([id, item]) => <label key={id}>{item.label} · {item.sku} · phiên bản {item.version}
          <small>Quy cách {item.package || "Chưa có bằng chứng"} · đơn vị bán/tồn: {item.stock_unit}</small>
          {item.reference_vnd !== null && <small>Giá tham chiếu {vnd(item.reference_vnd)} · {item.price_observed_on || "Chưa rõ ngày"} · chỉ là gợi ý nháp</small>}
          {item.reference_url && <a href={item.reference_url} target="_blank" rel="noreferrer">Nguồn giá tham chiếu</a>}
          <input type="number" min={1} max={9999999999} required value={item.amount}
            onChange={event => setSelectedPrices(current => ({ ...current, [id]: { ...current[id], amount: event.target.value } }))} />
        </label>)}
        <label>Bằng chứng duyệt chung<input required maxLength={120} value={priceEvidence} onChange={event => setPriceEvidence(event.target.value)} placeholder="Mã bảng giá / chứng từ / URL đã đối chiếu" /></label>
        <label>Lý do duyệt giá<input required maxLength={100} value={priceReason} onChange={event => setPriceReason(event.target.value)} /></label>
        {pricePreviewReady && <section aria-label="Xem trước lô giá bán"><h4>Kiểm tra toàn bộ lô trước khi xác nhận</h4>
          <ul>{Object.entries(selectedPrices).map(([id,item])=><li key={id}>{item.sku} · {item.label} · {item.package || "Chưa rõ quy cách"} · {item.stock_unit} · v{item.version}: <strong>{vnd(Number(item.amount))}</strong></li>)}</ul>
          <p>{priceEvidence} · Lý do: {priceReason}. Chỉnh sửa bất kỳ trường nào sẽ yêu cầu xem trước lại.</p>
        </section>}
        <button className="button primary">{pricePreviewReady ? "Xác nhận duyệt" : "Xem trước"} {Object.keys(selectedPrices).length} giá bán</button>
      </form>}
      <Load result={rows}>{page => <>
        {admin && referencePending && page.items.length > 0 && <button type="button" className="button secondary"
          onClick={() => setSelectedPrices(current => ({
            ...Object.fromEntries(page.items.map(item => [item.id, priceDraft(item)])), ...current,
          }))}>Chọn {page.items.length} giá tham chiếu trên trang</button>}
        {!page.items.length && <EmptyState>Thử tìm tên, SKU hoặc barcode khác; chọn Tất cả để mở rộng bộ lọc.</EmptyState>}
        <ul className="retail-rows">{page.items.map(item => <li key={item.id}>
          <div className="backoffice-product"><Photo item={item}/><span><strong>{label(item)}</strong><br />{formatProductIdentity(item)} · <StatusBadge domain="catalog" value={item.active ? item.published_version === item.current_version ? "published" : "draft" : "retired"} />
            {" · "}{item.sale_vnd === null ? "Chưa có giá bán" : vnd(item.sale_vnd)} · Khả dụng {formatQuantity(item.available, item.stock_unit)}</span></div>
          <div className="retail-controls">
            {admin && item.active && item.published_version && item.sale_vnd === null && <button type="button" className="button secondary"
              aria-pressed={selectedPrices[item.id] !== undefined} onClick={() => setSelectedPrices(current => {
                if (current[item.id]) { const rest = { ...current }; delete rest[item.id]; return rest }
                return { ...current, [item.id]: priceDraft(item) }
              })}>{selectedPrices[item.id] ? "Bỏ chọn giá" : "Chọn duyệt giá"}</button>}
            {item.active && item.current_version !== item.published_version && <button type="button" className="button secondary"
              aria-pressed={selected[item.id] !== undefined} onClick={() => select(current => {
                if (current[item.id] === undefined) return { ...current, [item.id]: item.current_version }
                const rest = { ...current }; delete rest[item.id]; return rest
              })}>{selected[item.id] ? "Bỏ chọn" : "Chọn duyệt"}</button>}
            <button className="button secondary" aria-expanded={expanded === item.id} onClick={() => setExpanded(expanded === item.id ? "" : item.id)}>Chi tiết</button>
          </div>
          {expanded === item.id && <Drawer open title={`Chi tiết · ${label(item)}`} onClose={() => setExpanded("")}>
            <p>{formatProductIdentity(item)}</p>
            <ProductForm item={item} facets={facets} sources={sources} action={action} />
            <ReviewForm item={item} action={action} /><ItemHistory id={item.id} token={token} revision={revision} />
          </Drawer>}
        </li>)}</ul>
        <Pagination page={query.offset / pageSize + 1} hasNext={page.has_more} onPage={page => setQuery({ ...query, offset: (page - 1) * pageSize })} />
      </>}</Load>
    </section>
  </div>
}
