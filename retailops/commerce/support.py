"""Support Agent uses explicit read tools and renders only grounded local evidence."""
import re
import unicodedata
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field

from retailops.catalog import read
from retailops.commerce.auth import Input
from retailops.commerce.orders import Money, catalog, order_detail

STATUS_LABELS = {
    "pending": "Chờ xác nhận", "confirmed": "Đã xác nhận", "processing": "Đang xử lý",
    "completed": "Hoàn thành", "cancelled": "Đã hủy",
}
UUID_PATTERN = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
BUDGET = re.compile(r"(?:dưới|tối đa|under|up to|<=|£)\s*£?\s*(\d{1,7}(?:[.,]\d{1,2})?)", re.I)
FAQ_TOPIC = {
    "payments": {"thanh toán", "payment", "thẻ", "thu tiền", "trả tiền"},
    "shipping": {"giao hàng", "vận chuyển", "shipping", "vận đơn"},
    "returns": {"đổi trả", "hoàn tiền", "refund", "return", "hủy đơn"},
    "checkout": {"đặt hàng", "checkout", "đặt đơn", "đặt mua"},
    "status": {"trạng thái", "pending", "confirmed", "processing", "completed", "cancelled"},
    "support": {"liên hệ", "ticket", "gửi hỗ trợ", "contact", "hỗ trợ khách hàng"},
    "catalog": {"nguồn giá", "lịch sử", "tồn kho", "ảnh sản phẩm", "nguồn sản phẩm"},
}


class Question(Input):
    message: str = Field(min_length=1, max_length=400)
    mode: Literal["auto", "catalog", "faq", "order"] = "auto"
    order_id: UUID | None = None
    budget_gbp: Money | None = None


class Citation(BaseModel):
    id: str
    title: str
    source: str
    chunk_id: UUID | None = None
    version: int | None = None
    href: str | None = None


class Answer(BaseModel):
    status: Literal["answered", "needs_support", "sign_in"]
    text: str
    citations: list[Citation] = Field(default_factory=list)
    mode: Literal["local"] = "local"


def retrieve(db, query, limit=3):
    return db.execute("""
        WITH terms AS (
            SELECT to_tsquery('simple', string_agg(quote_literal(term), ' | ')) AS query
            FROM unnest(%s::text[]) AS term
        ), latest AS (
            SELECT DISTINCT ON (id) id, version, title, source
            FROM sandbox.knowledge_documents ORDER BY id, version DESC
        )
        SELECT d.id, d.version, d.title, d.source, c.id AS chunk_id, c.content
        FROM latest d JOIN sandbox.knowledge_chunks c ON (c.document_id, c.version) = (d.id, d.version)
        CROSS JOIN terms WHERE c.search @@ terms.query
        ORDER BY ts_rank(c.search, terms.query) DESC, d.id, c.section LIMIT %s
    """, (list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold())[:30])), limit)).fetchall()


def unknown():
    return Answer(status="needs_support",
                  text="Chưa có đủ thông tin để trả lời. Bạn có thể gửi yêu cầu cho nhân viên hỗ trợ.")


