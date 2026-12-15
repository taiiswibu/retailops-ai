"""Explicit shopping preferences resolved to public catalog identities."""
import logging
import re
from time import monotonic, perf_counter
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from psycopg import Error

from retailops.store import shopping, shopping_scope
from retailops.store.catalog import search
from retailops.store.shopping_skills.conversation.tools import private_question

LIMIT = 20
RELEVANT = 3
TOPICS = {"oolong": "Trà ô long"}
TOPIC_KEYS = {"trà ô long": "oolong", "ô long": "oolong", "oolong": "oolong"}
TABLE = "retail.shopping_conversation_preferences"
PREFIX = re.compile(r"^(?:tôi|mình|tui|em) (?:thường mua|hay mua|thích mua|thích dùng|ưa dùng) (.+)$")
USUAL = re.compile(r"^(?:tôi|mình|tui|em) (?:thường mua|hay mua) ")
REMEMBER = re.compile(r"(?:\s*[,;]\s*|\s+)(?:hãy nhớ|nhớ giúp tôi|nhớ nhé|lưu giúp tôi)$")
AMOUNT = r"[0-9]{1,10}(?:[.,][0-9]{1,3}){0,3}\s*(?:k|nghìn|ngàn|vnd|đồng|đ|₫)?"
CAP = re.compile(rf"(?:^|\s)(?:(?:dưới|tối đa|không quá|ngân sách)\s+)({AMOUNT})$")
USUAL_BUDGET = re.compile(rf"^ngân sách (?:tôi|mình|tui|em) thường dùng (?:là )?({AMOUNT})$")
RECALL = {
    "gợi ý theo sở thích đã lưu": None, "gợi ý món tôi hay mua": None,
    "gợi ý theo khẩu vị của tôi": None,
    "gợi ý đồ uống": "drink", "gợi ý nước uống": "drink", "nên uống gì": "drink",
    "gợi ý đồ ăn": "food", "gợi ý món ăn": "food",
}


def describe(row):
    label = TOPICS.get(row["subject"]) if row["kind"] == "topic" else row.get("label")
    return {"id": row["id"], "kind": row["kind"], "label": label or (
        "Ngân sách thường dùng" if row["kind"] == "budget" else "Mục catalog không còn công bố"),
        "max_vnd": row["max_vnd"]}


def saved(db, uid, *, for_chat=False, scope=None):
    return db.execute(f"""
        SELECT m.id,m.kind,m.subject,m.max_vnd,
               coalesce(r.name_vi,r.name,b.name,c.name) AS label
        FROM {TABLE} m
        LEFT JOIN retail.products p ON m.kind='product' AND p.id::text=m.subject AND p.active
        LEFT JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
        LEFT JOIN retail.brands b ON m.kind='brand' AND b.id::text=m.subject
        LEFT JOIN retail.categories c ON m.kind='category' AND c.id::text=m.subject
        WHERE m.customer_id=%s
            AND (NOT %s OR %s::text IS DISTINCT FROM 'food' OR m.kind<>'topic')
        ORDER BY (%s AND m.kind='budget') DESC,m.updated_at DESC,m.id LIMIT %s
    """, (uid, for_chat, scope, for_chat, RELEVANT + 1 if for_chat else LIMIT)).fetchall()


def preference(db, term, maximum):
    if not term:
        return ("budget", "", None) if maximum is not None else None
    if term in TOPIC_KEYS:
        key = TOPIC_KEYS[term]
        return "topic", key, TOPICS[key]
    match = re.fullmatch(r"(?:(danh mục|thương hiệu|sản phẩm) )?([\w +.\-]{2,100})", term)
    if not match or private_question(term) or shopping_scope.has(shopping_scope.fold(term), (
        "dia chi", "thanh toan", "tai khoan", "suc khoe", "di ung", "benh", "nguoi khac", "mat khau"
    )):
        return None
    requested = {"danh mục": "category", "thương hiệu": "brand", "sản phẩm": "product"}.get(match[1])
    value = match[2]
    matches = {}
    for row in search(db, q=value, limit=100):
        identities = {"product": (row["id"], row["sku"], row["name_vi"], row["name"]),
                      "brand": (row["brand_id"], row["brand"]),
                      "category": (row["category_id"], row["category"])}
        for kind, (identity, *names) in identities.items():
            if identity and (requested is None or kind == requested) and any(
                name and shopping.normalize(name) == value for name in names
            ):
                matches[(kind, str(identity))] = (names[1] or names[-1]) if kind == "product" else names[0]
    if len(matches) == 1:
        (kind, subject), label = matches.popitem()
        return kind, subject, label
    return None


