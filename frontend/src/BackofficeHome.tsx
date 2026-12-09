import { Load } from './RetailStore'
import { useStore, vnd } from './storeApi'
import { formatDate } from './ui/formatters'
import { TableRegion } from './ui'

type Overview = { catalog: Record<string, number>; business: Record<string, number>; as_of: string }
type Payments = { collected_vnd: number; outstanding_vnd: number; awaiting_fee_orders: number; review_required: number; as_of: string; scope: string }
type Stock = { stocked_skus: number; low_skus: number; near_batches: number; expired_batches: number; pending_purchases: number; expiry_days: number; as_of: string; limitations: string }

export function BackofficeHome({ token, revision, retry }: { token: string; revision: number; retry: () => void }) {
  const overview = useStore<Overview>('staff/bi', token, revision)
  const payments = useStore<Payments>('staff/payments/summary', token, revision)
  const stock = useStore<Stock>('staff/inventory/analytics', token, revision)
  return <>
    <p className="admin-intro">Ưu tiên đơn cần xử lý, tiền chưa thu và ngoại lệ kho. Mỗi việc dẫn tới chứng từ để kiểm tra.</p>
    <Load result={overview} onRetry={retry}>{d => <section className="backoffice-summary" aria-label="Tình hình cửa hàng">
      <a href="#/admin/orders"><span>Giá trị tiền hàng đã đặt</span><strong>{vnd(d.business.ordered_vnd)}</strong><small>Toàn bộ đơn, gồm đơn đã hủy; chưa gồm phí giao</small></a>
      <a href="#/admin/orders"><span>Đơn đang giữ hàng</span><strong>{d.business.reserved}</strong><small>Nhân viên bán hàng · mở hàng đợi</small></a>
      <a href="#/admin/catalog"><span>Sản phẩm đủ điều kiện bán</span><strong>{d.catalog.ready} / {d.catalog.total}</strong><small>Catalog hiện hành · giá duyệt và tồn khả dụng</small></a>
    </section>}</Load>
    <section className="backoffice-section"><div className="backoffice-section-heading"><h2>Việc cần xử lý</h2><a href="#/admin/orders">Mở đơn hàng</a></div>
      <Load result={stock} onRetry={retry}>{s => <>
        <TableRegion label="Cảnh báo kho và người phụ trách"><table className="admin-table"><thead><tr><th>Vấn đề</th><th>Bằng chứng</th><th>Phụ trách</th><th>Bước tiếp theo</th></tr></thead><tbody>
          {[
            ['Hàng dưới ngưỡng', `${s.low_skus} SKU`, 'Nhân viên kho', 'Đối chiếu tồn và kế hoạch nhập', 'inventory?issue=low'],
            [`Cận hạn trong ${s.expiry_days} ngày`, `${s.near_batches} lô`, 'Quản lý kho', 'Kiểm tra lô và ưu tiên FEFO', 'expiry?state=near'],
            ['Lô đã hết hạn', `${s.expired_batches} lô`, 'Quản lý kho', 'Kiểm tra cách ly và chứng từ', 'expiry?state=expired'],
            ['Đơn nhập đang chờ', `${s.pending_purchases} phiếu`, 'Nhân viên nhận hàng', 'Đối chiếu nhà cung cấp và lịch nhận', 'purchases'],
          ].map(([title, evidence, owner, next, href]) => <tr key={title}><th scope="row">{title}</th><td>{evidence}</td><td>{owner}</td><td><a href={`#/admin/${href}`}>{next}</a></td></tr>)}
        </tbody></table></TableRegion>
        <p className="admin-meta">Kho hiện tại · {formatDate(s.as_of)} · {s.limitations}</p>
      </>}</Load>
    </section>
    <div className="backoffice-columns"><section className="backoffice-section"><h2>Tiền thu và đối soát</h2>
      <Load result={payments} onRetry={retry}>{p => <><dl className="backoffice-facts">
        <div><dt>Tiền đã thu theo chứng từ</dt><dd>{vnd(p.collected_vnd)}</dd></div>
        <div><dt>Tiền chưa thu</dt><dd>{vnd(p.outstanding_vnd)}</dd></div>
        <div><dt>Đơn chờ xác nhận phí giao</dt><dd>{p.awaiting_fee_orders}</dd></div>
        <div><dt>Thanh toán cần kiểm tra</dt><dd>{p.review_required}</dd></div>
      </dl><p className="admin-meta">{p.scope} · {formatDate(p.as_of)}</p><a href="#/admin/orders">Đối chiếu đơn và thanh toán</a></>}</Load>
    </section><section className="backoffice-section"><h2>Chất lượng catalog</h2>
      <Load result={overview} onRetry={retry}>{d => <><dl className="backoffice-facts">
        <div><dt>Thiếu giá bán duyệt</dt><dd>{d.catalog.missing_price}</dd></div>
        <div><dt>Thiếu ảnh</dt><dd>{d.catalog.missing_image}</dd></div>
        <div><dt>Chưa có tồn khả dụng</dt><dd>{d.catalog.missing_stock}</dd></div>
      </dl><p>Quản lý catalog kiểm nguồn và revision; quản lý kho đối chiếu chứng từ. Không tự bổ sung giá hoặc tồn.</p><a href="#/admin/quality">Xem chất lượng và phạm vi dữ liệu</a></>}</Load>
    </section></div>
    <p className="admin-meta">Vận hành VND theo dữ liệu hiện có. Tiền thu và giá trị đơn là hai phạm vi khác nhau, không phải doanh thu kế toán. <a href="#/admin/sales">Mở báo cáo và dữ liệu lịch sử</a></p>
  </>
}
