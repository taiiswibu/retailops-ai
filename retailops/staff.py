"""Employee sessions and least-privilege service authentication, without shared staff tokens."""
import argparse
import getpass
import os
from hashlib import scrypt
from secrets import compare_digest, token_bytes, token_urlsafe
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import Field, field_validator

from retailops.commerce.auth import DB, Input, digest, rate_limit

COOKIE = "retailops_staff_session" + ("_demo" if os.getenv("RETAILOPS_DEMO") == "1" else "")
COOKIE_PATH = "/api/v1"
SCHEME = "scrypt-131072-8-1"
router = APIRouter(prefix="/api/v1/store/staff", tags=["staff authentication"])


def hash_password(password, salt):
    return scrypt(password.encode(), salt=salt, n=131072, r=8, p=1, maxmem=256 * 1024 * 1024, dklen=64)


class Login(Input):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]{2,63}$")
    password: str = Field(min_length=12, max_length=128, repr=False)

    @field_validator("username", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class NewUser(Login):
    display_name: str = Field(min_length=1, max_length=120)
    role: Literal["admin", "manager"]

    @field_validator("display_name")
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError("Tên không được trống")
        return value.strip()


def browser_write(request: Request):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("X-RetailOps-Action") not in ("store", "sandbox"):
            raise HTTPException(403, "Thiếu xác nhận yêu cầu")
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            raise HTTPException(403, "Yêu cầu khác nguồn bị chặn")


def session_user(request, db):
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        return None
    return db.execute("""SELECT u.id,u.username,u.display_name,u.role FROM auth.sessions s
        JOIN auth.users u ON u.id=s.user_id
        WHERE s.token_hash=%s AND s.expires_at>now() AND u.active""", (digest(token),)).fetchone()


def actor(user):
    return "staff:" + str(user["id"])


def authorize(request, db, roles):
    provided = request.headers.get("Authorization", "")
    service = os.getenv("RETAILOPS_SERVICE_TOKEN", "")
    # A service credential never grants employee permissions, even with a staff cookie.
    if provided:
        if service and compare_digest(provided.encode(), ("Bearer " + service).encode()):
            if "service" in roles:
                return "service"
            raise HTTPException(403, "Service token không có quyền nhân viên")
        raise HTTPException(401, "Đăng nhập bằng tài khoản nhân viên")
    user = session_user(request, db)
    if not user:
        raise HTTPException(401, "Đăng nhập nhân viên để tiếp tục")
    if user["role"] not in roles:
        raise HTTPException(403, "Vai trò không có quyền")
    browser_write(request)
    request.state.staff = user
    return actor(user)


def authorized(*roles):
    def dependency(request: Request, db: DB):
        return authorize(request, db, roles)
    return Depends(dependency)


Staff = Annotated[str, authorized("admin", "manager")]
Admin = Annotated[str, authorized("admin")]


def audit(db, identity, action, subject=None):
    db.execute("INSERT INTO auth.audit(actor,action,subject_id) VALUES (%s,%s,%s)",
               (identity, action, subject))


def create_user(db, body, identity):
    salt = token_bytes(16)
    hashed = hash_password(body.password, salt)
    try:
        with db.transaction():
            user = db.execute("""INSERT INTO auth.users(username,display_name,role,password_salt,password_hash)
                VALUES (%s,%s,%s,%s,%s) RETURNING id,username,display_name,role,active""",
                (body.username, body.display_name, body.role, salt, hashed)).fetchone()
            audit(db, identity, "user_created", user["id"])
            return user
    except UniqueViolation:
        raise HTTPException(409, "Tài khoản đã tồn tại") from None


@router.post("/login")
def login(request: Request, response: Response, db: DB, body: Login):
    browser_write(request)
    peer = request.client.host if request.client else "local"
    rate_limit(db, "staff-peer:" + peer, 12, scope=("auth",))
    rate_limit(db, "staff-user:" + body.username, 6, scope=("auth",))
    user = db.execute("SELECT * FROM auth.users WHERE username=%s", (body.username,)).fetchone()
    computed = hash_password(body.password, user["password_salt"] if user else bytes(16))
    if (not user or not compare_digest(computed, user["password_hash"])
            or not user["active"] or user["password_scheme"] != SCHEME):
        audit(db, "anonymous", "login_failed", user["id"] if user else None)
        raise HTTPException(401, "Tài khoản hoặc mật khẩu không đúng")
    token = token_urlsafe(32)
    with db.transaction():
        db.execute("DELETE FROM auth.sessions WHERE expires_at<=now() OR token_hash=%s",
                   (digest(request.cookies.get(COOKIE, "")),))
        db.execute("INSERT INTO auth.sessions(token_hash,user_id,expires_at) VALUES (%s,%s,now()+interval '8 hours')",
                   (digest(token), user["id"]))
        audit(db, actor(user), "login", user["id"])
    response.set_cookie(COOKIE, token, max_age=28800, httponly=True, samesite="strict",
                        secure=os.getenv("RETAILOPS_COOKIE_SECURE") == "1", path=COOKIE_PATH)
    return {k: user[k] for k in ("id", "username", "display_name", "role")}


@router.get("/session")
def session(request: Request, identity: Staff):
    return request.state.staff


@router.post("/logout", status_code=204)
def logout(request: Request, db: DB):
    browser_write(request)
    with db.transaction():
        user = session_user(request, db)
        db.execute("DELETE FROM auth.sessions WHERE token_hash=%s", (digest(request.cookies.get(COOKIE, "")),))
        if user:
            audit(db, actor(user), "logout", user["id"])
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, samesite="strict",
                           secure=os.getenv("RETAILOPS_COOKIE_SECURE") == "1")
    return response