def answer(db, payload, account):
    query = unicodedata.normalize("NFC", payload.message.strip()).casefold()
    order_match = UUID_PATTERN.search(query)
    if payload.order_id or order_match or payload.mode == "order":
        if not account:
            return Answer(status="sign_in", text="Đăng nhập để xem đơn hàng của bạn.")
        if not (payload.order_id or order_match):
            return Answer(status="needs_support", text="Chọn đơn hàng của bạn hoặc nhập mã đơn đầy đủ.")
        order_id = payload.order_id or UUID(order_match[0])
        try:
            order = order_detail(db, order_id, account["id"])
        except HTTPException as error:
            if error.status_code != 404:
                raise
            return unknown()
        return Answer(status="answered", text=f"Đơn demo đang ở trạng thái {STATUS_LABELS[order['status']]}.",
                      citations=[Citation(id=str(order_id), title="Chi tiết đơn hàng của bạn",
                                          source="Sandbox PostgreSQL", href=f"#/store/orders/{order_id}")])

    if payload.mode in ("auto", "faq"):
        topics = {key for key, phrases in FAQ_TOPIC.items() if any(phrase in query for phrase in phrases)}
        matches = retrieve(db, query, limit=7)
        match = next((row for row in matches if row["id"] in topics), None)
        if match is None and payload.mode == "faq":
            match = next((row for row in matches if row["id"] not in FAQ_TOPIC), None)
        if match:
            return Answer(status="answered", text=match["content"], citations=[Citation(
                id=match["id"], title=match["title"], source=match["source"],
                chunk_id=match["chunk_id"], version=match["version"], href=f"#/store/help/{match['id']}"
            )])
        if payload.mode == "faq":
            return unknown()

    if read.active_run(db):
        return answer_open_catalog(db, query, payload)
    budget_match = BUDGET.search(query)
    budget = payload.budget_gbp
    if budget is None and budget_match:
        from decimal import Decimal
        budget = Decimal(budget_match[1].replace(",", "."))
    candidate = BUDGET.sub("", query)
    candidate = re.sub(r"\b(?:tìm|gợi ý|sản phẩm|giá|cho tôi|cho tui|mã|bao nhiêu|gbp|price|find|suggest|product)\b",
                       "", candidate).strip(" ?.!")
    if not candidate and budget is None:
        return unknown()
    items = catalog(db, candidate, budget, limit=3)
    if not items:
        return unknown()
    displayed = "; ".join(f"{item['description']} ({item['price_gbp']} GBP)" for item in items)
    return Answer(status="answered", text=f"Danh mục demo có {displayed}.",
                  citations=[Citation(id=item["sku"], title=item["description"],
                                      source=f"UCI Online Retail II · {item['source_sheet']} · dòng {item['source_row']}",
                                      href=f"#/store/products/{item['sku']}") for item in items])


VND_BUDGET = re.compile(r"(?:dưới|tối đa|under|up to)\s*([0-9][0-9.,]{0,12})\s*(?:vnd|đ|₫)?\b", re.I)


def answer_open_catalog(db, query, payload):
    if payload.budget_gbp is not None or re.search(r"£|\bgbp\b", query):
        return Answer(status="needs_support", text="Danh mục mở dùng giá quan sát VND. Không có tỷ giá quy đổi.")
    budget = VND_BUDGET.search(query)
    candidate = VND_BUDGET.sub("", query)
    candidate = re.sub(
        r"\b(?:tìm|gợi ý|sản phẩm|giá|cho tôi|cho tui|mã|bao nhiêu|thương hiệu|quy cách|đóng gói|product)\b",
        "", candidate
    ).strip(" ?.!₫")
    candidate = re.sub(r"\s+", " ", candidate)
    if len(candidate) > 100 or (not candidate and not budget):
        return unknown()
    maximum = int(re.sub(r"[.,]", "", budget[1])) if budget else None
    items = catalog(db, candidate, limit=3, max_vnd=maximum)
    if not items:
        return unknown()
    descriptions, citations = [], []
    for item in items:
        parts = [item["description"]]
        if item["brand"]:
            parts.append(f"thương hiệu {item['brand']}")
        if item["package"]:
            parts.append(f"quy cách {item['package']}")
        if item["price_amount"]:
            parts.append(f"{int(item['price_amount']):,} VND, quan sát ngày {item['price_observed_on']}".replace(",", "."))
            citations.append(Citation(id=f"{item['sku']}-price", title="Quan sát giá Open Prices",
                                      source=item["price_source_url"], href=item["price_source_url"]))
        else:
            parts.append("chưa có giá VND đã đối chiếu")
        descriptions.append(" · ".join(parts))
        citations.append(Citation(id=item["sku"], title=item["description"], source="Open Food Facts · ODbL-1.0",
                                  href=f"#/store/products/{item['sku']}"))
    return Answer(status="answered", text="; ".join(descriptions) + ".", citations=citations)
