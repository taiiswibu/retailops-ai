import asyncio
import csv
from datetime import date, timedelta
from io import StringIO

import pytest

from test_load import database, pytestmark
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_operating_catalog import operating, client
from test_inventory import setup_purchase, approve_po, ROOT
from retailops.store.receipt_import import COLUMNS


def csv_body(po, product_sku, product_barcode, **changes):
    row = dict(zip(COLUMNS, [product_sku, product_barcode, 'pack', '2', '2', '0', 'TEST-CSV-LOT', '',
                    (date.today()+timedelta(days=30)).isoformat(), '10000']))
    row.update(changes)
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerow(row)
    return {'content': out.getvalue(), 'document': 'TEST CSV receipt evidence'}


@pytest.mark.anyio
async def test_receipt_template_blocks_spreadsheet_formula_units(operating):
    async with client() as c:
        pid, po = await setup_purchase(c)
        base = ROOT+f"purchases/{po['id']}/receipt-import/"
        for unit in ('=1+1', '+1+1', '-1+1', '@SUM(1)', 'pack\n=1+1',
                     '＝1+1', '＋1+1', '－1+1', '＠SUM(1)'):
            result = await c.put(ROOT+f'products/{pid}/policy', headers=ADMIN, json={
                'expiry_required':True,'stock_unit':unit,'minimum_stock':3,'evidence':'TEST unsafe spreadsheet unit'})
            assert result.status_code == 422, 'Unsafe text must not reach downloadable CSV cells'
        # Imported/legacy data may bypass the request model; export must fail closed.
        with operating() as db:
            db.execute('UPDATE retail.products SET stock_unit=%s WHERE id=%s', ('=1+1',pid))
        response = await c.get(base+'template',headers=ADMIN)
        assert response.status_code == 409 and '=1+1' not in response.text


@pytest.mark.anyio
async def test_csv_preview_confirm_replay_permissions_and_stale(operating):
    async with client() as c:
        pid, po = await setup_purchase(c)
        po = await approve_po(c, po)
        product = (await c.get('/api/v1/store/staff/products', headers=ADMIN)).json()['items'][0]
        base = ROOT+f"purchases/{po['id']}/receipt-import/"
        body = csv_body(po, product['sku'], product['barcode'])
        assert (await c.post(base+'preview', json=body)).status_code == 401
        assert (await c.post(base+'preview', headers=SERVICE, json=body)).status_code == 403
        assert (await c.get(base+'template', headers=MANAGER)).status_code == 200
        preview = await c.post(base+'preview', headers=ADMIN, json=body)
        assert preview.status_code == 200, preview.text
        assert preview.json()['valid'], preview.text
        assert (await c.get(ROOT+'receipts', headers=ADMIN)).json()['items'] == []
        for change in ({'barcode':'0000000000000'}, {'stock_unit':'thùng'}, {'accepted':'1'},
                       {'received':'1.5'}, {'unit_cost_vnd':'999'}, {'expires_on':''}, {'sku':'UNKNOWN'}):
            bad = await c.post(base+'preview', headers=ADMIN, json=csv_body(po, product['sku'], product['barcode'], **change))
            assert bad.status_code == 200 and not bad.json()['valid'], bad.text
            assert bad.json()['errors'][0]['row'] == 2
        payload = {**body, 'expected_digest': preview.json()['digest']}
        stale = {**payload, 'document':'TEST changed after preview'}
        assert (await c.post(base+'confirm', headers=ADMIN, json=stale)).status_code == 409
        assert (await c.get(ROOT+'receipts', headers=ADMIN)).json()['items'] == []
        a, b = await asyncio.gather(*(c.post(base+'confirm', headers=ADMIN, json=payload) for _ in range(2)))
        assert a.status_code == b.status_code == 201, (a.text,b.text)
        assert a.json()['id'] == b.json()['id']
        assert sorted([a.json()['replayed'], b.json()['replayed']]) == [False, True]
        retry = await c.post(base+'confirm', headers=ADMIN, json={**payload, 'content':body['content'].replace('\r\n','\n')})
        assert retry.status_code == 201 and retry.json()['replayed'], retry.text
        assert len((await c.get(ROOT+'receipts', headers=ADMIN)).json()['items']) == 1
        balance = (await c.get(ROOT+'balances', headers=ADMIN)).json()['items'][0]
        assert balance['on_hand'] == balance['sellable'] == 2
        assert (await c.get(ROOT+'reconciliation', headers=ADMIN)).json() == []
        assert (await c.get(f'/api/v1/store/products/{pid}')).json()['can_order']


@pytest.mark.anyio
async def test_csv_duplicate_and_row_error_blocks_entire_receipt(operating):
    async with client() as c:
        _, po = await setup_purchase(c)
        po = await approve_po(c, po)
        product = (await c.get('/api/v1/store/staff/products', headers=ADMIN)).json()['items'][0]
        base = ROOT+f"purchases/{po['id']}/receipt-import/"
        body = csv_body(po, product['sku'], product['barcode'])
        body['content'] += body['content'].splitlines()[1]+'\n'
        result = (await c.post(base+'preview', headers=ADMIN, json=body)).json()
        assert not result['valid'] and result['errors'][0]['row'] == 3
        response = await c.post(base+'confirm', headers=ADMIN, json={**body,'expected_digest':result['digest']})
        assert response.status_code == 422
        assert (await c.get(ROOT+'receipts', headers=ADMIN)).json()['items'] == []
        assert (await c.get(ROOT+'balances', headers=ADMIN)).json()['items'][0]['on_hand'] == 0
        # A policy edit between preview and confirmation invalidates the artifact.
        body = csv_body(po, product['sku'], product['barcode'])
        result = (await c.post(base+'preview', headers=ADMIN, json=body)).json()
        await c.put(ROOT+f"products/{product['id']}/policy", headers=ADMIN, json={
            'expiry_required':True,'stock_unit':'hộp','minimum_stock':3,'evidence':'TEST changed unit'})
        assert (await c.post(base+'confirm', headers=ADMIN, json={**body,'expected_digest':result['digest']})).status_code == 409


@pytest.mark.anyio
async def test_csv_malformed_and_oversized_inputs_never_write(operating):
    async with client() as c:
        _, po = await setup_purchase(c)
        po = await approve_po(c, po)
        base = ROOT+f"purchases/{po['id']}/receipt-import/"
        for content in ('"unterminated', ','.join(COLUMNS)+'\n', 'wrong,columns\n1,2\n', 'x'*1_000_001):
            r = await c.post(base+'preview', headers=ADMIN, json={'content':content,'document':'TEST malformed CSV'})
            assert r.status_code == 422, r.text
        assert (await c.get(ROOT+'receipts', headers=ADMIN)).json()['items'] == []
