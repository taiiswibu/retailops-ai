import { LayoutGrid, ShoppingBag, Boxes, Warehouse, UsersRound, BarChart3, Bot, Settings } from 'lucide-react'

export const backofficeGroups = [
  { label: 'Tổng quan', icon: LayoutGrid, items: [['dashboard', 'Tổng quan']] },
  { label: 'Đơn hàng', icon: ShoppingBag, items: [['orders', 'Đơn hàng']] },
  { label: 'Sản phẩm', icon: Boxes, items: [['catalog', 'Catalog'], ['categories', 'Danh mục'], ['brands', 'Thương hiệu'], ['prices', 'Giá bán'], ['quality', 'Chất lượng dữ liệu'], ['sources', 'Nguồn dữ liệu'], ['reference-prices', 'Giá tham chiếu']] },
  { label: 'Kho hàng', icon: Warehouse, items: [['inventory', 'Tồn kho'], ['purchases', 'Nhập hàng'], ['suppliers', 'Nhà cung cấp'], ['receipts', 'Phiếu nhập'], ['batches', 'Lô hàng'], ['expiry', 'Hạn sử dụng'], ['stocktakes', 'Kiểm kê'], ['movements', 'Lịch sử nhập xuất'], ['cost-history', 'Giá vốn'], ['inventory-bi', 'Phân tích kho']] },
  { label: 'Khách hàng', icon: UsersRound, items: [['customers', 'Hồ sơ khách'], ['support', 'Yêu cầu hỗ trợ']] },
  { label: 'Báo cáo', icon: BarChart3, items: [['sales', 'Đơn và giá trị'], ['products-bi', 'Phân tích sản phẩm'], ['customers-bi', 'Phân tích khách'], ['decisions', 'Việc cần quyết định'], ['history', 'UCI lịch sử · GBP']] },
  { label: 'AI Automation', icon: Bot, items: [['copilot', 'Admin Copilot'], ['agents', 'Agent Center'], ['approvals', 'Approval Center'], ['workflows', 'Workflow Center'], ['qa', 'Browser QA & Incident'], ['runs', 'Lịch sử thực thi'], ['system', 'Giám sát hệ thống']] },
  { label: 'Cài đặt', icon: Settings, items: [['settings', 'Chính sách kho'], ['staff-users', 'Nhân viên'], ['audit', 'Lịch sử kiểm toán'], ['design-system', 'Design System']] },
]
