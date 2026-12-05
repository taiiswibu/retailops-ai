"""Staff review and the public attribution/price records for the published catalog."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field
from psycopg.errors import UniqueViolation

from retailops.automation.api import authorized
from retailops.catalog import read
from retailops.commerce.auth import DB, Input

router = APIRouter(prefix="/api/v1/commerce", tags=["real catalog"])
Admin = Annotated[str, authorized("admin")]
Staff = Annotated[str, authorized("admin", "manager")]
Service = Annotated[str, authorized("service")]


def enqueue(db, actor, run_id=None):
    try:
        if run_id is None:
            return db.execute("INSERT INTO open_catalog.crawl_runs(actor) VALUES (%s) RETURNING id, state",
                              (actor,)).fetchone()
        row = db.execute("""
            UPDATE open_catalog.crawl_runs SET state='queued', error=NULL, finished_at=NULL
            WHERE id=%s AND state='failed' RETURNING id,state
        """, (run_id,)).fetchone()
        if not row:
            raise HTTPException(409, "Chỉ có thể tiếp tục job đã lỗi")
        return row
    except UniqueViolation:
        raise HTTPException(409, "Một job thu thập đang chạy hoặc đã xếp hàng") from None


@router.get("/catalog")
def public_catalog(db: DB):
    run_id = read.active_run(db)
    return {"mode": "open_data" if run_id else "uci", "currency": "VND" if run_id else "GBP",
            "release": run_id, **read.facets(db, run_id)}


@router.get("/catalog/open-data")
def public_export(db: DB, offset: int = 0, release: UUID | None = None):
    if not 0 <= offset <= 10000:
        raise HTTPException(422, "Offset không hợp lệ")
    if release and not db.execute("""
        SELECT 1 FROM open_catalog.crawl_runs WHERE id=%s AND state='published'
    """, (release,)).fetchone():
        raise HTTPException(404, "Không tìm thấy bản phát hành công khai")
    run_id = release or read.active_run(db)
    return {"release": run_id, "license": "ODbL-1.0", "sources": ["Open Food Facts", "Open Prices"],
            "items": read.products(db, run_id, offset=offset, limit=100) if run_id else []}


@router.get("/catalog/prices/{code}")
def price_history(code: str, db: DB):
    return read.history(db, code)


@router.get("/staff/catalog")
def monitoring(db: DB, role: Staff):
    jobs = db.execute("""
        SELECT r.*, q.received, q.rejected, q.duplicates, q.captured_prices, q.unmatched_prices,
               q.unqualified_prices, q.new_products, q.changed_products, stats.products, stats.images,
               stats.names_vi, stats.brands, stats.categories, stats.packages
        FROM open_catalog.crawl_runs r
        LEFT JOIN open_catalog.data_quality_results q ON q.run_id=r.id
        CROSS JOIN LATERAL (
            SELECT count(*) AS products, count(image_url) AS images, count(name_vi) AS names_vi,
                   count(brand) AS brands, count(category) AS categories, count(package) AS packages
            FROM open_catalog.product_sources p WHERE p.run_id=r.id
        ) stats
        ORDER BY r.created_at DESC LIMIT 15
    """).fetchall()
    sources = db.execute("""
        SELECT s.*, last_check.fetched_at FROM open_catalog.data_sources s
        LEFT JOIN LATERAL (
            SELECT max(fetched_at) AS fetched_at FROM open_catalog.raw_pages p WHERE p.source=s.id
        ) last_check ON true ORDER BY id
    """).fetchall()
    return {"active": read.active_run(db), "sources": sources, "jobs": jobs}


@router.get("/staff/catalog/runs/{run_id}/preview")
def preview(run_id: UUID, db: DB, role: Staff, offset: int = 0):
    if not 0 <= offset <= 10000:
        raise HTTPException(422, "Offset không hợp lệ")
    return read.products(db, run_id, limit=31, offset=offset)


@router.post("/staff/catalog/runs", status_code=202)
def start(db: DB, role: Admin):
    return enqueue(db, role)


@router.post("/staff/catalog/runs/{run_id}/resume", status_code=202)
def resume(run_id: UUID, db: DB, role: Admin):
    return enqueue(db, role, run_id)


@router.post("/service/catalog/runs", status_code=202)
def orchestrate(db: DB, role: Service):
    return enqueue(db, "n8n")


class ReviewApproval(Input):
    reviewed_count: int = Field(ge=1, le=250)
    note: str = Field(min_length=5, max_length=220, pattern=r"\S")


@router.post("/staff/catalog/runs/{run_id}/publish")
def publish(run_id: UUID, body: ReviewApproval, db: DB, role: Admin):
    with db.transaction():
        row = db.execute("SELECT state FROM open_catalog.crawl_runs WHERE id=%s FOR UPDATE", (run_id,)).fetchone()
        if not row or row["state"] not in ("ready", "published"):
            raise HTTPException(409, "Job chưa đủ điều kiện duyệt")
        quality = db.execute("""
            SELECT q.received, count(p.barcode) AS products
            FROM open_catalog.data_quality_results q
            LEFT JOIN open_catalog.product_sources p ON p.run_id=q.run_id
            WHERE q.run_id=%s GROUP BY q.received
        """, (run_id,)).fetchone()
        if not quality or quality["products"] < 1:
            raise HTTPException(409, "Không có sản phẩm hợp lệ")
        if not min(30, quality["products"]) <= body.reviewed_count <= quality["products"]:
            raise HTTPException(422, "Cần xác nhận số mẫu đã đối chiếu")
        db.execute("""
            UPDATE open_catalog.crawl_runs SET state='published', published_at=coalesce(published_at,now()),
                published_by=coalesce(published_by,%s), reviewed_count=coalesce(reviewed_count,%s),
                review_note=coalesce(review_note,%s) WHERE id=%s
        """, (role, body.reviewed_count, body.note.strip(), run_id))
        activate(db, run_id, role)
    return {"active": run_id}


def activate(db, run_id, role):
    db.execute("""
        INSERT INTO open_catalog.publication(singleton,run_id,changed_by) VALUES (true,%s,%s)
        ON CONFLICT (singleton) DO UPDATE SET run_id=excluded.run_id, changed_by=excluded.changed_by, changed_at=now()
    """, (run_id, role))


@router.post("/staff/catalog/rollback")
def rollback(db: DB, role: Admin):
    activate(db, None, role)
    return {"active": None}
