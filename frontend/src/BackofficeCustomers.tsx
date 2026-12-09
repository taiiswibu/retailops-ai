import { useState } from 'react'
import { Load, orderLabel, type OrderView } from './RetailStore'
import { useStore, vnd, type Result } from './storeApi'
import { Drawer, Pagination, TableRegion, EmptyState, StatusBadge } from './ui'
import { formatDate } from './ui/formatters'
import { RecordDetails } from './BackofficeRecord'

type Customer = { id: string; email: string; created_at: string; orders: number; reserved_vnd: number }
export function BackofficeCustomers({ token, revision }: { token: string; revision: number }) {
  const [q, setQ] = useState(''), [offset, setOffset] = useState(0), [selected, select] = useState<Customer>()
  const [retry, setRetry] = useState(0)
  const customers = useStore<Result<Customer>>(`staff/records/customers?q=${encodeURIComponent(q)}&offset=${offset}`, token, revision + retry)
  const orders = useStore<OrderView[]>(selected ? `staff/order-management?q=${encodeURIComponent(selected.email)}&state=all&offset=0` : '', token, revision + retry)
  return <section className="backoffice-section"><h2>Hồ sơ và đơn hàng</h2>
    <p>Hồ sơ trong môi trường hiện tại. Chỉ hiển thị dữ liệu theo quyền nhân viên; RFM lịch sử nằm trong Báo cáo.</p>
    <label>Tìm email khách hàng<input value={q} maxLength={120} onChange={e => { setQ(e.target.value); setOffset(0) }}/></label>
    <Load result={customers} onRetry={() => setRetry(v => v+1)}>{d => <>
      {!d.items.length ? <EmptyState title="Không có khách phù hợp" action={<button className="button secondary" onClick={() => {setQ('');setOffset(0)}}>Xóa bộ lọc</button>}/> : <TableRegion label="Danh sách khách hàng"><table className="admin-table"><thead><tr><th>Email</th><th>Ngày đăng ký</th><th>Số đơn</th><th>Hồ sơ</th></tr></thead><tbody>
        {d.items.map(c => <tr key={c.id}><td>{c.email}</td><td>{formatDate(c.created_at)}</td><td>{c.orders}</td><td><button className="button secondary" onClick={() => select(c)}>Xem hồ sơ</button></td></tr>)}
      </tbody></table></TableRegion>}
      <Pagination page={offset / 20 + 1} hasNext={d.has_more} onPage={page => setOffset((page-1)*20)}/>
    </>}</Load>
    {selected && <Drawer open title="Hồ sơ khách hàng" onClose={() => select(undefined)}>
      <RecordDetails row={selected} labels={{id:'Mã khách hàng',email:'Email',created_at:'Ngày đăng ký',orders:'Số đơn',reserved_vnd:'Giá trị đơn đang giữ'}}/>
      <h3>Đơn gần nhất</h3><Load result={orders} onRetry={() => setRetry(v => v+1)}>{rows => <>{rows.length ? <ul className="retail-rows">{rows.map(o => <li key={o.id}><span>{formatDate(o.created_at)} · {vnd(o.total_vnd)}<br/><StatusBadge domain="order" value={o.order_state}/> · {orderLabel(o.payment_state)}</span></li>)}</ul> : <p>Chưa có đơn hàng.</p>}
        <a href={`#/admin/orders?q=${encodeURIComponent(selected.email)}`}>Mở hàng đợi đơn của khách</a><p className="admin-meta">Tối đa 30 đơn gần nhất. Mở hàng đợi để lọc và phân trang.</p></>}</Load>
    </Drawer>}
  </section>
}
