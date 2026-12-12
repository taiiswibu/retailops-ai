# Ảnh nghiệm thu DEMO · 12/12/2026

Ảnh chụp trực tiếp bằng Playwright/Edge ở viewport390×844, cùng SKU được tạo trong kịch bản supplier→PO→receipt→COD. Không dựng ảnh giao diện. SKU, giá12.000VND và tồn2đơn vị còn lại đều là **dữ liệu DEMO mô phỏng**, không phải hàng hóa, chứng từ hoặc kết quả kinh doanh cửa hàng thật. Sản phẩm dùng placeholder ảnh, không sao chép ảnh nhà bán lẻ.

| Shopping Assistant | Giỏ hàng |
|---|---|
| ![Shopping đọc đúng giá và tồn DEMO của cùng SKU](shopping-demo.png) | ![Cùng SKU DEMO trong giỏ, đã kiểm lại tiền hàng](cart-demo.png) |

Shopping trả đúng giá/tồn từ backend, không gọi provider cho câu hỏi exact SKU; giỏ kiểm lại sản phẩm và tiền hàng. Luồng COD tiếp theo có API, ledger, replay và kiểm browser riêng trong [bảng nghiệm thu](../SYSTEM_ACCEPTANCE_2026-12-12.md). Ảnh đã kiểm trực quan; không có customer export, credential, session hoặc dữ liệu tài khoản. Source code giao diện thuộc repository; ảnh minh họa không chứng minh production-ready.
