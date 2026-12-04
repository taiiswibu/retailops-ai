import { ArrowLeft, ArrowRight, CircleCheck, ClipboardList, Gauge, TriangleAlert } from "lucide-react"
import {
  ensureSnapshot, request, requestReport, type Comparison, type Kpis, type Page, type Quality,
  type Ranked, type Report, type Segments, type Snapshot, type TrendPoint,
} from "./api"
import { TrendChart } from "./charts"
import { Empty, LinkButton, Metric, Metrics, Panel, Remote, ReportMeta } from "./components"
import { count, coverageText, dateText, decimal, money, percent, periodText } from "./format"
import { href, type Route } from "./routing"

function comparisonBody(report: Report<Comparison>) {
  const { data } = report
  if (!data.comparable) return <div className="panel-body">
    <p className="callout"><TriangleAlert size={17} />Chưa đủ dữ liệu ở hai kỳ để kết luận tăng hay giảm.</p>
    <p className="muted">Kỳ đối chiếu {periodText(data.previous_period)}.</p>
  </div>
  return <div className="panel-body">
    <p className="muted">So với {periodText(data.previous_period)}</p>
    <dl className="stat-list">
      <div><dt>Chênh lệch ròng tạm tính</dt><dd>{money(data.net_delta_gbp)}</dd></div>
      <div><dt>Đóng góp của sale gộp</dt><dd>{money(data.gross_delta_gbp)}</dd></div>
      <div><dt>Ảnh hưởng của giá trị hủy</dt><dd>{money(data.cancellation_effect_gbp)}</dd></div>
      <div><dt>Chênh lệch hóa đơn sale</dt><dd>{count(data.invoice_delta)}</dd></div>
      <div><dt>Chênh lệch AOV</dt><dd>{money(data.aov_delta_gbp)}</dd></div>
    </dl>
    <p className="muted">Sales kiểm tra số hóa đơn và AOV trước, sau đó mở danh sách mã có giá trị hủy cao.</p>
  </div>
}

export function SalesPage({ route, overview }: { route: Route; overview: boolean }) {
  const load = async (signal: AbortSignal) => {
    const [kpis, trends, comparison, quality] = await Promise.all([
      requestReport<Kpis>("sales/kpis", signal, route.filters),
      requestReport<TrendPoint[]>("sales/trends", signal, route.filters, { grain: route.grain }),
      requestReport<Comparison>("sales/comparison", signal, route.filters),
      overview ? request<Report<Quality>>("data/quality", signal) : Promise.resolve(null),
    ])
    ensureSnapshot(kpis, trends, comparison, ...(quality ? [quality] : []))
    return { kpis, trends, comparison, quality }
  }
  return <Remote load={load}>{({ kpis, trends, comparison, quality }) => <>
    <ReportMeta report={kpis} />
    {kpis.data.lines === 0 ? <Empty /> : <>
      <Metrics kpis={kpis.data} />
      <div className="split">
        <Panel title="Xu hướng giá trị giao dịch" subtitle="Đơn vị GBP · Theo thời gian hóa đơn"
          action={<nav className="segmented" aria-label="Độ chi tiết xu hướng">
            {([["day", "Ngày"], ["week", "Tuần"], ["month", "Tháng"]] as const).map(([key, label]) =>
              <a key={key} className={route.grain === key ? "selected" : ""}
                aria-current={route.grain === key ? "true" : undefined}
                href={href(route.page, route.filters, { grain: key })}>{label}</a>)}
          </nav>}>
          <TrendChart points={trends.data} period={trends.period} grain={route.grain}
            onPeriod={period => { window.location.hash = href("sales", { ...route.filters, start: period.start, end: period.end }) }} />
          <p className="panel-foot">Chọn điểm để xem kỳ chi tiết. Dấu * chỉ kỳ biên hoặc kỳ bị cắt. Khoảng trống là kỳ không ghi nhận dòng.</p>
        </Panel>
        <Panel title="So với kỳ liền trước" subtitle="Hai khoảng có cùng số ngày">
          {comparisonBody(comparison)}
          <div className="panel-foot"><LinkButton href={href("products", route.filters, { rank: "cancellations" })}>
            Mở danh sách mã hủy</LinkButton></div>
        </Panel>
      </div>
      {!overview && <Panel title="Chi tiết theo kỳ" subtitle="Chọn một dòng để lọc đúng khoảng quan sát">
        <div className="table-scroll"><table><thead><tr>
          <th scope="col">Kỳ</th><th scope="col">Sale gộp</th><th scope="col">Giá trị hủy</th>
          <th scope="col">Hóa đơn</th><th scope="col">AOV</th><th scope="col">Độ phủ</th>
        </tr></thead><tbody>{trends.data.map(point => <tr key={point.bucket}>
          <th scope="row"><a href={href("sales", { ...route.filters, start: point.coverage.start, end: point.coverage.end })}>
            {periodText(point.coverage)}</a></th>
          <td>{money(point.gross_gbp)}</td><td>{money(point.cancellation_gbp)}</td>
          <td>{count(point.sale_invoices)}</td><td>{money(point.aov_gbp)}</td>
          <td>{coverageText[point.coverage.coverage]}</td>
        </tr>)}</tbody></table></div>
      </Panel>}
    </>}
    {quality && <Panel title="Điểm cần lưu ý">
      <div className="attention-grid">
        <div><Gauge size={19} /><div><strong>Độ phủ mã khách hàng</strong>
          <p>{count(quality.data.missing_customer_accepted)} dòng thiếu mã trên {count(quality.data.accepted)} dòng hợp lệ.</p>
          <LinkButton href={href("quality")}>Xem chất lượng dữ liệu</LinkButton></div></div>
        <div><ClipboardList size={19} /><div><strong>Giá trị giao dịch lịch sử</strong>
          <p>Sale gộp có thể gồm phí hoặc vận chuyển. Xem phân loại mã trước khi báo cáo riêng hàng hóa.</p>
          <LinkButton href={href("decisions", route.filters)}>Xem việc cần kiểm tra</LinkButton></div></div>
      </div>
    </Panel>}
  </>}</Remote>
}

