"""Bounded CSV receipt import. Preview is read-only; confirmation reuses the ledger."""
import csv
import json
from datetime import date
from io import StringIO
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field, ValidationError

from retailops.automation.delivery import digest
from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, Text, locked_product
from retailops.store.inventory import (
    GoodsReceipt, ReceiptLine, required, receive_goods, validate_receipt_line, validate_stock_unit,
)

router = APIRouter(prefix='/api/v1/store/staff/inventory/purchases', tags=['receipt import'])
COLUMNS = ('sku', 'barcode', 'stock_unit', 'received', 'accepted', 'rejected',
           'supplier_lot', 'manufactured_on', 'expires_on', 'unit_cost_vnd')


class ReceiptCSV(Input):
    content: str = Field(min_length=1, max_length=1_000_000)
    document: Text


class ReceiptConfirmation(ReceiptCSV):
    expected_digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def purchase_lines(db, purchase_id):
    return db.execute('''SELECT i.*,p.sku,p.barcode,p.stock_unit,p.active,
        p.expiry_required,p.expiry_policy_confirmed,p.current_version
        FROM retail.purchase_items i JOIN retail.products p ON p.id=i.product_id
        WHERE i.purchase_id=%s ORDER BY p.sku''', (purchase_id,)).fetchall()


def parse_csv(body, lines, *, check_unit=True):
    reader = csv.DictReader(StringIO(body.content.lstrip('\ufeff')), strict=True)
    errors, items, preview, seen = [], [], [], set()
    try:
        fields = reader.fieldnames
    except csv.Error:
        raise HTTPException(422, 'CSV không hợp lệ; lưu lại bằng CSV UTF-8') from None
    if fields != list(COLUMNS):
        raise HTTPException(422, 'Sai cột hoặc thứ tự cột; tải lại mẫu CSV UTF-8')
    by_sku = {line['sku']: line for line in lines}
    try:
        for number, row in enumerate(reader, 2):
            if number > 101:
                raise HTTPException(422, 'Tối đa 100 dòng mỗi phiếu; tách theo PO/chứng từ')
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError('Số cột không khớp mẫu')
                row = {key: value.strip() for key, value in row.items()}
                line = by_sku.get(row['sku'])
                if not line:
                    raise ValueError('SKU không thuộc PO này')
                if row['sku'] in seen:
                    raise ValueError('SKU trùng trong tệp')
                seen.add(row['sku'])
                if row['barcode'] != (line['barcode'] or ''):
                    raise ValueError('Barcode không khớp SKU; giữ dạng văn bản và số 0 đầu')
                if check_unit and row['stock_unit'] != line['stock_unit']:
                    raise ValueError('Đơn vị phải khớp đơn vị tồn; chưa hỗ trợ tự quy đổi lốc/thùng')
                numbers = {}
                for key in ('received', 'accepted', 'rejected', 'unit_cost_vnd'):
                    if not row[key].isascii() or not row[key].isdecimal():
                        raise ValueError(f'{key}: cần số nguyên không dấu phân cách')
                    numbers[key] = int(row[key])
                item = ReceiptLine(purchase_item_id=line['id'], **numbers,
                    supplier_lot=row['supplier_lot'],
                    manufactured_on=date.fromisoformat(row['manufactured_on']) if row['manufactured_on'] else None,
                    expires_on=date.fromisoformat(row['expires_on']) if row['expires_on'] else None)
                items.append(item)
                preview.append({'row': number, 'sku': line['sku'], 'barcode': line['barcode'],
                    'stock_unit': line['stock_unit'], 'remaining': line['ordered']-line['received'],
                    **item.model_dump(mode='json')})
            except ValidationError:
                errors.append({'row': number, 'message': 'Giá trị thiếu hoặc ngoài giới hạn; kiểm tra lô, số lượng và giá nhập'})
            except ValueError as error:
                errors.append({'row': number, 'message': str(error)})
    except csv.Error:
        raise HTTPException(422, 'CSV không hợp lệ; lưu lại bằng CSV UTF-8') from None
    if not preview and not errors:
        raise HTTPException(422, 'CSV chưa có dòng hàng')
    return items, preview, errors


