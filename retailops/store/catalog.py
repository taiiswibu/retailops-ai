import os
import re
from datetime import date, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from pydantic import Field, StringConstraints, field_validator, model_validator

from retailops.automation.api import authorized
from retailops.catalog.collect import OFF, PRICES, barcode, stable_hash
from retailops.commerce.auth import DB, Input

router = APIRouter(prefix="/api/v1/store", tags=["retail catalog"])
Staff = Annotated[str, authorized("admin", "manager")]
Admin = Annotated[str, authorized("admin")]
Service = Annotated[str, authorized("service")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Small = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
SKU = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9._-]{0,39}$")]
Money = Annotated[int, Field(strict=True, gt=0, le=9999999999)]
Offset = Annotated[int, Query(ge=0, le=10000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def web_url(value):
    if value is None:
        return None
    url = urlsplit(value)
    if (len(value) > 1000 or url.scheme != "https" or not url.hostname or url.username
            or url.password or url.fragment or url.port not in (None, 443)):
        raise ValueError("URL HTTPS công khai không hợp lệ")
    return value


class Category(Input):
    name: Small
    parent_id: UUID | None = None


class Brand(Input):
    name: Small


class Source(Input):
    name: Small
    url: str
    license: Small
    evidence: Text
    check_url = field_validator("url")(web_url)


class Revision(Input):
    name: Text
    name_vi: Text | None = None
    name_vi_origin: Literal['source','editorial_translation'] | None = None
    brand_id: UUID | None = None
    category_id: UUID | None = None
    package: Small | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1800)] | None = None
    image_url: str | None = None
    source_item_url: str | None = None
    source_id: UUID
    observed_at: datetime | None = None
    reference_vnd: Money | None = None
    price_observed_on: date | None = None
    reference_url: str | None = None
    check_urls = field_validator("image_url", "source_item_url", "reference_url")(web_url)


class CreateProduct(Revision):
    sku: SKU
    barcode: str | None = None

    @field_validator("barcode")
    @classmethod
    def valid_barcode(cls, value):
        if value is not None and barcode(value) is None:
            raise ValueError("GTIN không hợp lệ")
        return value


class EditProduct(Revision):
    expected_version: int = Field(ge=1)


class Review(Input):
    version: int = Field(ge=1)
    evidence: Text


class ReleaseItem(Input):
    id: UUID
    version: int = Field(ge=1)


class Release(Input):
    items: list[ReleaseItem] = Field(min_length=1, max_length=500)
    evidence: Text


class SalePrice(Review):
    amount_vnd: Money


class BulkSalePriceItem(Input):
    product_id: UUID
    version: int = Field(ge=1)
    amount_vnd: Money


class BulkSalePriceApproval(Input):
    items: list[BulkSalePriceItem] = Field(min_length=1, max_length=500)
    evidence: Text

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Không được lặp sản phẩm trong lô duyệt giá")
        return self


class Receipt(Input):
    quantity: int = Field(strict=True, ge=1, le=1000000)
    evidence: Text


class FeedItem(Input):
    sku: SKU
    barcode: str | None = None
    name: Text
    name_vi: Text | None = None
    brand: Small | None = None
    category: list[Small] = Field(default_factory=list, max_length=5)
    package: Small | None = None
    image_url: str | None = None
    source_item_url: str | None = None
    observed_at: datetime | None = None
    reference_vnd: Money | None = None
    price_observed_on: date | None = None
    reference_url: str | None = None
    check_urls = field_validator("image_url", "source_item_url", "reference_url")(web_url)


class Feed(Input):
    source: Source
    items: list[FeedItem] = Field(min_length=1, max_length=500)


