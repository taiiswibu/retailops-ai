from datetime import datetime, timezone

import pytest
from psycopg.rows import dict_row

from retailops.staff import COOKIE, digest
from staff_fixtures import ADMIN, MANAGER, SERVICE, ADMIN_ID, MANAGER_ID, PASSWORD
from test_load import database, pytestmark
from test_commerce import sandbox
from test_operating_catalog import operating, client, ACCOUNT

ROOT = "/api/v1/store/staff/"


async def login(c, username="admin", password=PASSWORD):
    return await c.post(ROOT + "login", json={"username": username, "password": password})


@pytest.mark.anyio
async def test_password_session_rotation_logout_and_expiration(operating):
    async with client() as c:
        assert (await c.get(ROOT + "session")).status_code == 401
        wrong = await login(c, password="wrong-password-value")
        missing = await login(c, username="unknown-user")
        assert wrong.status_code == missing.status_code == 401
        assert wrong.json() == missing.json()
        result = await login(c, username=" ADMIN ")
        assert result.status_code == 200, result.text
        assert result.json()["id"] == ADMIN_ID
        assert set(result.json()) == {"id", "username", "display_name", "role"}
        cookie = result.headers["set-cookie"]
        assert all(part in cookie for part in ("HttpOnly", "SameSite=strict", "Path=/api/v1", "Max-Age=28800"))
        token = c.cookies.get(COOKIE)
        with operating() as db:
            db.row_factory = dict_row
            user = db.execute("SELECT * FROM auth.users WHERE id=%s", (ADMIN_ID,)).fetchone()
            assert user["password_scheme"] == "scrypt-131072-8-1"
            assert len(user["password_hash"]) == 64 and PASSWORD.encode() != user["password_hash"]
            row = db.execute("SELECT * FROM auth.sessions WHERE token_hash=%s", (digest(token),)).fetchone()
            assert row and row["token_hash"] != token.encode()
        assert (await c.get(ROOT + "bi")).status_code == 200
        assert (await login(c)).status_code == 200
        assert c.cookies.get(COOKIE) != token
        assert (await c.get(ROOT + "session", headers={"Cookie": f"{COOKIE}={token}"})).status_code == 401
        current = c.cookies.get(COOKIE)
        assert (await c.post(ROOT + "logout")).status_code == 204
        assert c.cookies.get(COOKIE) is None
        assert (await c.get(ROOT + "session", headers={"Cookie": f"{COOKIE}={current}"})).status_code == 401
        assert (await login(c)).status_code == 200
        with operating() as db:
            db.execute("UPDATE auth.sessions SET expires_at=%s WHERE user_id=%s", (datetime(2000,1,1,tzinfo=timezone.utc), ADMIN_ID))
        assert (await c.get(ROOT + "session")).status_code == 401


@pytest.mark.anyio
async def test_staff_accounts_permissions_identity_audit_and_disable(operating):
    async with client() as admin, client() as manager:
        assert (await login(admin)).status_code == 200
        assert (await login(manager, "manager")).status_code == 200
        body = {"username": "new-manager", "display_name": "TEST Employee", "role": "manager", "password": "separate-employee-password"}
        assert (await manager.get(ROOT + "users")).status_code == 403
        assert (await manager.post(ROOT + "users", json=body)).status_code == 403
        created = await admin.post(ROOT + "users", json=body)
        assert created.status_code == 201, created.text
        assert "password_hash" not in created.json()
        assert (await admin.post(ROOT + "users", json=body)).status_code == 409
        assert (await manager.post(ROOT + "brands", json={"name": "TEST employee brand"})).status_code == 201
        with operating() as db:
            db.row_factory = dict_row
            row = db.execute("SELECT actor FROM retail.catalog_audit WHERE action='brand_create'").fetchone()
            assert row and row["actor"] == "staff:" + MANAGER_ID
            row = db.execute("SELECT actor FROM auth.audit WHERE action='user_created'").fetchone()
            assert row["actor"] == "staff:" + ADMIN_ID
        assert (await admin.patch(ROOT + "users/" + ADMIN_ID, json={"active": False})).status_code == 409
        assert (await admin.patch(ROOT + "users/" + MANAGER_ID, json={"active": False})).status_code == 200
        assert (await manager.get(ROOT + "bi")).status_code == 401
        assert (await login(manager, "manager")).status_code == 401
        assert (await admin.patch(ROOT + "users/" + MANAGER_ID, json={"active": True})).status_code == 200
        assert (await manager.get(ROOT + "bi")).status_code == 401


@pytest.mark.anyio
async def test_common_tokens_customer_and_service_cannot_bypass_staff(operating):
    async with client() as c:
        for token, code in (("fixture-admin", 401), ("fixture-manager", 401), ("fixture-service", 403)):
            for path in ("session", "bi", "inventory/suppliers", "users", "agents"):
                result = await c.get(ROOT + path, headers={"Authorization": "Bearer " + token})
                assert result.status_code == code, (path, result.text)
        assert (await c.post("/api/v1/store/register", json=ACCOUNT)).status_code == 201
        assert (await c.get(ROOT + "session")).status_code == 401
        assert (await c.get(ROOT + "bi", headers=SERVICE)).status_code == 403
        assert (await c.post("/api/v1/store/service/inventory/expire", headers=ADMIN)).status_code == 403
        assert (await c.get(ROOT + "bi", headers=MANAGER)).status_code == 200


@pytest.mark.anyio
async def test_csrf_rate_limit_and_validation(operating, monkeypatch):
    monkeypatch.setenv("RETAILOPS_COOKIE_SECURE", "1")
    async with client() as c:
        assert (await c.post(ROOT + "login", headers={"X-RetailOps-Action": ""}, json={"username":"admin","password":PASSWORD})).status_code == 403
        assert (await c.post(ROOT + "login", headers={"Sec-Fetch-Site": "cross-site"}, json={"username":"admin","password":PASSWORD})).status_code == 403
        bad = await c.post(ROOT + "login", json={"username":"admin","password":"short-secret"[:-1],"token":"invalid"})
        assert bad.status_code == 422 and "short-secret" not in bad.text
        good = await login(c)
        assert "Secure" in good.headers["set-cookie"]
        for _ in range(5):
            assert (await login(c, password="incorrect-password")).status_code == 401
        limited = await login(c)
        assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
        assert (await c.post(ROOT + "users", headers={**ADMIN, "X-RetailOps-Action":""}, json={})).status_code == 403


def test_bootstrap_only_once_without_password_in_output(database, monkeypatch, capsys):
    from retailops.staff import main
    with database() as db:
        monkeypatch.setenv("PGDATABASE", db.info.dbname)
    monkeypatch.setattr("sys.argv", ["staff", "first-admin"])
    monkeypatch.setattr("getpass.getpass", lambda prompt: "first-admin-password")
    main()
    output = capsys.readouterr()
    assert "first-admin-password" not in output.out + output.err
    with database() as db:
        assert db.execute("SELECT username,role FROM auth.users").fetchall() == [("first-admin", "admin")]
    with pytest.raises(SystemExit):
        main()
    with database() as db:
        assert db.execute("SELECT count(*) FROM auth.users").fetchone()[0] == 1