const kindLabels = { market: "Thị trường", sku_pattern: "Mẫu SKU", special_code: "Mã đặc biệt", review_code: "Cần xác minh" }

export function RankingPage({ route, markets }: { route: Route; markets: boolean }) {
  const path = markets ? "markets/summary" : route.rank === "cancellations" ? "products/cancellations" : "products/top"
  const pageSize = 12
  const load = (signal: AbortSignal) => requestReport<Page<Ranked>>(path, signal, route.filters, {
    limit: pageSize, offset: route.offset,
  })
  return <Remote load={load}>{report => <>
    <ReportMeta report={report} />
    <Panel title={markets ? "Đóng góp theo thị trường" : "Xếp hạng mã giao dịch"}
      subtitle={markets ? "Chọn thị trường để xem xu hướng. Tỷ trọng tính theo sale gộp trong bộ lọc."
        : "Các mã ngoài mẫu SKU có thể là phí, vận chuyển hoặc điều chỉnh. Cần xác nhận cách phân loại."}
      action={!markets && <nav className="segmented" aria-label="Xếp hạng mã">
        <a className={route.rank === "sales" ? "selected" : ""} href={href("products", route.filters)}>Sale gộp</a>
        <a className={route.rank === "cancellations" ? "selected" : ""}
          href={href("products", route.filters, { rank: "cancellations" })}>Giá trị hủy</a>
      </nav>}>
      {report.data.items.length === 0 ? <Empty /> : <div className="table-scroll">
        <table><thead><tr><th scope="col">{markets ? "Thị trường" : "Mã"}</th>
          {!markets && <th scope="col">Phân loại</th>}
          <th scope="col">Sale gộp</th><th scope="col">Tỷ trọng</th><th scope="col">Hóa đơn</th>
          <th scope="col">AOV</th><th scope="col">Giá trị hủy</th></tr></thead>
          <tbody>{report.data.items.map(item => <tr key={item.key}>
            <th scope="row"><a href={href("sales", { ...route.filters,
              ...(markets ? { country: item.key } : { stock_code: item.key }) })}>{item.key}</a></th>
            {!markets && <td><span className={`tag ${item.kind === "sku_pattern" ? "tag-muted" : "tag-amber"}`}>
              {kindLabels[item.kind]}</span></td>}
            <td>{money(item.gross_gbp)}</td><td>{percent(item.gross_share)}</td>
            <td>{count(item.sale_invoices)}</td><td>{money(item.aov_gbp)}</td><td>{money(item.cancellation_gbp)}</td>
          </tr>)}</tbody></table>
      </div>}
      <div className="panel-foot pager">
        {route.offset > 0 && <a className="button secondary" href={href(route.page, route.filters, {
          offset: Math.max(0, route.offset - pageSize), rank: route.rank,
        })}><ArrowLeft size={15} />Trang trước</a>}
        {report.data.next_offset !== null && <a className="button secondary" href={href(route.page, route.filters, {
          offset: report.data.next_offset, rank: route.rank,
        })}>Trang sau<ArrowRight size={15} /></a>}
      </div>
    </Panel>
    <p className="muted">{markets
      ? "Dùng bảng để chọn thị trường cần xem tiếp. Dữ liệu chưa có chi phí, quy mô thị trường hoặc độ phủ cạnh tranh."
      : "Ưu tiên rà soát các mã có giá trị hủy cao. Workbook thiếu liên kết đáng tin cậy giữa hóa đơn hủy và hóa đơn gốc."}</p>
  </>}</Remote>
}