_COLUMNS = """
  p.id, p.sku, p.barcode, p.current_version, p.published_version, p.active,
  r.version, r.name, r.name_vi, r.name_vi_origin, r.package, r.description, r.image_url, r.image_checked_at,
  r.image_sha256, r.image_width, r.image_height,
  r.quality_evidence->'warnings' AS quality_warnings,
  r.source_id, r.source_item_url, r.observed_at, r.price_observed_on, r.reference_vnd, r.reference_url,
  r.brand_id, r.category_id, b.name AS brand, c.name AS category,
  s.name AS source, s.url AS source_url, s.license,
  p.expiry_required,p.expiry_policy_confirmed,p.stock_unit,p.minimum_stock,
  price.amount_vnd AS sale_vnd,
  CASE WHEN price.evidence LIKE 'PORTFOLIO SIMULATED ASSUMPTION%%' THEN 'portfolio_assumed'
       WHEN price.amount_vnd IS NOT NULL THEN 'approved_sourced' ELSE NULL END AS price_kind,
  greatest(coalesce(stock.quantity, 0), 0) AS available,
  (p.active AND p.published_version = r.version AND price.amount_vnd IS NOT NULL
    AND coalesce(stock.quantity, 0) > 0) AS can_order
"""
_JOINS = """
  JOIN retail.sources s ON s.id=r.source_id
  LEFT JOIN retail.brands b ON b.id=r.brand_id
  LEFT JOIN retail.categories c ON c.id=r.category_id
  LEFT JOIN LATERAL (
    SELECT amount_vnd,evidence FROM retail.sale_prices WHERE product_id=p.id AND version=r.version
    ORDER BY approved_at DESC, id DESC LIMIT 1
  ) price ON true
  LEFT JOIN LATERAL (
    SELECT sellable AS quantity FROM retail.inventory_balances WHERE product_id=p.id
  ) stock ON true
"""


def search(db, *, public=True, q="", category=None, brand=None, product_id=None, limit=30, offset=0, state=None,
           budget=None, priced_only=False, reference_pending=False, sale_missing=False):
    version = "p.published_version" if public else "p.current_version"
    evidence = "" if public else ", s.evidence AS source_evidence"
    return db.execute(f"""
        WITH RECURSIVE category_tree(id) AS (
            SELECT %(category)s::uuid WHERE %(category)s IS NOT NULL
            UNION ALL SELECT c.id FROM retail.categories c JOIN category_tree t ON c.parent_id=t.id
        )
        SELECT {_COLUMNS}{evidence}
        FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version={version}
        {_JOINS}
        WHERE (NOT %(public)s OR p.active)
          AND (%(q)s='' OR p.sku=upper(%(q)s) OR p.barcode=%(q)s
               OR to_tsvector('simple',concat_ws(' ',r.name,r.name_vi,b.name,c.name,r.package))
                   @@ plainto_tsquery('simple',%(q)s))
          AND (%(category)s IS NULL OR r.category_id IN (SELECT id FROM category_tree))
          AND (%(brand)s::uuid IS NULL OR r.brand_id=%(brand)s)
          AND (%(product)s::uuid IS NULL OR p.id=%(product)s)
          AND (%(state)s::text IS NULL OR CASE WHEN NOT p.active THEN 'retired'
                WHEN p.published_version=p.current_version THEN 'published' ELSE 'draft' END=%(state)s)
          AND (%(budget)s::bigint IS NULL OR price.amount_vnd <= %(budget)s)
          AND (NOT %(priced)s OR price.amount_vnd IS NOT NULL)
          AND (NOT %(reference_pending)s OR (r.reference_vnd IS NOT NULL AND price.amount_vnd IS NULL))
          AND (NOT %(sale_missing)s OR price.amount_vnd IS NULL)
        ORDER BY CASE WHEN p.sku=upper(%(q)s) OR p.barcode=%(q)s THEN 0 ELSE 1 END,
          CASE WHEN %(public)s THEN (p.active AND p.published_version=r.version
            AND price.amount_vnd IS NOT NULL AND coalesce(stock.quantity,0)>0) ELSE false END DESC,p.sku
        LIMIT %(limit)s OFFSET %(offset)s
    """, {"public": public, "q": q.strip(), "category": category, "brand": brand, "product": product_id,
          "limit": limit, "offset": offset, "state": state, "budget": budget, "priced": priced_only,
          "reference_pending": reference_pending, "sale_missing": sale_missing}).fetchall()


def record_audit(db, actor, action, product_id=None, version=None, detail=None):
    db.execute("""
        INSERT INTO retail.catalog_audit(actor,action,product_id,version,detail)
        VALUES (%s,%s,%s,%s,%s)
    """, (actor, action, product_id, version, detail))


def locked_product(db, product_id):
    result = db.execute("SELECT * FROM retail.products WHERE id=%s FOR UPDATE", (product_id,)).fetchone()
    if result is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm")
    return result