@router.get("/users")
def users(db: DB, identity: Admin):
    return db.execute("SELECT id,username,display_name,role,active FROM auth.users ORDER BY created_at,id").fetchall()


@router.post("/users", status_code=201)
def add_user(body: NewUser, db: DB, identity: Admin):
    return create_user(db, body, identity)


class Active(Input):
    active: bool = Field(strict=True)


@router.patch("/users/{user_id}")
def set_active(user_id: UUID, body: Active, db: DB, identity: Admin):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(713)")
        user = db.execute("SELECT id,role FROM auth.users WHERE id=%s FOR UPDATE", (user_id,)).fetchone()
        if not user:
            raise HTTPException(404, "Không có tài khoản")
        if not body.active and (identity == actor(user) or (user["role"] == "admin" and
                db.execute("SELECT count(*) AS n FROM auth.users WHERE role='admin' AND active").fetchone()["n"] <= 1)):
            raise HTTPException(409, "Không thể khóa chính mình hoặc Admin cuối cùng")
        db.execute("UPDATE auth.users SET active=%s WHERE id=%s", (body.active, user_id))
        db.execute("DELETE FROM auth.sessions WHERE user_id=%s", (user_id,))
        audit(db, identity, "user_enabled" if body.active else "user_disabled", user_id)
    return {"id": user_id, "active": body.active}


def main():
    parser = argparse.ArgumentParser(description="Tạo Admin đầu tiên; mật khẩu nhập ẩn, không qua tham số.")
    parser.add_argument("username")
    parser.add_argument("--name", default="Quản trị viên")
    args = parser.parse_args()
    password = getpass.getpass("Mật khẩu (12–128 ký tự): ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        parser.error("Hai mật khẩu không khớp")
    from pydantic import ValidationError
    try:
        body = NewUser(username=args.username, display_name=args.name, password=password, role="admin")
    except ValidationError:
        parser.error("Tài khoản cần 3–64 ký tự a-z/0-9/._-, tên 1–120 ký tự, mật khẩu 12–128 ký tự")
    from psycopg.rows import dict_row
    from retailops.load import connect
    with connect() as db:
        db.row_factory = dict_row
        db.execute("SELECT pg_advisory_xact_lock(713)")
        if db.execute("SELECT EXISTS(SELECT 1 FROM auth.users) AS present").fetchone()["present"]:
            parser.error("Đã có nhân viên; dùng tài khoản Admin để tạo tài khoản tiếp theo")
        create_user(db, body, "local-bootstrap")
    print("Đã tạo Admin. Đăng nhập tại /#/admin bằng tài khoản và mật khẩu vừa nhập.")


if __name__ == "__main__":
    main()
