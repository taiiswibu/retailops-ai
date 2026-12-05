import { useState, type FormEvent } from "react"
import { Load, Terms } from "./RetailStore"
import { store, useStore, json, label, vnd, type Facets, type Product, type Quality, type Result, type Source } from "./storeApi"

type Job = { id: string; state: string; products: number; created_at: string; error: string | null; requests: number; rejected: number | null; duplicates: number | null }
type Report = { id: string; content: string; state: string; delivery_mode?: string }
type Action = (path: string, init: RequestInit) => Promise<boolean>
type Summary = { published: number; customers: number; reservations: number; reserved_vnd: number }
type History = { audit: { action: string; version: number; actor: string; detail: string; created_at: string }[]
  prices: { amount_vnd: number; version: number; approved_at: string }[] }

function text(data: FormData, key: string) { return String(data.get(key) || "").trim() || null }

function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true)
    const token = String(new FormData(event.currentTarget).get("token")).trim()
    try { await store("staff/session", {}, token); onLogin(token) }
    catch (error) { setError((error as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="retail-panel retail-narrow"><h1>Đăng nhập nhân viên</h1>
    <form className="retail-form" onSubmit={submit}>
      <label>Mã Admin hoặc Manager<input type="password" name="token" required autoComplete="off" /></label>
      <button className="button primary" disabled={busy}>Vào quản trị</button>
    </form>{error && <p role="alert">{error}</p>}<a href="#/store">Về cửa hàng</a>
  </section>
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
  return <form className="retail-form" onSubmit={submit}>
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
    <label>URL ảnh<input type="url" name="image_url" defaultValue={item?.image_url ?? ""} /></label>
    <label>URL sản phẩm nguồn<input type="url" name="source_item_url" defaultValue={item?.source_item_url ?? ""} /></label>
    <label>Giá tham chiếu VND<input type="number" min={1} max={9999999999} name="reference_vnd" defaultValue={item?.reference_vnd ?? ""} /></label>
    <label>Ngày quan sát<input type="date" name="price_observed_on" defaultValue={item?.price_observed_on ?? ""} /></label>
    <label>URL quan sát giá<input type="url" name="reference_url" defaultValue={item?.reference_url ?? ""} /></label>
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
      <option value="receipt">Ghi tồn từ chứng từ nhập</option>
      <option value="verify-image" disabled={!item.image_url}>Kiểm tra ảnh nguồn</option>
    </select></label>
    <label>Giá VND hoặc số lượng<input name="amount" type="number" min={1} max={9999999999} /></label>
    <label>Mã chứng từ hoặc ghi chú duyệt<input name="evidence" required maxLength={240} /></label>
    <button className="button secondary">Xác nhận thao tác</button>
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
      {vnd(price.amount_vnd)} · phiên bản {price.version} · {price.approved_at.slice(0, 10)}
    </li>)}</ul> : <p>Chưa có giá bán được duyệt.</p>}</>}</Load>
}

function Taxonomy({ facets, action }: { facets?: Facets; action: Action }) {
  async function submit(event: FormEvent<HTMLFormElement>, type: "categories" | "brands") {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const id = text(data, "id")
    const body = type === "categories" ? { name: text(data, "name"), parent_id: text(data, "parent_id") } : { name: text(data, "name") }
    if (await action(`staff/${type}${id ? `/${id}` : ""}`, json(body, id ? "PUT" : "POST"))) form.reset()
  }
  return <section className="retail-panel"><h2>Danh mục và thương hiệu</h2>
    <form className="retail-form" onSubmit={event => submit(event, "categories")}>
      <label>Danh mục cần sửa<select name="id"><option value="">Tạo mới</option><Terms items={facets?.categories} tree /></select></label>
      <label>Tên danh mục<input name="name" required maxLength={120} /></label>
      <label>Danh mục cha<select name="parent_id"><option value="">Cấp gốc</option><Terms items={facets?.categories} tree /></select></label>
      <button className="button secondary">Lưu danh mục</button>
    </form>
    <form className="retail-form" onSubmit={event => submit(event, "brands")}>
      <label>Thương hiệu cần sửa<select name="id"><option value="">Tạo mới</option><Terms items={facets?.brands} /></select></label>
      <label>Tên thương hiệu<input name="name" required maxLength={120} /></label>
      <button className="button secondary">Lưu thương hiệu</button>
    </form>
  </section>
}