const segmentLabels: Record<string, string> = {
  active_high_value: "Đang mua, giá trị cao", recent_single: "Mới mua một lần",
  lapsed_priority: "Ưu tiên xem lại", monitor: "Theo dõi",
}

export function CustomersPage({ route }: { route: Route }) {
  const load = async (signal: AbortSignal) => {
    let filters = route.filters
    let snapshot: Snapshot | undefined
    if (!filters.start && !filters.end) {
      snapshot = await request<Snapshot>("data/snapshot", signal)
      if (snapshot.last_seen) {
        const end = `${snapshot.last_seen.slice(0, 7)}-01`
        const start = `${Number(end.slice(0, 4)) - 1}${end.slice(4)}`
        filters = { ...filters, start, end }
      }
    }
    const result = await requestReport<Segments>("customers/segments", signal, filters)
    if (snapshot && snapshot.source_sha256 !== result.snapshot.source_sha256) {
      throw new Error("Snapshot vừa thay đổi. Tải lại để xem cùng một bản dữ liệu.")
    }
    return result
  }
  return <Remote load={load}>{report => {
    const { summary, segments, as_of } = report.data
    return <>
      <ReportMeta report={report} />
      {summary.sale_lines === 0 ? <Empty /> : <>
        <div className="metrics-grid four">
          <Metric label="Khách có mã" value={count(summary.known_customers)} note="Trong kỳ đã chọn" emphasis />
          <Metric label="Khách quay lại" value={percent(summary.repeat_ratio)}
            note={`${count(summary.repeat_customers)} khách có trên một hóa đơn`} />
          <Metric label="Hóa đơn / khách" value={decimal(summary.average_invoices)} note="Bình quân trên nhóm có mã" />
          <Metric label="Giá trị mua có mã" value={money(summary.known_gross_gbp)}
            note={`${percent(summary.coverage_ratio)} dòng sale có mã`} />
        </div>
        <Panel title="Phân khúc RFM" subtitle={`Ngày tham chiếu ${dateText(as_of)} · Chỉ tổng hợp khách đã định danh`}>
          {segments.length === 0 ? <Empty>Không có khách đã định danh để tính RFM trong kỳ này.</Empty> :
            <div className="table-scroll"><table><thead><tr>
              <th scope="col">Nhóm</th><th scope="col">Khách</th><th scope="col">Ngày từ lần mua cuối</th>
              <th scope="col">Hóa đơn / khách</th><th scope="col">Giá trị nhóm</th>
              <th scope="col">R / F / M</th><th scope="col">Hướng xem xét</th></tr></thead>
              <tbody>{segments.map(group => <tr key={group.segment}>
                <th scope="row">{segmentLabels[group.segment]}</th><td>{count(group.customers)}</td>
                <td>{decimal(group.avg_recency_days)}</td><td>{decimal(group.avg_frequency)}</td>
                <td>{money(group.gross_gbp)}</td>
                <td>{[group.avg_r, group.avg_f, group.avg_m].map(decimal).join(" / ")}</td><td>{group.action}</td>
              </tr>)}</tbody></table></div>}
          <p className="panel-foot">Marketing có thể chọn nhóm để thử nghiệm khi có dữ liệu đồng ý liên hệ. Điểm RFM từ 1 đến 3.</p>
        </Panel>
      </>}
    </>
  }}</Remote>
}