def save_revision(db, product_id, version, body, actor):
    if (body.reference_vnd is None) != (body.price_observed_on is None):
        raise HTTPException(422, "Giá tham chiếu cần kèm ngày quan sát")
    origin = body.name_vi_origin
    if body.name_vi and origin is None:
        prior = db.execute('SELECT name_vi,name_vi_origin FROM retail.revisions WHERE product_id=%s AND version=%s',
                           (product_id,version-1)).fetchone()
        origin = prior['name_vi_origin'] if prior and prior['name_vi']==body.name_vi else 'editorial_translation'
    db.execute("""
        INSERT INTO retail.revisions(product_id,version,name,name_vi,name_vi_origin,brand_id,category_id,package,description,
          image_url,source_id,source_item_url,observed_at,reference_vnd,price_observed_on,reference_url,actor)
        VALUES (%(id)s,%(version)s,%(name)s,%(name_vi)s,%(name_vi_origin)s,%(brand_id)s,%(category_id)s,%(package)s,%(description)s,
          %(image_url)s,%(source_id)s,%(source_item_url)s,coalesce(%(observed_at)s,now()),%(reference_vnd)s,
          %(price_observed_on)s,%(reference_url)s,%(actor)s)
    """, body.model_dump() | {"id": product_id, "version": version, "actor": actor, 'name_vi_origin':origin})
    record_audit(db, actor, "revision", product_id, version)


def create_product(db, body, actor):
    result = db.execute("INSERT INTO retail.products(sku,barcode) VALUES (%s,%s) RETURNING id",
                        (body.sku, body.barcode)).fetchone()
    save_revision(db, result["id"], 1, body, actor)
    return result["id"]


def save_source(db, body):
    return db.execute("""
        INSERT INTO retail.sources(name,url,license,evidence) VALUES (%s,%s,%s,%s)
        ON CONFLICT (name,url,license,evidence) DO UPDATE SET name=excluded.name RETURNING id
    """, (body.name, body.url, body.license, body.evidence)).fetchone()["id"]


@router.get("/products")
def products(db: DB, q: Annotated[str, Query(max_length=120)] = "", category: UUID | None = None,
             brand: UUID | None = None, limit: Limit = 24, offset: Offset = 0):
    rows = search(db, q=q, category=category, brand=brand, offset=offset, limit=limit + 1)
    return {"items": rows[:limit], "has_more": len(rows) > limit}


@router.get("/products/{product_id}")
def detail(product_id: UUID, db: DB):
    rows = search(db, product_id=product_id)
    if not rows:
        raise HTTPException(404, "Không tìm thấy sản phẩm")
    return rows[0]


@router.get("/facets")
def facets(db: DB):
    categories = db.execute("""
        WITH RECURSIVE public_categories(id) AS (
          SELECT r.category_id FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id
            AND r.version=p.published_version WHERE p.active AND r.category_id IS NOT NULL
          UNION SELECT c.parent_id FROM retail.categories c JOIN public_categories v ON v.id=c.id
            WHERE c.parent_id IS NOT NULL
        )
        SELECT id,parent_id,name FROM retail.categories WHERE id IN (SELECT id FROM public_categories) ORDER BY name
    """).fetchall()
    brands = db.execute("""
        SELECT id,name FROM retail.brands WHERE id IN (
          SELECT r.brand_id FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id
            AND r.version=p.published_version WHERE p.active
        ) ORDER BY name
    """).fetchall()
    return {"categories": categories, "brands": brands}


@router.get("/staff/facets")
def staff_facets(db: DB, role: Staff):
    return {"categories": db.execute("SELECT id,parent_id,name FROM retail.categories ORDER BY name").fetchall(),
            "brands": db.execute("SELECT id,name FROM retail.brands ORDER BY name").fetchall()}


@router.get("/open-data")
def open_data(db: DB, offset: Offset = 0):
    rows = db.execute("""
        SELECT p.barcode,r.name,r.name_vi,r.package,r.image_url,r.source_item_url,r.observed_at,
               b.name AS brand,c.name AS category,r.reference_vnd,r.reference_url,r.price_observed_on
        FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
        JOIN retail.sources s ON s.id=r.source_id LEFT JOIN retail.brands b ON b.id=r.brand_id
        LEFT JOIN retail.categories c ON c.id=r.category_id
        WHERE p.active AND s.name='Open Food Facts và Open Prices' AND s.url=%s AND s.license='ODbL-1.0; ảnh CC BY-SA'
        ORDER BY p.sku LIMIT 101 OFFSET %s
    """, (OFF, offset)).fetchall()
    return {"license": "ODbL-1.0", "sources": [OFF, PRICES], "items": rows[:100], "has_more": len(rows) > 100}