function SourcePanel({ token, revision, action, sources }: { token: string; revision: number; action: Action; sources?: Source[] }) {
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
    <section className="retail-panel"><h2>Chất lượng dữ liệu</h2>
      <Load result={quality}>{data => <p>{data.published}/{data.total} mục đã công bố · {data.names_vi} tên Việt · {data.verified_images}/{data.image_urls} ảnh đã kiểm HTTP · {data.reference_prices} giá tham chiếu · {data.ready_to_sell} SKU đủ điều kiện bán.<br />
        {data.brands} có thương hiệu · {data.categories} có danh mục · {data.packages} có quy cách.</p>}</Load>
    </section>
    <section className="retail-panel"><h2>Nguồn và nhập danh mục</h2>
      <ul className="retail-rows">{sources?.map(source => <li key={source.id}><span>{source.name}</span><span>{source.license}</span></li>)}</ul>
      <form className="retail-form" onSubmit={newSource}>
        <label>Tên nguồn<input name="name" required maxLength={120} /></label>
        <label>URL tham chiếu<input name="url" required type="url" /></label>
        <label>Điều kiện tái sử dụng<input name="license" required maxLength={120} /></label>
        <label>Chứng từ hoặc bằng chứng quyền<input name="evidence" required maxLength={240} /></label>
        <button className="button secondary">Khai báo nguồn</button>
      </form>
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
  </div>
}

function CatalogPanel({ token, revision, action, facets, sources }: { token: string; revision: number; action: Action; facets?: Facets; sources?: Source[] }) {
  const [query, setQuery] = useState({ params: "", offset: 0 })
  const [expanded, setExpanded] = useState("")
  const [selected, select] = useState<Record<string, number>>({})
  const rows = useStore<Result<Product>>(`staff/products?${query.params}&offset=${query.offset}`, token, revision)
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
  return <div className="retail-admin">
    <Taxonomy facets={facets} action={action} />
    <section className="retail-panel"><details><summary>Thêm sản phẩm</summary>
      <ProductForm action={action} facets={facets} sources={sources} /></details></section>
    <section className="retail-panel"><h2>Danh sách sản phẩm</h2>
      <form className="retail-filters" onSubmit={filter}>
        <label>Tìm tên hoặc mã<input name="q" maxLength={120} /></label>
        <label>Danh mục<select name="category"><option value="">Tất cả</option><Terms items={facets?.categories} tree /></select></label>
        <label>Thương hiệu<select name="brand"><option value="">Tất cả</option><Terms items={facets?.brands} /></select></label>
        <label>Trạng thái<select name="state"><option value="">Tất cả</option><option value="draft">Nháp</option>
          <option value="published">Đã công bố</option><option value="retired">Ngừng bán</option></select></label>
        <button className="button primary">Lọc</button>
      </form>
      {Object.keys(selected).length > 0 && <form className="retail-form" onSubmit={release}>
        <label>Bằng chứng duyệt lô<input name="evidence" required maxLength={240} /></label>
        <button className="button primary">Công bố {Object.keys(selected).length} mục đã chọn</button>
      </form>}
      <Load result={rows}>{page => <>
        {!page.items.length && <p>Chưa có sản phẩm phù hợp.</p>}
        <ul className="retail-rows">{page.items.map(item => <li key={item.id}>
          <span><strong>{label(item)}</strong><br />{item.sku} · {item.active ? item.published_version === item.current_version ? "Đã công bố" : "Nháp" : "Ngừng bán"}
            {" · "}{item.sale_vnd === null ? "Chưa có giá bán" : vnd(item.sale_vnd)} · Khả dụng {item.available}</span>
          <div className="retail-controls">
            {item.active && item.current_version !== item.published_version && <button type="button" className="button secondary"
              aria-pressed={selected[item.id] !== undefined} onClick={() => select(current => {
                if (current[item.id] === undefined) return { ...current, [item.id]: item.current_version }
                const rest = { ...current }; delete rest[item.id]; return rest
              })}>{selected[item.id] ? "Bỏ chọn" : "Chọn duyệt"}</button>}
            <button className="button secondary" aria-expanded={expanded === item.id} onClick={() => setExpanded(expanded === item.id ? "" : item.id)}>Chi tiết</button>
          </div>
          {expanded === item.id && <div className="retail-edit">
            <ProductForm item={item} facets={facets} sources={sources} action={action} />
            <ReviewForm item={item} action={action} /><ItemHistory id={item.id} token={token} revision={revision} />
          </div>}
        </li>)}</ul>
        <div className="retail-actions">
          {query.offset > 0 && <button className="button secondary" onClick={() => setQuery({ ...query, offset: query.offset - 20 })}>Trang trước</button>}
          {page.has_more && <button className="button secondary" onClick={() => setQuery({ ...query, offset: query.offset + 20 })}>Trang sau</button>}
        </div>
      </>}</Load>
    </section>
  </div>
}