const rejectNames: Record<string, string> = {
  excluded_country: "Quốc gia bị loại theo cấu hình", invalid_numeric: "Giá hoặc số lượng không hợp lệ",
  unexpected_cancellation_sign: "Dòng hủy sai dấu", invalid_required: "Thiếu trường bắt buộc",
}

export function QualityPage() {
  const load = (signal: AbortSignal) => request<Report<Quality>>("data/quality", signal)
  return <Remote load={load}>{report => {
    const { data, snapshot } = report
    const rejected = Object.values(data.rejected).reduce((total, value) => total + value, 0)
    const matched = data.reconciliation === "matched"
    return <>
      <ReportMeta report={report} />
      <div className="metrics-grid four">
        <Metric label="Dòng nguồn" value={count(data.raw)} note="Hai sheet workbook" emphasis />
        <Metric label="Dòng hợp lệ" value={count(data.accepted)} note="Giữ dòng lặp có định danh nguồn riêng" />
        <Metric label="Dòng bị loại" value={count(rejected)} note={percent(data.raw ? rejected / data.raw : null)} />
        <Metric label="Dòng thiếu mã khách" value={count(data.missing_customer_accepted)}
          note={percent(data.accepted ? data.missing_customer_accepted / data.accepted : null)} />
      </div>
      <div className="split">
        <Panel title="Đối soát snapshot">
          <div className="panel-body">
            <p className={`callout ${matched ? "positive" : ""}`}>{matched ? <CircleCheck size={19} /> : <TriangleAlert size={19} />}
              {matched ? "Số dòng và giá trị GBP khớp manifest" : data.reconciliation === "mismatch"
                ? "Số liệu lệch manifest. Admin cần kiểm tra trước khi dùng." : "Chưa có manifest cùng checksum để đối soát."}</p>
            <dl className="stat-list">
              <div><dt>Thiếu mô tả</dt><dd>{count(data.missing_description_accepted)}</dd></div>
              {Object.entries(data.rows_by_sheet).map(([sheet, rows]) =>
                <div key={sheet}><dt>{sheet}</dt><dd>{count(rows)}</dd></div>)}
              <div><dt>Ngày xử lý</dt><dd>{dateText(snapshot.processed_at)}</dd></div>
            </dl>
            <p className="checksum"><span>SHA-256 workbook</span><code>{snapshot.source_sha256}</code></p>
          </div>
        </Panel>
        <Panel title="Lý do loại dòng">
          <div className="panel-body">{rejected === 0 ? <Empty>Snapshot không có dòng bị loại.</Empty> :
            <dl className="stat-list">{Object.entries(data.rejected).map(([reason, value]) => <div key={reason}>
              <dt>{rejectNames[reason] ?? reason}</dt><dd>{count(value)}</dd>
            </div>)}</dl>}</div>
        </Panel>
      </div>
      <Panel title="KPI dùng được ở phạm vi lịch sử">
        <div className="panel-body">
          <p>Sale gộp, ròng tạm tính, hóa đơn, AOV và giá trị hủy dùng để chọn kỳ hoặc mã cần kiểm tra.</p>
          <p className="muted">Dữ liệu thiếu tồn kho, lead time, giá vốn và giao dịch hiện tại. RFM chỉ áp dụng cho nhóm có mã.</p>
        </div>
      </Panel>
    </>
  }}</Remote>
}
