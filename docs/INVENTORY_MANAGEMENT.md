# Quản lý kho và nhà cung cấp

## Decision card và giới hạn dữ liệu

Personas quản lý, nhập hàng, kho và bán hàng là giả thuyết chưa xác nhận khách hàng.
Quản lý quyết định đối tác, duyệt PO, giá và điều chỉnh; kho nhận hàng theo chứng từ khi hàng tới;
bán hàng cần kiểm tồn trước checkout. Thiếu chứng từ nhập thật thì không mở bán.
Nguồn bắt buộc: catalog retail đã xác minh, xác nhận nhà cung cấp–SKU, PO, phiếu nhận, mã lô,
hạn dùng thực khi bắt buộc, giá nhập từ chứng từ. Không lấy UCI hoặc giá tham chiếu làm tồn/giá vốn.

Baseline là form, state machine và SQL trong modular monolith FastAPI/PostgreSQL hiện có.
Không cần ML/LLM để duyệt hoặc tính tồn. Benefit giảm sai sót là giả thuyết, chưa đo ROI.
Owner nghiệm thu là quản lý cửa hàng; owner đối soát là kho. Trong mỗi lần test:
ledger phải khớp lô, nhận retry tăng 0 dòng, không có available âm, request trái quyền bị chặn.
Phép đo kỹ thuật test tách khỏi validation với cửa hàng thật.

## Nhà cung cấp

Sidebar Nhà cung cấp hỗ trợ tạo, sửa có expected_version, tìm mã/tên, lọc trạng thái,
phân trang, ngừng sử dụng và chi tiết. Liên kết SKU chỉ sau khi nhập bằng chứng.
Bearer Admin/Manager theo mô hình quyền hiện tại; service/customer không được ghi.
Chưa có phân quyền riêng cho từng nhân viên kho: các chức danh nghiệp vụ chưa được cấp role mới.
Không seed nhà cung cấp vào database vận hành.
