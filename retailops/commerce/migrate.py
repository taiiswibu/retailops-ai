from pathlib import Path

from retailops.load import connect

CATALOG_SQL = """
INSERT INTO sandbox.products
    (sku, description, price_gbp, source_sha256, source_sheet, source_row, observed_on)
SELECT DISTINCT ON (stock_code) stock_code, btrim(description), round(unit_price, 2),
       source_sha256, source_sheet, source_row, invoice_date::date
FROM historical.active_transaction_lines
WHERE event_kind = 'sale' AND quantity > 0 AND unit_price BETWEEN 0.01 AND 99999999
  AND stock_code ~ '^[0-9]{5}[A-Z]{0,2}$' AND nullif(btrim(description), '') IS NOT NULL
ORDER BY stock_code, invoice_date DESC, source_sheet DESC, source_row DESC
ON CONFLICT (sku) DO NOTHING
"""

DEFAULT_KNOWLEDGE = (
    ("checkout", "Cách đặt hàng demo", "đặt hàng checkout giỏ bước mua",
     "Thêm sản phẩm vào giỏ, đăng nhập rồi xác nhận đặt hàng demo. Bạn có thể xem đơn trong mục Đơn hàng."),
    ("payments", "Thanh toán demo", "thanh toán payment tiền trả phí charge",
     "Cửa hàng demo không thu tiền và không yêu cầu thông tin thẻ. Giá hiển thị bằng GBP theo giao dịch lịch sử UCI."),
    ("shipping", "Giao hàng demo", "vận chuyển giao ship shipping tracking giao hàng địa chỉ",
     "Cửa hàng demo không giao hàng thật, không thu địa chỉ và không có mã vận đơn hay ngày giao dự kiến."),
    ("returns", "Đổi trả demo", "đổi trả hoàn refund return cancellation hủy",
     "Không phát sinh hoàn tiền thật. Bạn có thể gửi yêu cầu hỗ trợ về hủy đơn demo khi đơn còn chờ hoặc đã xác nhận."),
    ("status", "Ý nghĩa trạng thái", "trạng thái status pending confirmed processing completed cancelled",
     "Đơn demo bắt đầu ở Chờ xác nhận, sau đó có thể chuyển qua Đã xác nhận, Đang xử lý và Hoàn thành."),
    ("support", "Liên hệ hỗ trợ", "liên hệ contact hỗ trợ support ticket nhân viên",
     "Đăng nhập và mở Hỗ trợ để gửi yêu cầu tới nhân viên phụ trách. Xem lại yêu cầu ngay trong cùng mục."),
    ("catalog", "Nguồn giá và ảnh", "nguồn giá catalog uci ảnh stock tồn kho availability",
     "Danh mục dùng mô tả UCI và giá từ dòng bán dương gần nhất của từng SKU lúc nhập. Ảnh là minh họa và tồn kho thực chưa xác định."),
)


def migrate(connection):
    folder = Path(__file__).resolve().parents[2] / "sql"
    connection.execute((folder / "005_commerce.sql").read_text(encoding="utf-8"))
    connection.execute((folder / '006_open_catalog.sql').read_text(encoding='utf-8'))
    if not connection.execute("SELECT 1 FROM sandbox.products LIMIT 1").fetchone():
        connection.execute(CATALOG_SQL)
    for key, title, keywords, content in DEFAULT_KNOWLEDGE:
        connection.execute("""
            INSERT INTO sandbox.knowledge_documents(id, version, title, source)
            VALUES (%s, 1, %s, 'Chính sách Sandbox RetailOps') ON CONFLICT DO NOTHING
        """, (key, title))
        connection.execute("""
            INSERT INTO sandbox.knowledge_chunks(document_id, version, section, content, keywords)
            VALUES (%s, 1, 1, %s, %s) ON CONFLICT DO NOTHING
        """, (key, content, keywords))

    revised = {
        "checkout": ("Thêm sản phẩm vào giỏ khi có giá đủ điều kiện, đăng nhập rồi xác nhận đặt demo. "
                     "Xem lại đơn trong mục Đơn hàng."),
        "payments": ("Cửa hàng demo không thu tiền và không yêu cầu thông tin thẻ. "
                     "Giá tham chiếu giữ nguyên tiền tệ từ nguồn đang hiển thị."),
        "catalog": ("Chi tiết sản phẩm ghi nguồn, quy cách và ảnh nếu có. Giá VND quan sát có ngày và "
                    "nguồn riêng. Với UCI, dùng giá dòng bán dương gần nhất. Thông tin tồn kho thực chưa xác định."),
    }
    for key, content in revised.items():
        original = next(item[3] for item in DEFAULT_KNOWLEDGE if item[0] == key)
        connection.execute("""
            INSERT INTO sandbox.knowledge_documents(id, version, title, source)
            SELECT d.id, 2, d.title, d.source FROM sandbox.knowledge_documents d
            JOIN sandbox.knowledge_chunks c ON (c.document_id, c.version) = (d.id, d.version)
            WHERE d.id=%s AND d.version=1 AND c.content=%s
              AND NOT EXISTS (SELECT 1 FROM sandbox.knowledge_documents WHERE id=d.id AND version>1)
        """, (key, original))
        connection.execute("""
            INSERT INTO sandbox.knowledge_chunks(document_id, version, section, content, keywords)
            SELECT c.document_id, 2, 1, %s, c.keywords FROM sandbox.knowledge_chunks c
            JOIN sandbox.knowledge_documents d ON d.id=c.document_id AND d.version=2
            WHERE c.document_id=%s AND c.version=1 AND c.content=%s ON CONFLICT DO NOTHING
        """, (content, key, original))


def main():
    with connect() as connection:
        migrate(connection)
        print("Sandbox schema and catalog ready.")


if __name__ == "__main__":
    main()