def setting(db, uid):
    return db.execute("SELECT enabled_at FROM retail.shopping_memory_settings WHERE customer_id=%s",
                      (uid,)).fetchone()


def existing(db, uid, kind, subject):
    return db.execute(f"SELECT max_vnd,updated_at FROM {TABLE} WHERE customer_id=%s AND kind=%s AND subject=%s",
                      (uid, kind, subject)).fetchone()


def propose(db, uid, key, statement):
    shopping.set_proposal(key, None)
    matched = PREFIX.fullmatch(statement)
    budget_match = USUAL_BUDGET.fullmatch(statement)
    if not matched and not budget_match:
        return local("Hãy nêu một sở thích mua sắm lâu dài, ví dụ “Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ”.")
    state = setting(db, uid)
    if state is None:
        return local("Bật bộ nhớ cá nhân để nhận đề xuất lưu sở thích.")
    term = matched[1] if matched else ""
    cap = CAP.search(term)
    maximum = shopping.budget_and_query("ngân sách " + budget_match[1])[1] if budget_match else None
    if cap:
        maximum = shopping.budget_and_query(cap[0].strip())[1]
        term = term[:cap.start()].strip().removesuffix(" với").strip()
    resolved = preference(db, term, maximum)
    if not resolved:
        return local("Mình chỉ đề xuất sở thích mua sắm khớp danh mục, thương hiệu hoặc sản phẩm công khai. Hãy thử tên trong catalog.")
    kind, subject, label = resolved
    old = existing(db, uid, kind, subject)
    if old and old["max_vnd"] == maximum:
        return local("Sở thích này đã được lưu.")
    proposal = {"id": uuid4(), "customer_id": uid, "kind": kind, "subject": subject, "label": label, "max_vnd": maximum,
                "state": state, "previous": old, "expires": monotonic() + 300}
    if not shopping.set_proposal(key, proposal):
        return local("Phiên đã hết hạn. Hãy gửi lại sở thích.")
    return local("Bạn có muốn cập nhật sở thích này?" if old else "Bạn có muốn lưu sở thích này?",
                 memory_proposal=describe(proposal))


def decide(db, uid, key, proposal_id, accepted):
    proposal = shopping.get_proposal(key, proposal_id)
    if not proposal or proposal["expires"] < monotonic():
        raise HTTPException(409, "Đề xuất đã hết hạn. Hãy gửi lại sở thích.")
    with db.transaction():
        db.execute("SELECT id FROM retail.customers WHERE id=%s FOR UPDATE", (uid,))
        if (setting(db, uid) != proposal["state"] or not shopping.get_proposal(key, proposal_id)
                or proposal["expires"] < monotonic()):
            raise HTTPException(409, "Đề xuất đã hết hiệu lực. Hãy gửi lại sở thích.")
        if not accepted:
            if not shopping.set_proposal(key, None, expected=proposal_id):
                raise HTTPException(409, "Đề xuất đã được xử lý.")
            return
        kind, subject = proposal["kind"], proposal["subject"]
        old = existing(db, uid, kind, subject)
        if old != proposal["previous"]:
            raise HTTPException(409, "Sở thích đã thay đổi. Hãy gửi lại đề xuất.")
        if old is None and db.execute(f"SELECT count(*) AS n FROM {TABLE} WHERE customer_id=%s", (uid,)).fetchone()["n"] >= LIMIT:
            raise HTTPException(409, "Đã lưu 20 mục hội thoại. Hãy xóa một mục trước khi lưu thêm.")
        db.execute(f"""INSERT INTO {TABLE}(customer_id,kind,subject,max_vnd) VALUES (%s,%s,%s,%s)
            ON CONFLICT(customer_id,kind,subject) DO UPDATE SET max_vnd=excluded.max_vnd,
                updated_at=clock_timestamp()""", (uid, kind, subject, proposal["max_vnd"]))
        shopping.set_proposal(key, None, expected=proposal_id)