@router.get("/staff/products")
def admin_products(db: DB, role: Staff, q: Annotated[str, Query(max_length=120)] = "",
                   category: UUID | None = None, brand: UUID | None = None, limit: Limit = 20, offset: Offset = 0,
                   state: Annotated[str | None, Query(pattern="^(draft|published|retired)$")] = None,
                   reference_pending: bool = False, sale_missing: bool = False):
    rows = search(db, public=reference_pending or sale_missing, q=q, category=category, brand=brand, state=state,
                  limit=limit + 1, offset=offset, reference_pending=reference_pending, sale_missing=sale_missing)
    return {"items": rows[:limit], "has_more": len(rows) > limit}


@router.get("/staff/products/{product_id}/history")
def history(product_id: UUID, db: DB, role: Staff):
    return {"audit": db.execute("""
        SELECT action, version, actor, detail, created_at FROM retail.catalog_audit
        WHERE product_id=%s ORDER BY id DESC LIMIT 100
    """, (product_id,)).fetchall(), "prices": db.execute("""
        SELECT amount_vnd, version, evidence, actor, approved_at FROM retail.sale_prices
        WHERE product_id=%s ORDER BY approved_at DESC,id DESC LIMIT 100
    """, (product_id,)).fetchall()}


@router.get("/staff/sources")
def sources(db: DB, role: Staff):
    return db.execute("SELECT * FROM retail.sources ORDER BY name,id").fetchall()


@router.post("/staff/sources", status_code=201)
def add_source(body: Source, db: DB, role: Admin):
    with db.transaction():
        source = save_source(db, body)
        record_audit(db, role, "source", detail=str(source))
    return {"id": source}


@router.post("/staff/brands", status_code=201)
def brand_add(body: Brand, db: DB, role: Staff):
    try:
        with db.transaction():
            row = db.execute("INSERT INTO retail.brands(name) VALUES (%s) RETURNING id", (body.name,)).fetchone()
            record_audit(db, role, "brand_create", detail=str(row["id"]))
            return row
    except UniqueViolation:
        raise HTTPException(409, "Thương hiệu đã tồn tại") from None


@router.put("/staff/brands/{brand_id}")
def brand_edit(brand_id: UUID, body: Brand, db: DB, role: Staff):
    try:
        with db.transaction():
            row = db.execute("UPDATE retail.brands SET name=%s WHERE id=%s RETURNING id", (body.name, brand_id)).fetchone()
            if not row:
                raise HTTPException(404, "Không tìm thấy thương hiệu")
            record_audit(db, role, "brand_edit", detail=str(brand_id))
            return row
    except UniqueViolation:
        raise HTTPException(409, "Thương hiệu đã tồn tại") from None


def save_category(db, role, body, category_id=None):
    try:
        with db.transaction():
            db.execute("SELECT pg_advisory_xact_lock(702)")
            if category_id is None:
                row = db.execute("INSERT INTO retail.categories(name,parent_id) VALUES (%s,%s) RETURNING id",
                                 (body.name, body.parent_id)).fetchone()
            else:
                cycle = db.execute("""
                    WITH RECURSIVE children(id) AS (
                      SELECT %s::uuid UNION ALL SELECT c.id FROM retail.categories c JOIN children p ON c.parent_id=p.id
                    ) SELECT 1 FROM children WHERE id=%s
                """, (category_id, body.parent_id)).fetchone()
                if cycle:
                    raise HTTPException(409, "Danh mục cha sẽ tạo vòng")
                row = db.execute("UPDATE retail.categories SET name=%s,parent_id=%s WHERE id=%s RETURNING id",
                                 (body.name, body.parent_id, category_id)).fetchone()
            if not row:
                raise HTTPException(404, "Không tìm thấy danh mục")
            record_audit(db, role, "category_update", detail=str(row["id"]))
            return row
    except (UniqueViolation, ForeignKeyViolation):
        raise HTTPException(409, "Danh mục trùng hoặc không tìm thấy danh mục cha") from None


@router.post("/staff/categories", status_code=201)
def category_add(body: Category, db: DB, role: Staff):
    return save_category(db, role, body)


@router.put("/staff/categories/{category_id}")
def category_edit(category_id: UUID, body: Category, db: DB, role: Staff):
    return save_category(db, role, body, category_id)


