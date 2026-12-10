"""Versioned store policy facts; no provider calls."""

POLICIES = {
    'shipping': ('Giao nhận', 'Nhận tại cửa hàng có phí 0 VND. Giao hàng cần nhân viên báo phí và khách chấp nhận trước khi xác nhận. Chưa có cam kết thời gian giao.', 'docs/CHECKOUT.md'),
    'returns': ('Hủy và đổi trả', 'Khách có thể hủy đơn còn giữ hàng. Đơn đã xác nhận xuất kho cần nhân viên hỗ trợ. Chưa có chính sách đổi trả hoặc thời hạn hoàn tiền được cửa hàng xác nhận.', 'docs/CHECKOUT.md'),
    'payments': ('Thanh toán', 'Có phương thức COD; hoàn tất giao hàng không tự xác nhận đã thu tiền. Nhân viên ghi nhận tiền bằng chứng từ. VNPAY chỉ dùng Sandbox khi được cấu hình trên DEMO, không phải thanh toán thật.', 'docs/PAYMENT.md'),
    'privacy': ('Quyền riêng tư', 'Đăng nhập để xem đơn của chính bạn. Trợ lý tra cứu dữ liệu và chỉ hỗ trợ thêm giỏ khi bạn bấm xác nhận; không tự đặt hàng, sửa giá, đổi tồn hoặc gửi thông báo. Nội dung đơn không gửi cho provider LLM.', 'docs/SHOPPING_ASSISTANT.md'),
    'sources': ('Nguồn và giới hạn', 'Giá bán lấy từ bảng giá đã duyệt; tồn khả dụng lấy từ inventory ledger tại thời điểm tra. Giá quan sát không phải giá bán. DEMO dùng giá, tồn và chứng từ mô phỏng; không suy diễn thành phần hoặc công dụng từ tên sản phẩm.', 'docs/DEMO_SOURCES.md'),
}


def policy(topic):
    title, content, source = POLICIES[topic]
    return {'policy': {'id': topic, 'title': title, 'content': content, 'version': 1, 'source': source}}
