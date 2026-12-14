"""Spreadsheet IO never writes stock and preserves barcode identity."""

import base64
import csv
from io import BytesIO
from io import StringIO

import pytest
from openpyxl import load_workbook

from test_load import pytestmark, database
from test_commerce import ADMIN, SERVICE, sandbox
from test_operating_catalog import operating, client
from test_inventory import setup_purchase


ROOT = '/api/v1/store/staff/inventory/bulk/'


@pytest.mark.anyio
async def test_bulk_template_upload_is_read_only_and_rejects_stale_barcode(operating):
    async with client() as api:
        await setup_purchase(api)
        assert (await api.get(ROOT + 'template')).status_code == 401
        assert (await api.get(ROOT + 'template', headers=SERVICE)).status_code == 403
        template = await api.get(ROOT + 'template', headers=ADMIN)
        assert template.status_code == 200
        book = load_workbook(BytesIO(template.content))
        sheet = book.active
        assert sheet.max_row == 2
        barcode = sheet.cell(2, 2).value
        assert sheet.cell(2, 2).number_format == '@'
        assert barcode
        content = BytesIO()
        book.save(content)
        book.close()
        payload = {'filename': 'receipt.xlsx', 'content_base64': base64.b64encode(content.getvalue()).decode()}
        assert (await api.post(ROOT + 'upload', headers=SERVICE, json=payload)).status_code == 403
        good = await api.post(ROOT + 'upload', headers=ADMIN, json=payload)
        assert good.status_code == 200, good.text
        assert good.json()['items'][0]['errors'] == []
        assert good.json()['items'][0]['data']['Barcode'] == barcode
        csv_file = StringIO()
        writer = csv.writer(csv_file)
        writer.writerows(load_workbook(BytesIO(content.getvalue()), read_only=True).active.values)
        csv_result = await api.post(ROOT + 'upload', headers=ADMIN, json={
            'filename': 'receipt.csv', 'content_base64': base64.b64encode(csv_file.getvalue().encode('utf-8-sig')).decode()})
        assert csv_result.status_code == 200
        assert csv_result.json()['items'][0]['data']['Barcode'] == barcode
        book = load_workbook(BytesIO(content.getvalue()))
        book.active.cell(2, 2).value = '0000000000000'
        changed = BytesIO()
        book.save(changed)
        book.close()
        bad = await api.post(ROOT + 'upload', headers=ADMIN, json={
            'filename': 'receipt.xlsx', 'content_base64': base64.b64encode(changed.getvalue()).decode()})
        assert bad.status_code == 200
        assert 'Barcode' in bad.json()['items'][0]['errors'][0]
        with operating() as db:
            assert db.execute('SELECT count(*) FROM retail.purchase_orders').fetchone()[0] == 1
            assert db.execute('SELECT count(*) FROM retail.goods_receipts').fetchone()[0] == 0