@router.post("/staff/products", status_code=201)
def create(body: CreateProduct, db: DB, role: Staff):
    try:
        with db.transaction():
            return {"id": create_product(db, body, role)}
    except (UniqueViolation, ForeignKeyViolation):
        raise HTTPException(409, "SKU/barcode đã tồn tại hoặc tham chiếu không hợp lệ") from None


@router.put("/staff/products/{product_id}")
def edit(product_id: UUID, body: EditProduct, db: DB, role: Staff):
    try:
        with db.transaction():
            product = locked_product(db, product_id)
            if product["current_version"] != body.expected_version:
                raise HTTPException(409, "Sản phẩm đã có phiên bản mới")
            version = product["current_version"] + 1
            save_revision(db, product_id, version, body, role)
            db.execute("UPDATE retail.products SET current_version=%s WHERE id=%s", (version, product_id))
            return {"version": version}
    except ForeignKeyViolation:
        raise HTTPException(422, "Tham chiếu nguồn, danh mục hoặc thương hiệu không tồn tại") from None


@router.post("/staff/release")
def publish_release(body: Release, db: DB, role: Staff):
    revisions = {item.id: item.version for item in body.items}
    if len(revisions) != len(body.items):
        raise HTTPException(422, "Trùng sản phẩm trong lô duyệt")
    with db.transaction():
        for product_id, version in sorted(revisions.items()):
            item = locked_product(db, product_id)
            if item["current_version"] != version or not item["active"]:
                raise HTTPException(409, "Lô chứa phiên bản cũ hoặc sản phẩm ngừng bán")
            db.execute("UPDATE retail.products SET published_version=%s WHERE id=%s", (version, product_id))
            record_audit(db, role, "publish", product_id, version, body.evidence)
    return {"published": len(revisions)}


@router.post("/staff/products/{product_id}/publish")
def publish(product_id: UUID, body: Review, db: DB, role: Staff):
    with db.transaction():
        current = locked_product(db, product_id)
        if current["current_version"] != body.version:
            raise HTTPException(409, "Chỉ duyệt được phiên bản hiện hành")
        db.execute("UPDATE retail.products SET published_version=%s,active=true WHERE id=%s", (body.version, product_id))
        record_audit(db, role, "publish", product_id, body.version, body.evidence)
    return {"version": body.version}


@router.post("/staff/products/{product_id}/retire")
def retire(product_id: UUID, body: Review, db: DB, role: Staff):
    with db.transaction():
        current = locked_product(db, product_id)
        if current["current_version"] != body.version:
            raise HTTPException(409, "Sản phẩm đã có phiên bản mới")
        db.execute("UPDATE retail.products SET active=false WHERE id=%s", (product_id,))
        record_audit(db, role, "retire", product_id, body.version, body.evidence)
    return {"active": False}


@router.post("/staff/products/{product_id}/price", status_code=201)
def approve_price(product_id: UUID, body: SalePrice, db: DB, role: Staff):
    with db.transaction():
        current = locked_product(db, product_id)
        if not current["active"] or current["published_version"] != body.version:
            raise HTTPException(409, "Giá bán phải gắn với phiên bản đang phát hành")
        db.execute("""
            INSERT INTO retail.sale_prices(product_id,version,amount_vnd,evidence,actor) VALUES (%s,%s,%s,%s,%s)
        """, (product_id, body.version, body.amount_vnd, body.evidence, role))
        record_audit(db, role, "price_approved", product_id, body.version)
    return {"sale_vnd": body.amount_vnd}