def local(answer, items=(), **extra):
    return {"answer": answer, "items": list(items), "orders": [], "mode": "local", "provider": None,
            "model": None, "attempts": [], "tools": [], "intent": "conversation_memory",
            "agent_status": "local", "fallback": None, "as_of": datetime.now(timezone.utc).isoformat(),
            "citations": [{"title": row["source"], "version": row["version"], "source": row["license"],
                           "href": f"#/store/products/{row['id']}"} for row in items], **extra}


def recall(db, uid, scope, maximum):
    memories = saved(db, uid, for_chat=True, scope=scope)
    default = next((m["max_vnd"] for m in memories if m["kind"] == "budget"), None)
    used, items = [], {}
    used_default = False
    for row in memories:
        kind, subject = row["kind"], row["subject"]
        if kind == "budget":
            continue
        cap = maximum if maximum is not None else row["max_vnd"] if row["max_vnd"] is not None else default
        query = {"product_id": UUID(subject)} if kind == "product" else (
            {"q": "ô long"} if kind == "topic" else {kind: UUID(subject)})
        matches = [item for item in search(db, **query, budget=cap, priced_only=True, limit=30)
                   if item["can_order"] and shopping_scope.matches(item, scope)]
        if matches:
            items.update((item["id"], item) for item in matches[:5])
            used.append(describe(row)["label"])
            used_default |= maximum is None and row["max_vnd"] is None and default is not None
        if len(used) == RELEVANT:
            break
    if not items and maximum is None and default is not None:
        matches = [item for item in search(db, budget=default, priced_only=True, limit=1000)
                   if item["can_order"] and shopping_scope.matches(item, scope)][:5]
        items = {item["id"]: item for item in matches}
        used_default = bool(items)
    if not items:
        return None
    if used_default:
        used.append("Ngân sách thường dùng")
    return local("Gợi ý từ sở thích bạn đã xác nhận. Giá và tồn lấy từ catalog hiện tại.", list(items.values())[:5],
                 personalization={"engine": "sql", "memories_used": len(used), "sources": used})


def chat(db, message, maximum, account, key):
    start = perf_counter()
    q = shopping.normalize(message).strip(" .!?…")
    suffix = REMEMBER.search(q)
    # An explicit memory command is always handled locally, including unsupported content.
    command = suffix or re.search(r"\b(?:hãy nhớ|ghi nhớ|nhớ giúp|lưu giúp)\b", q)
    statement = q[:suffix.start()].strip() if suffix else q
    usual = "?" not in message and (USUAL.match(q) or USUAL_BUDGET.fullmatch(q))
    part = CAP.search(q)
    intent = q[:part.start()].strip() if part else q
    result = None
    try:
        if command or (account and usual):
            if account:
                result = propose(db, account["id"], key, statement)
            else:
                result = local("Đăng nhập và bật bộ nhớ cá nhân để nhận đề xuất lưu sở thích.")
        elif account and intent in RECALL:
            current = shopping.budget_and_query(part[0].strip(), maximum)[1] if part else maximum
            result = recall(db, account["id"], RECALL[intent], current)
    except Error as exc:
        logging.getLogger(__name__).warning("Shopping conversation memory unavailable: %s", type(exc).__name__)
        if command or usual:
            result = local("Bộ nhớ cá nhân đang tạm gián đoạn. Hãy thử lại sau.")
    if result is not None:
        result["duration_ms"] = round((perf_counter() - start) * 1000)
    return result
