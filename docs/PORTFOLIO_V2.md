# Portfolio V2 · bằng chứng và checklist

## Phạm vi đã được cho phép

Tiếp tục từ Storefront Redesign `548d1e5`, không sửa main/release V1. Chủ dự án cho phép tự kiểm, commit/push và chuyển milestone; không merge/deploy, ghi LIVE, bật schedule hoặc gửi Telegram thật. Giao dịch thử chỉ trong TEST. Persona chưa customer validation; số đo kỹ thuật không phải ROI.

| Milestone | Trạng thái | Bằng chứng / phần còn lại |
|---|---|---|
| Catalog publication | BLOCKED | Lô gốc còn draft; bằng chứng Milo không đủ cho tên bột. Không sửa digest hoặc tự mang approval |
| Backoffice | PASS DEMO/TEST | 34 browser checks và formatter6/6; reviewer chấm hai sửa đổi resolved. UCI được nối qua staff GET-only và DB lịch sử read-only, 6/6 browser checks desktop/mobile |
| AI Automation | PASS giao diện/contract TEST | Backend 24 passed; browser DEMO 10/10, TEST 11/11. Reviewer yêu cầu nhãn phạm vi Admin, đã resolved. Native n8n/OpenClaw dành M4 |
| Reliability | PASS có giới hạn provider | [Decision card và bằng chứng](AUTOMATION_RELIABILITY_V2.md): Master thực thi 68/69/70, TEST fault→retest, OpenClaw allowlist; Gemini tool loop chưa hoàn tất, 4 lịch vẫn tắt |
| UAT / Release | PASS local; CI/PR đang chốt | Full backend 122/122, frontend/QA check/build, Storefront26/26 DEMO, Backoffice34/34, Automation10/10 DEMO +11/11 TEST, kho7/7 TEST, QA9/9 TEST. [Audit Release V2](RELEASE_AUDIT_V2.md); catalog publication vẫn BLOCKED |

## Catalog · kiểm lại ngày 09/12/2026

Người dùng là khách nhận diện SKU và quản lý catalog quyết định phát hành; owner là chủ dự án. Baseline kiểm GTIN/SQL/nhãn, không LLM. Guardrail: không suy đoán quy cách/xuất xứ, không thay tiền/stock/đơn, không bỏ approval gate. Metric: số revision và price binding khớp; completeness cùng population 118 SKU, tách 24 mua được.

Local/remote Storefront cùng `548d1e54f09d4f13926b911a65b86c722b82b372`. Nhánh `fix/catalog-publication` tạo từ checkpoint này. `verify_v2.py` local chạy bằng venv: review `31b40ecf-4c54-495a-b1f0-6a0156bb4cc2` còn draft, digest `818e7b414fcce8c3c49bfbd451eb6a78bf2d60a3422000c01dfa0114aa2c5e5c`; 40/40 revision và 23/23 price binding + lịch sử khớp, current/published version khớp manifest. Đây là xác minh chỉ đọc, không phải publication PASS.

Ảnh nhãn Milo `8934804025780`, SHA `9ff28e0dcd00f68bb54f101643c9a1a9ac50ca312aabf876b8fe0b9911b7738c`, cho thấy chai; chưa chứng minh tên đề xuất “Bột thức uống Milo”. Không đổi payload đã được duyệt có điều kiện. Kam Yuen: nhãn có “Mixed Beans & Dried Fruit”, khớp mô tả đậu/trái cây; không suy xuất xứ từ chữ hoặc GTIN. Custas Tiramisu nhãn có 12 packs, chưa đủ căn cứ khối lượng từng gói để bổ sung quy cách. Aquafina/La Vie/Tea+ khác GTIN vẫn là các record riêng; tên giống không chứng minh cùng biến thể, không hợp nhất hay điền quy cách thiếu. Thiếu ảnh/nguồn vẫn để trống.

Public chưa thay đổi: 118 SKU/24 mua được; thiếu tên Việt 19, brand 23, quy cách 66, danh mục 20, ảnh 18. Nhóm mua được thiếu brand 3/quy cách 11. Products 118/revisions 277/prices 24/movements 48/orders 10. Không có số “sau công bố” vì chưa công bố. Evidence local `output/catalog-standardization/v2-verification.json`; các nhãn/raw không đưa vào Git.

Để mở khóa: sửa/tách lô qua cơ chế revision/review hợp lệ, kiểm lại nguồn từng mục nghi vấn rồi xin duyệt payload/digest mới. Không tái sử dụng phê duyệt lô cũ cho payload mới. Catalog không chặn giao diện.