@router.post("/staff/prices/bulk", status_code=201)
def approve_prices_bulk(body: BulkSalePriceApproval, db: DB, role: Admin):
    """Duyệt các giá bán explicit theo revision công bố, nguyên tử và có replay."""
    ordered = sorted(body.items, key=lambda item: str(item.product_id))
    digest = stable_hash({
        "items": [{"product_id": str(item.product_id), "version": item.version,
                   "amount_vnd": item.amount_vnd} for item in ordered],
        "evidence": body.evidence,
    })
    approved = replayed = 0
    with db.transaction():
        locked = {item.product_id: locked_product(db, item.product_id) for item in ordered}
        # Product locks serialize exact retries, including after a newer approval.
        prior = db.execute("""
            SELECT 1 FROM retail.catalog_audit
            WHERE product_id=ANY(%s) AND action='price_bulk_approved' AND detail=%s LIMIT 1
        """, ([item.product_id for item in ordered], f"digest={digest}; evidence={body.evidence}")).fetchone()
        if prior:
            return {"approved": 0, "replayed": len(ordered), "digest": digest}
        for item in ordered:
            current = locked[item.product_id]
            if not current or not current["active"] or current["published_version"] != item.version:
                raise HTTPException(
                    409,
                    f"SKU {item.product_id} không còn ở phiên bản công bố; thu thập lại trước khi duyệt",
                )

        for item in ordered:
            latest = db.execute("""
                SELECT amount_vnd, evidence FROM retail.sale_prices
                WHERE product_id=%s AND version=%s
                ORDER BY approved_at DESC, id DESC LIMIT 1
            """, (item.product_id, item.version)).fetchone()
            if latest and latest["amount_vnd"] == item.amount_vnd and latest["evidence"] == body.evidence:
                replayed += 1
                continue
            db.execute("""
                INSERT INTO retail.sale_prices(product_id,version,amount_vnd,evidence,actor)
                VALUES (%s,%s,%s,%s,%s)
            """, (item.product_id, item.version, item.amount_vnd, body.evidence, role))
            approved += 1
        for item in ordered:
            record_audit(db, role, "price_bulk_approved", item.product_id, item.version,
                         f"digest={digest}; evidence={body.evidence}")
    return {"approved": approved, "replayed": replayed, "digest": digest}


@router.post("/staff/products/{product_id}/receipt", status_code=201)
def receive(product_id: UUID, body: Receipt, db: DB, role: Staff):
    if os.getenv('RETAILOPS_ALLOW_UNCLASSIFIED_RECEIPT') != '1':
        raise HTTPException(409,'Nhận hàng qua đơn nhập đã duyệt và phiếu nhận có lô; đường nhập cũ chỉ dành cho đối chiếu fixture')
    from retailops.store.stock import legacy_receipt
    with db.transaction():
        row = legacy_receipt(db,product_id,body.quantity,body.evidence,role)
    return row


def catalog_term(db, table, name, parent_id=None):
    if not name:
        return None
    if table == "brands":
        return db.execute("""
            INSERT INTO retail.brands(name) VALUES (%s) ON CONFLICT(name) DO UPDATE SET name=excluded.name RETURNING id
        """, (name,)).fetchone()["id"]
    return db.execute("""
        INSERT INTO retail.categories(name,parent_id) VALUES (%s,%s)
        ON CONFLICT(parent_id,name) DO UPDATE SET name=excluded.name RETURNING id
    """, (name, parent_id)).fetchone()["id"]


def stage_items(db, actor, source, items):
    imported = skipped = 0
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(702)")
        source_id = save_source(db, source)
        for item in items:
            try:
                with db.transaction():
                    brand_id = catalog_term(db, "brands", item.brand)
                    category_id = None
                    for name in item.category:
                        category_id = catalog_term(db, "categories", name, category_id)
                    data = CreateProduct(**item.model_dump(exclude={"brand", "category"}), source_id=source_id,
                                         brand_id=brand_id, category_id=category_id, name_vi_origin='source' if item.name_vi else None)
                    create_product(db, data, actor)
                    imported += 1
            except UniqueViolation:
                skipped += 1
        record_audit(db, actor, "import_draft", detail=f"source={source_id}; imported={imported}; duplicates={skipped}")
    return {"imported": imported, "duplicates": skipped}


@router.post("/staff/import", status_code=201)
def import_feed(body: Feed, db: DB, role: Staff):
    # Validate every row before any writes. Ordering or stock cannot be imported here.
    for item in body.items:
        if item.barcode and not barcode(item.barcode):
            raise HTTPException(422, "GTIN không hợp lệ trong tệp")
        if (item.reference_vnd is None) != (item.price_observed_on is None):
            raise HTTPException(422, "Dòng giá tham chiếu thiếu ngày quan sát")
    return stage_items(db, role, body.source, body.items)


@router.get("/staff/source-runs")
def source_runs(db: DB, role: Staff):
    return db.execute("""
        SELECT r.id,r.created_at,r.state,r.error,r.requests,r.next_page,
               q.received,q.rejected,q.duplicates,q.captured_prices,a.products
        FROM open_catalog.crawl_runs r LEFT JOIN open_catalog.data_quality_results q ON q.run_id=r.id
        CROSS JOIN LATERAL (SELECT count(*) AS products FROM open_catalog.product_sources p WHERE p.run_id=r.id) a
        ORDER BY r.created_at DESC LIMIT 20
    """).fetchall()