def receipt_payload(body, purchase_id, items):
    # Semantic identity prevents re-importing the same document/lines with a new key,
    # different row order, BOM or line endings. Different receipts remain possible.
    normalized = sorted((item.model_dump(mode='json') for item in items), key=lambda i: i['purchase_item_id'])
    key = uuid5(NAMESPACE_URL, digest({'purchase': str(purchase_id),
                                     'document': body.document, 'items': normalized}))
    return GoodsReceipt(key=key, document=body.document, items=normalized)


def preview_receipt(db, purchase_id, body):
    po = required(db, 'SELECT * FROM retail.purchase_orders WHERE id=%s FOR UPDATE', (purchase_id,))
    lines = purchase_lines(db, purchase_id)
    for pid in sorted({line['product_id'] for line in lines}):
        locked_product(db, pid)
    # Re-read product policy after locks; policy updates use the same product locks.
    lines = purchase_lines(db, purchase_id)
    items, preview, errors = parse_csv(body, lines)
    today = db.execute("SELECT (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day").fetchone()['day']
    by_id = {line['id']: line for line in lines}
    if po['status'] not in ('approved', 'partially_received'):
        errors.append({'row': 0, 'message': 'PO phải được duyệt và còn hàng chưa nhận'})
    for item, row in zip(items, preview):
        line = by_id[item.purchase_item_id]
        try:
            if not line['active']:
                raise HTTPException(409, 'SKU đã ngừng hoạt động')
            validate_receipt_line(item, line, line, today)
        except HTTPException as error:
            errors.append({'row': row['row'], 'message': error.detail})
    proof = digest(json.loads(json.dumps({'purchase': str(purchase_id), 'version': po['version'],
        'document': body.document, 'content': body.content, 'lines': lines, 'day': str(today)}, default=str)))
    return {'valid': not errors, 'digest': proof, 'purchase_version': po['version'],
            'items': preview, 'errors': errors}, items


@router.get('/{purchase_id}/receipt-import/template')
def template(purchase_id: UUID, db: DB, role: Staff):
    required(db, 'SELECT id FROM retail.purchase_orders WHERE id=%s', (purchase_id,))
    content = StringIO()
    writer = csv.writer(content)
    writer.writerow(COLUMNS)
    for line in purchase_lines(db, purchase_id):
        if line['received'] < line['ordered']:
            try:
                validate_stock_unit(line['stock_unit'])
            except ValueError:
                raise HTTPException(409, 'Đơn vị SKU không an toàn cho bảng tính; kiểm tra chính sách trước khi tải mẫu') from None
            writer.writerow([line['sku'], line['barcode'] or '', line['stock_unit'], '', '', '', '', '', '', ''])
    return Response('\ufeff'+content.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="receipt-template.csv"'})


@router.post('/{purchase_id}/receipt-import/preview')
def preview(purchase_id: UUID, body: ReceiptCSV, db: DB, role: Staff):
    with db.transaction():
        result, _ = preview_receipt(db, purchase_id, body)
        return result


@router.post('/{purchase_id}/receipt-import/confirm', status_code=201)
def confirm(purchase_id: UUID, body: ReceiptConfirmation, db: DB, role: Staff):
    with db.transaction():
        # Take the receipt key lock before the PO lock, matching manual receipts.
        items, _, errors = parse_csv(body, purchase_lines(db, purchase_id), check_unit=False)
        if errors:
            raise HTTPException(422, {'errors': errors})
        receipt = receipt_payload(body, purchase_id, items)
        db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,710))', (str(receipt.key),))
        old = db.execute('SELECT id FROM retail.goods_receipts WHERE request_key=%s', (receipt.key,)).fetchone()
        if old:
            return {'id': old['id'], 'replayed': True}
        result, _ = preview_receipt(db, purchase_id, body)
        if result['digest'] != body.expected_digest:
            raise HTTPException(409, 'PO, chính sách SKU hoặc tệp đã thay đổi; xem trước lại')
        if not result['valid']:
            raise HTTPException(422, {'errors': result['errors']})
        return receive_goods(purchase_id, receipt, db, role)
