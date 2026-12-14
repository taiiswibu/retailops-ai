"""Admin spreadsheet template and bounded upload; purchasing stays in inventory.py."""

import base64
import csv
from io import BytesIO, StringIO
from itertools import islice

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from pydantic import Field

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, search

router = APIRouter(prefix='/api/v1/store/staff/inventory/bulk', tags=['bulk receiving'])
HEADERS = ('SKU', 'Barcode', 'Tên sản phẩm', 'Quy cách', 'Đơn vị bán/tồn', 'Giá bán VND',
           'Nhà cung cấp', 'Giá nhập VND', 'Số lượng nhập', 'Mã lô', 'Hạn sử dụng',
           'Chứng từ', 'Mã sản phẩm', 'Phiên bản', 'Cần hạn sử dụng', 'Chính sách đã duyệt',
           'Trạng thái giá', 'Ghi chú kiểm tra', 'Tên nhà cung cấp', 'Bằng chứng liên kết SKU')


class Upload(Input):
    filename: str = Field(min_length=1, max_length=120)
    content_base64: str = Field(min_length=1, max_length=1_500_000)


def public_catalog(db):
    rows = []
    for offset in range(0, 10000, 100):
        page = search(db, offset=offset, limit=100)
        rows.extend(page)
        if len(page) < 100:
            break
    return rows


def as_record(product):
    return dict(zip(HEADERS, (product['sku'], product['barcode'] or '', product['name_vi'] or product['name'],
        product['package'] or '', product['stock_unit'], product['sale_vnd'], '', '', '', '', '', '',
        str(product['id']), product['published_version'], product['expiry_required'],
        product['expiry_policy_confirmed'], 'APPROVED' if product['sale_vnd'] else 'MISSING',
        'Cần chứng từ nhập hàng thật', '', '')))


@router.get('/template')
def template(db: DB, role: Staff):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Chứng từ thật - điền'
    sheet.append(HEADERS)
    for product in public_catalog(db):
        record = as_record(product)
        sheet.append([record[key] for key in HEADERS])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
        sheet.cell(sheet.max_row, 2).number_format = '@'
    sheet.freeze_panes = 'C2'
    sheet.auto_filter.ref = f'A1:T{sheet.max_row}'
    stream = BytesIO()
    workbook.save(stream)
    return Response(stream.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename="retailops-live-receiving.xlsx"'})


def parse_file(filename, raw):
    if filename.lower().endswith('.xlsx'):
        try:
            book = load_workbook(BytesIO(raw), read_only=True, data_only=True)
            try:
                sheet = book['Chứng từ thật - điền'] if 'Chứng từ thật - điền' in book.sheetnames else book.active
                iterator = sheet.iter_rows(values_only=True)
                headers = next(iterator)
                rows = list(islice(iterator, 501))
            finally:
                book.close()
        except Exception:
            raise HTTPException(422, 'Tệp Excel không hợp lệ') from None
    elif filename.lower().endswith('.csv'):
        try:
            reader = csv.reader(StringIO(raw.decode('utf-8-sig')), strict=True)
            headers = next(reader)
            rows = list(islice(reader, 501))
        except (UnicodeError, csv.Error, StopIteration):
            raise HTTPException(422, 'Tệp CSV phải là UTF-8 hợp lệ') from None
    else:
        raise HTTPException(422, 'Chỉ nhận .xlsx hoặc .csv')
    if tuple(headers) != HEADERS or len(rows) > 500 or any(len(row) != len(HEADERS) for row in rows):
        raise HTTPException(422, 'Sai cột hoặc vượt 500 dòng; tải lại mẫu hiện hành')
    return [{key: value for key, value in zip(HEADERS, row)} for row in rows if any(value not in ('', None) for value in row)]


@router.post('/upload')
def upload(body: Upload, db: DB, role: Staff):
    try:
        raw = base64.b64decode(body.content_base64, validate=True)
    except ValueError:
        raise HTTPException(422, 'Nội dung tệp không hợp lệ') from None
    if len(raw) > 1_000_000:
        raise HTTPException(422, 'Tệp vượt 1 MB')
    records = parse_file(body.filename, raw)
    catalog = {row['sku']: row for row in public_catalog(db)}
    result = []
    seen = set()
    for index, record in enumerate(records, 2):
        errors = []
        sku = str(record.get('SKU') or '')
        product = catalog.get(sku)
        if not product or sku in seen:
            errors.append('SKU không có trong catalog LIVE hoặc bị trùng')
        else:
            if str(record.get('Barcode') or '') != (product['barcode'] or ''):
                errors.append('Barcode không khớp; giữ số 0 đầu')
            if str(record.get('Mã sản phẩm') or '') != str(product['id']) or str(record.get('Phiên bản') or '') != str(product['published_version']):
                errors.append('Sản phẩm hoặc phiên bản đã thay đổi; tải mẫu mới')
            if str(record.get('Đơn vị bán/tồn') or '') != product['stock_unit']:
                errors.append('Đơn vị tồn không khớp')
        seen.add(sku)
        result.append({'row': index, 'data': record, 'errors': errors})
    return {'items': result, 'total_catalog': len(catalog)}
