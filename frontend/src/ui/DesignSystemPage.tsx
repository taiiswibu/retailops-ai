import { useState } from "react"
import { useStore, type Product, type Result } from "../storeApi"
import { Badge, BusinessId, Button, Card, DetailPanel, Dialog, Drawer, Dropdown, EmptyState, ErrorState,
  FilterBar, Input, KpiCard, LoadingState, Pagination, SearchField, Select, StatusBadge, TableRegion, Tabs } from "."
import { formatDate, formatMoney, formatProductIdentity, formatQuantity } from "./formatters"

// Technical reference built from the shipped components, behind the existing staff login.
// No writes, fabricated products, prices or operational metrics.
export function DesignSystemPage() {
  const [tab, setTab] = useState("controls"), [dialog, setDialog] = useState(false), [drawer, setDrawer] = useState(false)
  const [q, setQ] = useState(""), [offset, setOffset] = useState(0), [state, setState] = useState("all"), [retry, setRetry] = useState(0)
  const result = useStore<Result<Product>>(`products?limit=2&offset=${offset}&q=${encodeURIComponent(q)}`, "", retry)
  return <div className="ds-stack">
    <Card title="Nền tảng giao diện" subtitle="Tham chiếu kỹ thuật cho component đang dùng trong ứng dụng. Các nút kiểm tra chỉ đổi trạng thái giao diện.">
      <div className="ds-swatches" aria-label="Màu semantic">
        <span style={{ background: "var(--ds-primary)" }}>Chính</span><span style={{ background: "var(--ds-info)" }}>Thông tin</span>
        <span style={{ background: "var(--ds-warning)" }}>Cần chú ý</span><span style={{ background: "var(--ds-danger)" }}>Lỗi</span>
      </div>
    </Card>
    <Tabs label="Tham chiếu component" value={tab} onChange={setTab} items={[
      { id: "controls", label: "Điều khiển", content: <Card title="Nhập liệu và hành động">
        <div className="ds-columns"><Input label="Ghi chú kiểm tra" hint="Không lưu vào hệ thống." placeholder="Nhập bằng bàn phím" />
          <Input label="Trạng thái lỗi kiểm tra" error="Nhập thông tin trước khi tiếp tục." defaultValue="" /></div>
        <div className="ds-inline" style={{ marginTop: 16 }}>
          <Button onClick={() => setDialog(true)}>Mở modal kiểm tra</Button><Button variant="secondary" onClick={() => setDrawer(true)}>Mở drawer kiểm tra</Button>
          <Button disabled>Chưa khả dụng</Button><Button pending>Đang xử lý</Button><Button variant="danger" disabled>Thao tác cần xác nhận</Button>
          <Dropdown label="Liên kết kỹ thuật"><a href="#/admin/catalog">Sản phẩm</a><a href="#/admin/system">Giám sát hệ thống</a></Dropdown>
        </div>
      </Card> },
      { id: "data", label: "Dữ liệu và bảng", content: <Card title="Định dạng từ catalog hiện tại" subtitle="Đọc API public. Giá và số lượng mang nhãn môi trường hiện hữu; không phải dữ liệu mới.">
        <FilterBar onSubmit={event => { event.preventDefault(); const data = new FormData(event.currentTarget); setQ(String(data.get("q") || "")); setOffset(0) }}>
          <SearchField name="q" label="Tìm sản phẩm kiểm tra" maxLength={120} /><Button type="submit">Tìm kiếm</Button>
        </FilterBar>
        {result.error ? <ErrorState message={result.error} onRetry={() => setRetry(value => value + 1)} /> : !result.data ? <LoadingState /> : <>
          {!result.data.items.length ? <EmptyState action={<Button variant="secondary" onClick={() => { setQ(""); setOffset(0) }}>Xem tất cả</Button>}>Thử tìm theo tên, SKU hoặc barcode khác.</EmptyState> : <>
            <KpiCard label="Giá bán sản phẩm đầu trang" value={formatMoney(result.data.items[0].sale_vnd)} note="Giá từ API; thiếu giá không phải 0." />
            <TableRegion label="Bảng kiểm tra định dạng"><table><caption>SKU và barcode giữ đầy đủ; bảng cuộn ngang khi cần.</caption>
              <thead><tr><th scope="col">Sản phẩm</th><th scope="col">Định danh</th><th scope="col">Giá VND</th><th scope="col">Khả dụng</th><th scope="col">Ngày thu thập</th></tr></thead>
              <tbody>{result.data.items.map(item => <tr key={item.id}><th scope="row">{item.name_vi || item.name}</th><td>{formatProductIdentity(item)}<br /><BusinessId value={item.id} /></td>
                <td>{formatMoney(item.sale_vnd)}</td><td>{formatQuantity(item.available, item.stock_unit)}</td><td>{formatDate(item.observed_at)}</td></tr>)}</tbody>
            </table></TableRegion>
          </>}
          <Pagination page={offset / 2 + 1} hasNext={result.data.has_more} onPage={page => setOffset((page - 1) * 2)} />
        </>}
      </Card> },
      { id: "states", label: "Trạng thái", content: <Card title="Trạng thái component" subtitle="Tình huống UI kiểm tra, không phải lỗi hay kết quả nghiệp vụ thực.">
        <div className="ds-inline"><StatusBadge domain="order" value="held" /><StatusBadge domain="payment" value="unpaid" />
          <StatusBadge domain="agent" value="succeeded" /><StatusBadge domain="workflow" value="mock_sent" /><Badge>Chưa có dữ liệu</Badge></div>
        <Select label="Tình huống hiển thị" value={state} onChange={event => setState(event.target.value)}>
          <option value="all">Tất cả trạng thái</option><option value="loading">Đang tải</option><option value="empty">Rỗng</option><option value="error">Lỗi</option>
        </Select>
        {(state === "all" || state === "loading") && <LoadingState label="Đang tải · tình huống kiểm tra" />}
        {(state === "all" || state === "empty") && <EmptyState title="Không có kết quả kiểm tra">Đổi bộ lọc hoặc trở về danh sách.</EmptyState>}
        {(state === "all" || state === "error") && <ErrorState message="Tình huống lỗi để kiểm tra giao diện. Bấm thử lại để xem trạng thái tải." onRetry={() => setState("loading")} />}
      </Card> },
    ]} />
    <Dialog open={dialog} title="Modal kiểm tra bàn phím" onClose={() => setDialog(false)}>
      <DetailPanel title="Kiểm tra focus"><p>Tab di chuyển trong hộp thoại; Escape hoặc nút đóng trả focus về nút mở.</p><Input label="Thông tin kiểm tra modal" /></DetailPanel>
    </Dialog>
    <Drawer open={drawer} title="Drawer kiểm tra chi tiết" onClose={() => setDrawer(false)}>
      <DetailPanel title="Thông tin và kỹ thuật"><p>Panel dùng chung cho nội dung dài và màn hình hẹp.</p><Input label="Thông tin kiểm tra drawer" />
        <details><summary>Chi tiết kỹ thuật</summary><p>UUID, raw JSON, tool, provider, model, token và latency vẫn được giữ trong module sở hữu dữ liệu.</p></details>
      </DetailPanel>
    </Drawer>
  </div>
}
