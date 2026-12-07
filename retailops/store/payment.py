"""VNPAY 2.1.0 sandbox adapter. Browser returns never settle an order."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Protocol
from urllib.parse import urlencode, urlparse
from uuid import UUID, uuid4

import requests
from fastapi import HTTPException

VN = timezone(timedelta(hours=7))
PAY_URL = 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html'
QUERY_URL = 'https://sandbox.vnpayment.vn/merchant_webapi/api/transaction'
QUERY_REQUEST = ('RequestId','Version','Command','TmnCode','TxnRef','TransactionDate','CreateDate','IpAddr','OrderInfo')
QUERY_RESPONSE = ('ResponseId','Command','ResponseCode','Message','TmnCode','TxnRef','Amount','BankCode','PayDate','TransactionNo','TransactionType','TransactionStatus','OrderInfo','PromotionCode','PromotionAmount')


class PaymentProvider(Protocol):
    def create_payment(self, order_id: UUID, amount_vnd: int, return_url: str) -> str: ...
    def verify_notification(self, payload: dict) -> dict: ...


class UnavailableProvider:
    def create_payment(self, order_id, amount_vnd, return_url):
        raise HTTPException(503, 'VNPAY Sandbox chưa cấu hình merchant/Return URL/IPN HTTPS')

    def verify_notification(self, payload):
        raise HTTPException(503, 'VNPAY Sandbox chưa cấu hình')


def environment():
    return 'DEMO' if os.getenv('RETAILOPS_DEMO') == '1' else 'LIVE'


def configured_provider():
    if environment() == 'DEMO':
        prefix = 'RETAILOPS_DEMO_VNPAY_'
    elif os.getenv('PGDATABASE', '').startswith('retailops_test_'):
        prefix = 'RETAILOPS_TEST_VNPAY_'
    else:
        # A sandbox receipt must never enter the operational LIVE database.
        return UnavailableProvider()
    values = [os.getenv(prefix + key, '') for key in ('TMN_CODE','HASH_SECRET','RETURN_URL','IPN_URL')]
    if os.getenv(prefix + 'SANDBOX') != '1' or not all(values):
        return UnavailableProvider()
    if any(urlparse(url).scheme != 'https' or not urlparse(url).hostname or urlparse(url).username for url in values[2:]):
        raise HTTPException(503, 'VNPAY cần Return URL/IPN HTTPS đã đăng ký')
    return VnpaySandbox(values[0], values[1], values[2])


class VnpaySandbox:
    def __init__(self, merchant, secret, return_url, *, created_at=None, expires_at=None, ip='127.0.0.1'):
        self.merchant, self.secret, self.return_url = merchant, secret, return_url
        self.created_at = created_at or datetime.now(VN)
        self.expires_at = expires_at or self.created_at + timedelta(minutes=15)
        self.ip = ip

    def sign(self, data):
        return hmac.new(self.secret.encode(), data.encode(), hashlib.sha512).hexdigest()

    def signature(self, payload):
        return self.sign(urlencode(sorted((k, str(v)) for k, v in payload.items()
                         if k.startswith('vnp_') and k not in ('vnp_SecureHash','vnp_SecureHashType') and v != '')))

    def create_payment(self, order_id, amount_vnd, return_url):
        if not 0 < amount_vnd <= 9999999999:
            raise HTTPException(409, 'Tổng tiền ngoài giới hạn VNPAY')
        payload = dict(vnp_Version='2.1.0', vnp_Command='pay', vnp_TmnCode=self.merchant,
                       vnp_Amount=str(amount_vnd * 100), vnp_CurrCode='VND', vnp_TxnRef=UUID(str(order_id)).hex,
                       vnp_OrderInfo='Thanh toan don hang ' + UUID(str(order_id)).hex, vnp_OrderType='other',
                       vnp_Locale='vn', vnp_ReturnUrl=return_url or self.return_url, vnp_IpAddr=self.ip,
                       vnp_CreateDate=self.created_at.astimezone(VN).strftime('%Y%m%d%H%M%S'),
                       vnp_ExpireDate=self.expires_at.astimezone(VN).strftime('%Y%m%d%H%M%S'))
        return PAY_URL + '?' + urlencode(sorted(payload.items())) + '&vnp_SecureHash=' + self.signature(payload)

    def verify_notification(self, payload):
        received = payload.get('vnp_SecureHash', '')
        if not isinstance(received, str) or not hmac.compare_digest(self.signature(payload), received.lower()):
            raise HTTPException(400, 'Sai chữ ký VNPAY')
        if payload.get('vnp_TmnCode') != self.merchant:
            raise HTTPException(400, 'Sai merchant VNPAY')
        return payload

    def query(self, attempt):
        payload = dict(vnp_RequestId=uuid4().hex, vnp_Version='2.1.0', vnp_Command='querydr',
                       vnp_TmnCode=self.merchant, vnp_TxnRef=attempt['id'].hex,
                       vnp_TransactionDate=attempt['created_code'],
                       vnp_CreateDate=datetime.now(VN).strftime('%Y%m%d%H%M%S'),
                       vnp_IpAddr=self.ip, vnp_OrderInfo='Doi soat ' + attempt['id'].hex)
        payload['vnp_SecureHash'] = self.sign('|'.join(payload['vnp_' + k] for k in QUERY_REQUEST))
        try:
            response = requests.post(QUERY_URL, json=payload, timeout=15, allow_redirects=False)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError('Invalid query response')
        except (requests.RequestException, ValueError):
            raise HTTPException(502, 'Không xác định kết quả VNPAY; giữ nguyên trạng thái, thử đối soát lại') from None
        signature = self.sign('|'.join(str(result.get('vnp_' + k, '')) for k in QUERY_RESPONSE))
        if not hmac.compare_digest(signature, str(result.get('vnp_SecureHash', '')).lower()):
            raise HTTPException(502, 'Sai chữ ký phản hồi đối soát VNPAY')
        if result.get('vnp_Command') != 'querydr' or result.get('vnp_TmnCode') != self.merchant or result.get('vnp_TxnRef') != attempt['id'].hex:
            raise HTTPException(502, 'Phản hồi đối soát không khớp giao dịch')
        if result.get('vnp_ResponseCode') != '00':
            raise HTTPException(502, 'VNPAY chưa cung cấp kết quả đối soát hợp lệ')
        return result