@router.post("/staff/source-runs/{run_id}/stage", status_code=201)
def stage_run(run_id: UUID, db: DB, role: Staff):
    rows = db.execute("""
        SELECT p.*,a.amount,a.observed_on,a.source_url AS reference_url FROM open_catalog.product_sources p
        JOIN open_catalog.crawl_runs j ON j.id=p.run_id AND j.state IN ('ready','published')
        LEFT JOIN LATERAL (
          SELECT amount,observed_on,source_url FROM open_catalog.price_observations a
          WHERE a.run_id=p.run_id AND a.barcode=p.barcode AND a.amount<=9999999999
          ORDER BY observed_on DESC,source_price_id DESC LIMIT 1
        ) a ON true
        WHERE p.run_id=%s ORDER BY p.barcode
    """, (run_id,)).fetchall()
    if not rows:
        raise HTTPException(409, "Job chưa có sản phẩm đủ điều kiện staging")
    source = Source(name="Open Food Facts và Open Prices", url=OFF, license="ODbL-1.0; ảnh CC BY-SA",
                    evidence=f"Snapshot {run_id}; https://openfoodfacts.github.io/open-prices/guides/data/")
    items = [FeedItem(sku=f"OFF-{r['barcode']}", barcode=r["barcode"], name=r["name"], name_vi=r["name_vi"],
                      brand=r["brand"], category=[r["category"]] if r["category"] else [],
                      package=r["package"], image_url=r["image_url"], source_item_url=r["source_url"],
                      observed_at=r["collected_at"], reference_vnd=int(r["amount"]) if r["amount"] else None,
                      price_observed_on=r["observed_on"], reference_url=r["reference_url"]) for r in rows]
    return stage_items(db, role, source, items)


@router.post("/staff/products/{product_id}/verify-image")
def verify_image(product_id: UUID, body: Review, db: DB, role: Staff):
    row = db.execute("SELECT image_url FROM retail.revisions WHERE product_id=%s AND version=%s",
                     (product_id, body.version)).fetchone()
    url = row["image_url"] if row else None
    from retailops.store.images import check_image, ImageCheckError
    if not url:
        raise HTTPException(422, "Chưa có ảnh")
    try:
        proof = check_image(url)
    except (ImageCheckError, httpx.TransportError) as error:
        with db.transaction():
            db.execute("""UPDATE retail.revisions SET image_checked_at=NULL,image_sha256=NULL,
                image_width=NULL,image_height=NULL WHERE product_id=%s AND version=%s""", (product_id,body.version))
        if isinstance(error, httpx.TransportError):
            raise HTTPException(503, "Không kết nối được nguồn ảnh") from None
        raise HTTPException(422, str(error)) from None
    with db.transaction():
        db.execute("""UPDATE retail.revisions SET image_checked_at=now(),image_sha256=%s,
            image_width=%s,image_height=%s WHERE product_id=%s AND version=%s AND image_url=%s""",
            (proof['sha256'],proof['width'],proof['height'],product_id,body.version,url))
        record_audit(db, role, "image_verified", product_id, body.version, url)
    return {"verified": True, **proof}


@router.get("/staff/quality")
def quality(db: DB, role: Staff):
    return db.execute("""
       SELECT count(*) AS total, count(*) FILTER (WHERE p.active AND p.published_version IS NOT NULL) AS published,
          count(r.name_vi) AS names_vi, count(r.image_url) AS image_urls,
          count(*) FILTER (WHERE r.image_checked_at IS NOT NULL AND r.image_sha256 IS NOT NULL) AS verified_images, count(r.reference_vnd) AS reference_prices,
          count(r.brand_id) AS brands, count(r.category_id) AS categories, count(r.package) AS packages,
          count(*) FILTER (WHERE p.active AND p.published_version IS NOT NULL
            AND EXISTS (SELECT 1 FROM retail.sale_prices a WHERE a.product_id=p.id AND a.version=p.published_version)
            AND (SELECT sellable FROM retail.inventory_balances WHERE product_id=p.id)>0
          ) AS ready_to_sell
       FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
    """).fetchone()
