"""Provider boundary: no merchant secrets, signing or success callback in this milestone."""
from typing import Protocol
from uuid import UUID
from fastapi import HTTPException


class PaymentProvider(Protocol):
    def create_payment(self, order_id: UUID, amount_vnd: int, return_url: str) -> str: ...
    def verify_notification(self, payload: dict) -> dict: ...


class UnavailableProvider:
    def create_payment(self, order_id, amount_vnd, return_url):
        raise HTTPException(503, 'VNPAY Sandbox chưa cấu hình; chưa thu tiền trực tuyến')

    def verify_notification(self, payload):
        raise HTTPException(503, 'Chưa hỗ trợ callback thanh toán')
