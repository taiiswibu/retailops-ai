"""Inventory boundaries: staff writes, source evidence and PostgreSQL transactions."""
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import Field, field_validator

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, Text, Small, SKU, Limit, Offset, web_url, record_audit, locked_product

router = APIRouter(prefix="/api/v1/store/staff/inventory", tags=["inventory"])


def required(db, query, args=()):
    row = db.execute(query, args).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy bản ghi")
    return row


def page(rows, limit):
    return {"items": rows[:limit], "has_more": len(rows) > limit}


class Supplier(Input):
    code: SKU
    name: Text
    contact: str = Field(default="", max_length=500)
    address: str = Field(default="", max_length=1000)
    tax_code: str = Field(default="", max_length=80)
    website: str | None = None
    terms: str = Field(default="", max_length=2000)
    active: bool = True
    expected_version: int = Field(default=1, ge=1)
    check_website = field_validator("website")(web_url)


@router.get("/suppliers")
def suppliers(db: DB, role: Staff, q: str = Query(default="", max_length=100),
              active: bool | None = None, limit: Limit = 20, offset: Offset = 0):
    rows = db.execute("""SELECT * FROM retail.suppliers
        WHERE (code ILIKE %(q)s OR name ILIKE %(q)s)
        AND (%(active)s::boolean IS NULL OR active=%(active)s)
        ORDER BY code,id LIMIT %(limit)s OFFSET %(offset)s""",
        {"q": "%"+q+"%", "active": active, "limit": limit+1, "offset": offset}).fetchall()
    return page(rows, limit)


@router.post("/suppliers", status_code=201)
def add_supplier(body: Supplier, db: DB, role: Staff):
    try:
        with db.transaction():
            row = db.execute("""INSERT INTO retail.suppliers(code,name,contact,address,tax_code,website,terms,active)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                (body.code,body.name,body.contact,body.address,body.tax_code,body.website,body.terms,body.active)).fetchone()
            record_audit(db,role,"supplier_created",detail=str(row["id"]))
        return row
    except UniqueViolation:
        raise HTTPException(409, "Mã nhà cung cấp đã tồn tại") from None


@router.put("/suppliers/{supplier_id}")
def edit_supplier(supplier_id: UUID, body: Supplier, db: DB, role: Staff):
    try:
        with db.transaction():
            row = required(db,"SELECT * FROM retail.suppliers WHERE id=%s FOR UPDATE",(supplier_id,))
            if row["version"] != body.expected_version:
                raise HTTPException(409,"Nhà cung cấp đã thay đổi, tải lại trước khi sửa")
            row = db.execute("""UPDATE retail.suppliers SET code=%s,name=%s,contact=%s,address=%s,
                tax_code=%s,website=%s,terms=%s,active=%s,version=version+1 WHERE id=%s RETURNING *""",
                (body.code,body.name,body.contact,body.address,body.tax_code,body.website,body.terms,body.active,supplier_id)).fetchone()
            record_audit(db,role,"supplier_updated",detail=f"{supplier_id};v{row['version']}")
        return row
    except UniqueViolation:
        raise HTTPException(409,"Mã nhà cung cấp đã tồn tại") from None


@router.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: UUID, db: DB, role: Staff):
    row = required(db,"SELECT * FROM retail.suppliers WHERE id=%s",(supplier_id,))
    row["products"] = db.execute("""SELECT p.id,p.sku,s.evidence,s.confirmed_at FROM retail.supplier_products s
        JOIN retail.products p ON p.id=s.product_id WHERE supplier_id=%s ORDER BY p.sku""",(supplier_id,)).fetchall()
    row["audit"] = db.execute("""SELECT action,actor,detail,created_at FROM retail.catalog_audit
        WHERE detail LIKE %s ORDER BY id DESC LIMIT 50""",(str(supplier_id)+"%",)).fetchall()
    return row


class SupplierProduct(Input):
    product_id: UUID
    evidence: Text


@router.post("/suppliers/{supplier_id}/products")
def link_supplier(supplier_id: UUID, body: SupplierProduct, db: DB, role: Staff):
    with db.transaction():
        supplier = required(db,"SELECT * FROM retail.suppliers WHERE id=%s FOR UPDATE",(supplier_id,))
        if not supplier["active"]:
            raise HTTPException(409,"Nhà cung cấp đã ngừng sử dụng")
        locked_product(db,body.product_id)
        db.execute("""INSERT INTO retail.supplier_products(supplier_id,product_id,evidence,actor)
            VALUES (%s,%s,%s,%s) ON CONFLICT(supplier_id,product_id) DO UPDATE
            SET evidence=EXCLUDED.evidence,actor=EXCLUDED.actor,confirmed_at=now()""",
            (supplier_id,body.product_id,body.evidence,role))
        record_audit(db,role,"supplier_product_confirmed",body.product_id,detail=f"{supplier_id};{body.evidence}")
    return {"linked": True}
