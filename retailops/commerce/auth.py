import os
import re
from hashlib import pbkdf2_hmac, sha256
from secrets import compare_digest, token_bytes, token_urlsafe
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from retailops.load import connect

COOKIE = "retailops_customer" + ("_demo" if os.getenv("RETAILOPS_DEMO") == "1" else "")
ARCHIVE_AUTH = ("sandbox", COOKIE, "/api/v1/commerce")
STORE_AUTH = ("retail", "retailops_store_session" + ("_demo" if os.getenv("RETAILOPS_DEMO") == "1" else ""), "/api/v1/store")
EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.ASCII)


def database():
    with connect() as connection:
        connection.autocommit = True
        connection.row_factory = dict_row
        connection.execute("SET statement_timeout = '10s'")
        yield connection


DB = Annotated[Connection, Depends(database)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128, repr=False)


def password_hash(password: str, salt: bytes) -> bytes:
    return pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def rate_limit(db, bucket: str, maximum: int, *, scope=ARCHIVE_AUTH):
    schema = scope[0]
    attempts = db.execute(f"""
        INSERT INTO {schema}.rate_limits(bucket, window_start, attempts) VALUES (%s, now(), 1)
        ON CONFLICT (bucket) DO UPDATE SET
            attempts = CASE WHEN rate_limits.window_start < now() - interval '1 minute'
                            THEN 1 ELSE rate_limits.attempts + 1 END,
            window_start = CASE WHEN rate_limits.window_start < now() - interval '1 minute'
                                THEN now() ELSE rate_limits.window_start END
        RETURNING attempts
    """, (bucket,)).fetchone()["attempts"]
    if attempts > maximum:
        raise HTTPException(429, "Thử lại sau một phút", headers={"Retry-After": "60"})


def browser_write(request: Request):
    # A cross-origin browser must preflight this header. The API enables no CORS.
    if request.headers.get("X-RetailOps-Action") != "sandbox":
        raise HTTPException(403, "Thiếu xác nhận yêu cầu")


def digest(token: str) -> bytes:
    return sha256(token.encode()).digest()


def authenticate(request: Request, response: Response, db: DB, body: Credentials, *, register: bool, scope=ARCHIVE_AUTH):
    schema, cookie, path = scope
    email = body.email.strip().lower()
    if not EMAIL.fullmatch(email):
        raise HTTPException(422, "Email không hợp lệ")
    peer = request.client.host if request.client else "local"
    rate_limit(db, f"auth:{peer}", 12, scope=scope)
    db.execute(f"DELETE FROM {schema}.sessions WHERE expires_at <= now()")
    with db.transaction():
        if register:
            salt = token_bytes(16)
            account = db.execute(f"""
                INSERT INTO {schema}.customers(email, password_salt, password_hash)
                VALUES (%s, %s, %s) ON CONFLICT (email) DO NOTHING RETURNING id, email
            """, (email, salt, password_hash(body.password, salt))).fetchone()
            if not account:
                raise HTTPException(409, "Không thể đăng ký email này")
        else:
            account = db.execute(f"""
                SELECT id, email, password_salt, password_hash FROM {schema}.customers WHERE email = %s
            """, (email,)).fetchone()
            computed = password_hash(body.password, account["password_salt"] if account else bytes(16))
            if not account or not compare_digest(account["password_hash"], computed):
                raise HTTPException(401, "Email hoặc mật khẩu không đúng")
        previous = request.cookies.get(cookie)
        if previous:
            db.execute(f"DELETE FROM {schema}.sessions WHERE token_hash = %s", (digest(previous),))
        token = token_urlsafe(32)
        db.execute(f"""
            INSERT INTO {schema}.sessions(token_hash, customer_id, expires_at)
            VALUES (%s, %s, now() + interval '8 hours')
        """, (digest(token), account["id"]))
    response.set_cookie(cookie, token, max_age=28800, httponly=True, samesite="strict",
                        secure=os.getenv("RETAILOPS_COOKIE_SECURE") == "1", path=path)
    return {"id": account["id"], "email": account["email"], "role": "customer"}


def session_account(request: Request, db, scope):
    schema, cookie, _ = scope
    token = request.cookies.get(cookie)
    if not token:
        return None
    return db.execute(f"""
        SELECT c.id, c.email FROM {schema}.sessions s JOIN {schema}.customers c ON c.id = s.customer_id
        WHERE s.token_hash = %s AND s.expires_at > now()
    """, (digest(token),)).fetchone()


def optional_customer(request: Request, db: DB):
    return session_account(request, db, ARCHIVE_AUTH)


def customer(account: Annotated[dict | None, Depends(optional_customer)]):
    if account is None:
        raise HTTPException(401, "Đăng nhập để tiếp tục")
    return account


Customer = Annotated[dict, Depends(customer)]
