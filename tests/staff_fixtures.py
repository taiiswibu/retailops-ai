"""Explicit employee sessions in isolated test databases; never a runtime bypass."""
from retailops.staff import digest, hash_password

ADMIN_ID = "00000000-0000-0000-0000-000000000001"
MANAGER_ID = "00000000-0000-0000-0000-000000000002"
PASSWORD = "staff-fixture-password"
ADMIN = {"Cookie": "retailops_staff_session=fixture-admin-session", "X-RetailOps-Action": "store"}
MANAGER = {"Cookie": "retailops_staff_session=fixture-manager-session", "X-RetailOps-Action": "store"}
SERVICE = {"Authorization": "Bearer fixture-service"}


def headers(role):
    return {"admin": ADMIN, "manager": MANAGER, "service": SERVICE}.get(role, {})


def seed_staff(db):
    salt = bytes(16)  # Fixed values only for repeatable synthetic fixtures.
    hashed = hash_password(PASSWORD, salt)
    for user_id, role in ((ADMIN_ID, "admin"), (MANAGER_ID, "manager")):
        db.execute("""INSERT INTO auth.users(id,username,display_name,role,password_salt,password_hash)
            VALUES (%s,%s,%s,%s,%s,%s)""", (user_id, role, "TEST " + role, role, salt, hashed))
        db.execute("INSERT INTO auth.sessions(token_hash,user_id,expires_at) VALUES (%s,%s,now()+interval '1 hour')",
                   (digest("fixture-" + role + "-session"), user_id))
