import { useEffect, useState } from "react"
import { Result, useCommerce } from "./CommerceCommon"
import { commerce, dateTime, json, productAmount, type Product } from "./commerceApi"

type CrawlRun = {
  id: string; state: "queued" | "running" | "failed" | "ready" | "published"; error: string | null
  created_at: string; finished_at: string | null; requests: number; next_page: number; products: number
  received: number; rejected: number; duplicates: number; new_products: number; changed_products: number
  captured_prices: number; unmatched_prices: number; unqualified_prices: number
  images: number; names_vi: number; brands: number; categories: number; packages: number
}
type Monitoring = { active: string | null; jobs: CrawlRun[]
  sources: { id: string; name: string; url: string; license: string; fetched_at: string | null }[] }

function coverage(present: number, total: number) {
  return total ? `${present}/${total} (${Math.round(100 * present / total)}%)` : "—"
}

function Review({ run, token }: { run: string; token: string }) {
  const [offset, setOffset] = useState(0)
  const list = useCommerce<Product[]>(`staff/catalog/runs/${run}/preview?offset=${offset}`, token)
  return <div className="market-review"><h3>Mẫu đối chiếu</h3>
    <Result state={list}>{items => <>
      <ul className="shop-rows">{items.slice(0, 30).map(item => <li key={item.sku}>
        <span><a href={item.source_url} target="_blank" rel="noreferrer">{item.description}</a>
          <small>{item.barcode} · {item.brand || "Thiếu thương hiệu"} · {item.package || "Thiếu quy cách"}</small></span>
        <span>{item.image_url && <a href={item.image_url} target="_blank" rel="noreferrer">Ảnh nguồn</a>}
          <small>{item.price_source_url ? <a href={item.price_source_url} target="_blank" rel="noreferrer">
            {productAmount(item)} · {item.price_observed_on}</a> : "Chưa khớp giá"}</small></span>
      </li>)}</ul>
      <div className="shop-actions">
        <button className="button secondary" disabled={!offset} onClick={() => setOffset(offset - 30)}>Mẫu trước</button>
        <button className="button secondary" disabled={items.length <= 30} onClick={() => setOffset(offset + 30)}>Mẫu sau</button>
      </div>
    </>}</Result>
  </div>
}

export function CatalogAdmin({ token, admin }: { token: string; admin: boolean }) {
  const [revision, setRevision] = useState(0)
  const [review, setReview] = useState("")
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const state = useCommerce<Monitoring>("staff/catalog", token, revision)
  const pending = state.data?.jobs.some(job => job.state === "queued" || job.state === "running") ?? false
  useEffect(() => {
    if (!pending) return
    const timer = window.setTimeout(() => setRevision(value => value + 1), 5000)
    return () => window.clearTimeout(timer)
  }, [pending, revision])
  async function submit(path: string, reviewedCount?: number) {
    setBusy(true); setError("")
    try {
      await commerce(path, reviewedCount ? json("POST", {
        reviewed_count: reviewedCount, note: "Đã đối chiếu mẫu với nguồn và đồng ý phát hành",
      }) : { method: "POST" }, token)
      setChecked(false); setRevision(value => value + 1)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="shop-panel"><h2>Quản lý dữ liệu sản phẩm</h2>
    {error && <p role="alert">{error}</p>}
    <Result state={state}>{data => <>
      <p>Catalog đang mở: {data.active ? "Open Food Facts và Open Prices" : "UCI · lịch sử"}</p>
      {admin && <div className="shop-actions">
        <button className="button primary" disabled={pending || busy} onClick={() => submit("staff/catalog/runs")}>Chạy thu thập</button>
        {data.active && <button className="button secondary" disabled={busy}
          onClick={() => { if (window.confirm("Chuyển catalog mặc định về UCI?")) void submit("staff/catalog/rollback") }}>Quay về UCI</button>}
      </div>}
      <h3>Nguồn dữ liệu</h3>
      <ul className="shop-rows">{data.sources.map(source => <li key={source.id}>
        <span><a href={source.url}>{source.name}</a><small>{source.license}</small></span>
        <span>{source.fetched_at ? dateTime(source.fetched_at) : "Chưa thu thập"}</span>
      </li>)}</ul>
      <h3>Lịch sử thu thập</h3>
      {!data.jobs.length && <p>Chưa có lượt thu thập.</p>}
      {data.jobs.map(job => <article className="market-run" key={job.id}>
        <h3>{dateTime(job.created_at)} · {job.state}</h3>
        <p>{job.requests} request · trang kế tiếp {job.next_page} {job.error && `· ${job.error}`}</p>
        <p>{job.products} sản phẩm hợp lệ / {job.received ?? 0} mục · {job.new_products ?? 0} mới · {job.changed_products ?? 0} đổi
          · {job.rejected ?? 0} bị loại · {job.duplicates ?? 0} trùng</p>
        <p>Ảnh đúng cấu trúc nguồn {coverage(job.images, job.products)} · Tên Việt {coverage(job.names_vi, job.products)}
          · Thương hiệu {coverage(job.brands, job.products)} · Danh mục {coverage(job.categories, job.products)}
          · Quy cách {coverage(job.packages, job.products)}</p>
        <p>{job.captured_prices ?? 0} quan sát giá đã ghép · {job.unmatched_prices ?? 0} thiếu sản phẩm cùng barcode
          · {job.unqualified_prices ?? 0} giá bị loại</p>
        <div className="shop-actions">
          <button className="button secondary" onClick={() => { setReview(review === job.id ? "" : job.id); setChecked(false) }}>Xem dữ liệu</button>
          {admin && job.state === "failed" && <button className="button secondary" disabled={busy || pending}
            onClick={() => submit(`staff/catalog/runs/${job.id}/resume`)}>Tiếp tục từ checkpoint</button>}
        </div>
        {review === job.id && <>
          <Review key={job.id} run={job.id} token={token} />
          {admin && (job.state === "ready" || job.state === "published") && data.active !== job.id && <>
            <label className="market-confirm"><input type="checkbox" checked={checked} onChange={event => setChecked(event.target.checked)} />
              Đã đối chiếu {Math.min(30, job.products)} sản phẩm với nguồn và đồng ý phát hành</label>
            <button className="button primary" disabled={busy || !checked} onClick={() => submit(`staff/catalog/runs/${job.id}/publish`, Math.min(30, job.products))}>
              Phát hành catalog
            </button>
          </>}
        </>}
      </article>)}
      <h3>Theo dõi thị trường</h3>
      <p>Giá quan sát có nguồn và ngày trong chi tiết sản phẩm. Chưa đủ chuỗi quan sát để công bố xu hướng thị trường.</p>
    </>}</Result>
  </section>
}