function Reports({ token, action, revision }: { token: string; action: Action; revision: number }) {
  const summary = useStore<Summary>("staff/summary", token, revision)
  const reports = useStore<Report[]>("staff/reports", token, revision)
  return <section className="retail-panel"><h2>Tổng quan vận hành</h2>
    <Load result={summary}>{data => <p>{data.published} sản phẩm đã công bố · {data.customers} tài khoản · {data.reservations} đơn giữ hàng · {vnd(data.reserved_vnd)} đang giữ.</p>}</Load>
    <p>Doanh thu chưa có dữ liệu bán hàng đã ghi nhận.</p>
    <button className="button secondary" onClick={() => action("staff/report", { method: "POST" })}>Tạo bản nháp vận hành</button>
    <Load result={reports}>{items => items.length ? <ul className="retail-rows">{items.map(report => <li key={report.id}>
      <div><pre>{report.content}</pre><small>{report.state}{report.delivery_mode && ` · ${report.delivery_mode}`}</small></div>
      {report.state === "draft" && <button className="button secondary" onClick={() => action(`staff/reports/${report.id}/approve`, { method: "POST" })}>Duyệt báo cáo</button>}
      {report.state === "approved" && <button className="button secondary" onClick={() => {
        if (window.confirm("Gửi bản báo cáo đã duyệt tới Telegram đang cấu hình?")) void action(`staff/reports/${report.id}/send`, { method: "POST" })
      }}>Gửi Telegram</button>}
    </li>)}</ul> : <p>Chưa có báo cáo vận hành.</p>}</Load>
  </section>
}

export function RetailAdmin() {
  const [token, setToken] = useState("")
  const [revision, setRevision] = useState(0)
  const [tab, setTab] = useState<"catalog" | "source" | "report">("catalog")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const facets = useStore<Facets>(token ? "staff/facets" : "", token, revision)
  const sources = useStore<Source[]>(token ? "staff/sources" : "", token, revision)
  async function action(path: string, init: RequestInit) {
    if (busy) return false
    setBusy(true); setError(""); setMessage("")
    try {
      const response = await store<{ imported?: number; duplicates?: number; published?: number }>(path, init, token)
      setMessage(response.imported !== undefined ? `Đã nhập ${response.imported} mục, bỏ qua ${response.duplicates} mục trùng.` :
        response.published !== undefined ? `Đã công bố ${response.published} mục.` : "Đã cập nhật.")
      setRevision(v => v + 1)
      return true
    } catch (failure) { setError((failure as Error).message); return false }
    finally { setBusy(false) }
  }
  return <div className="retail-shell"><main className="retail-main">
    {!token ? <Login onLogin={setToken} /> : <>
      <h1>Quản lý siêu thị</h1>
      <nav className="retail-actions" aria-label="Quản trị">
        <button className="button secondary" onClick={() => setTab("catalog")} aria-pressed={tab === "catalog"}>Sản phẩm</button>
        <button className="button secondary" onClick={() => setTab("source")} aria-pressed={tab === "source"}>Nguồn dữ liệu</button>
        <button className="button secondary" onClick={() => setTab("report")} aria-pressed={tab === "report"}>Báo cáo vận hành</button>
        <a href="#/store">Cửa hàng</a><button className="button secondary" onClick={() => { setToken(""); setError(""); setMessage("") }}>Đăng xuất</button>
      </nav>
      {error && <p role="alert" className="retail-alert">{error}</p>}{message && <p role="status" className="retail-alert">{message}</p>}
      <fieldset disabled={busy}>
        {tab === "catalog" && <CatalogPanel token={token} revision={revision} action={action} facets={facets.data} sources={sources.data} />}
        {tab === "source" && <SourcePanel token={token} revision={revision} action={action} sources={sources.data} />}
        {tab === "report" && <Reports token={token} revision={revision} action={action} />}
      </fieldset>
    </>}
  </main></div>
}
