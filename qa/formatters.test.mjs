import test from 'node:test';
import assert from 'node:assert/strict';
import {formatMoney, formatDate, formatQuantity, formatStatus, formatBusinessId, formatProductIdentity, formatError} from '../frontend/src/ui/formatters.ts';

test('missing, invalid and zero amounts stay distinct; currencies stay separate', () => {
  for (const value of [null, undefined, '', ' ', 'bad', NaN, Infinity, 9007199254740992]) assert.equal(formatMoney(value), 'Chưa có dữ liệu');
  assert.equal(formatMoney(0), '0\u00a0₫');
  assert.equal(formatMoney('15000'), '15.000\u00a0₫');
  assert.equal(formatMoney('1.25', 'GBP'), '£1.25');
  assert.equal(formatMoney('9007199254740993'), '9.007.199.254.740.993\u00a0₫');
});
test('quantity uses only supplied units and preserves zero', () => {
  assert.equal(formatQuantity('1.25', 'kg'), '1,25 kg');
  assert.equal(formatQuantity('0.0000001'), '0,0000001');
  assert.equal(formatQuantity(0), '0');
  assert.equal(formatQuantity(null, 'chai'), 'Chưa có dữ liệu');
});
test('business timestamps use Vietnam regardless of browser/host timezone', () => {
  assert.equal(formatDate('2026-12-09 03:00:00.123456+00:00'), formatDate('2026-12-09T03:00:00.123Z'));
  assert.equal(formatDate('2026-12-09 03:00:00'), 'Ngày giờ không hợp lệ');
  process.env.TZ = 'Pacific/Honolulu';
  assert.match(formatDate('2026-12-08T18:05:00Z'), /01:05/);
  assert.match(formatDate('2026-12-08T18:05:00Z'), /09\/12\/2026/);
  assert.equal(formatDate('2026-12-09'), '09/12/2026');
  assert.equal(formatDate('2026-02-30'), 'Ngày giờ không hợp lệ');
  assert.equal(formatDate('2026-02-30T12:00:00Z'), 'Ngày giờ không hợp lệ');
  assert.equal(formatDate('invalid'), 'Ngày giờ không hợp lệ');
  assert.equal(formatDate('2026-12-09T10:00:00'), 'Ngày giờ không hợp lệ');
  assert.equal(formatDate(null), 'Chưa có dữ liệu');
});
test('status meaning is scoped; success does not become paid or sent', () => {
  assert.equal(formatStatus('succeeded', 'agent').label, 'Lượt chạy hoàn tất');
  assert.equal(formatStatus('approved', 'workflow').label, 'Đã duyệt');
  assert.equal(formatStatus('sent', 'workflow').label, 'Đã gửi');
  assert.equal(formatStatus('completed', 'order').label, 'Hoàn thành');
  assert.equal(formatStatus('unpaid', 'payment').label, 'Chưa thanh toán');
  assert.equal(formatStatus('failed', 'payment').label, 'Thanh toán thất bại');
  assert.equal(formatStatus('failed', 'agent').label, 'Lượt chạy thất bại');
  assert.equal(formatStatus('mock_sent', 'workflow').label, 'Đã gửi mô phỏng');
  assert.match(formatStatus('future_enum', 'agent').label, /future_enum/);
});
test('colliding ID prefixes cannot become identical display identifiers', () => {
  const first = '12345678-1234-4000-8000-000000000001', second = '12345678-1234-4000-8000-000000000002';
  assert.equal(formatBusinessId(first), first);
  assert.notEqual(formatBusinessId(first), formatBusinessId(second));
  assert.equal(formatProductIdentity({sku: 'SKU-1', barcode: '000123'}), 'SKU SKU-1 · Barcode 000123');
});
test('network errors offer recovery and approved business messages retain their meaning', () => {
  assert.match(formatError(new TypeError('Failed to fetch')), /kết nối/);
  assert.match(formatError('Failed to fetch'), /kết nối/);
  assert.equal(formatError('Phiên bản đã thay đổi.'), 'Phiên bản đã thay đổi.');
});
