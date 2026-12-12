"""Version-bound delivery with a durable, single-use claim."""

import hashlib
import json
import os

import httpx
from fastapi import HTTPException

from retailops.automation.reports import delivery_text


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def destination():
    mode = os.getenv("RETAILOPS_DELIVERY", "mock")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat = os.getenv("TELEGRAM_CHAT_ID", "")
    if mode == "mock":
        return mode, "", "local-test"
    if os.getenv("RETAILOPS_PORTFOLIO_MODE") == "1" and os.getenv("RETAILOPS_PORTFOLIO_TELEGRAM_ENABLED") != "1":
        raise HTTPException(503, "Chưa bật gửi Telegram quản trị portfolio")
    if mode != "telegram" or not token or not chat.isascii() or not chat.isdecimal() or int(chat) <= 0:
        raise HTTPException(503, "Cần cấu hình chat Telegram riêng trước khi duyệt hoặc gửi")
    return mode, token, chat


def audit(connection, report_id, version, actor, action):
    connection.execute(
        "INSERT INTO automation.audit_logs (report_id, version, actor, action) VALUES (%s,%s,%s,%s)",
        (report_id, version, actor, action),
    )


def lock_report(connection, report_id):
    row = connection.execute(
        """
        SELECT r.*, v.content FROM automation.reports r
        JOIN automation.report_versions v ON (v.report_id, v.version) = (r.id, r.version)
        WHERE r.id = %s FOR UPDATE OF r
        """,
        (report_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Không tìm thấy báo cáo")
    return row


def check_approval(connection, row, target):
    approval = connection.execute(
        "SELECT * FROM automation.approvals WHERE report_id = %s AND version = %s",
        (row["id"], row["version"]),
    ).fetchone()
    message = delivery_text(row["content"])
    if (
        not approval or approval["decision"] != "approved"
        or approval["payload_hash"] != digest(message)
        or approval["destination_hash"] != digest(target)
    ):
        raise HTTPException(409, "Nội dung hoặc nơi nhận đã thay đổi. Cần tạo phiên bản và duyệt lại.")
    return message


def send(target, message):
    mode, token, chat = target
    if mode == "mock":
        return "sent", "mock-" + digest(message)[:12], None
    try:
        with httpx.Client(timeout=8, trust_env=False) as client:
            response = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat, "text": message, "link_preview_options": {"is_disabled": True}},
            )
        result = response.json()
        if response.is_success and result.get("ok") is True:
            return "sent", str(result["result"]["message_id"]), None
        if 400 <= response.status_code < 500 and result.get("ok") is False:
            return "failed", None, f"telegram_{response.status_code}"
    except (httpx.RequestError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return "unknown", None, "telegram_outcome_unknown"


def deliver(connection, report_id, actor, version=None):
    target = destination()
    with connection.transaction():
        row = lock_report(connection, report_id)
        if row["state"] != "queued" or (version is not None and row["version"] != version):
            raise HTTPException(409, "Báo cáo không còn trong hàng đợi")
        try:
            message = check_approval(connection, row, target)
        except HTTPException:
            connection.execute(
                """
                UPDATE automation.delivery_outbox
                SET status = 'failed', error_code = 'approval_target_changed', finished_at = clock_timestamp()
                WHERE report_id = %s AND version = %s AND status = 'queued'
                """,
                (report_id, row["version"]),
            )
            connection.execute("UPDATE automation.reports SET state = 'failed' WHERE id = %s", (report_id,))
            audit(connection, report_id, row["version"], actor, "failed")
            return "failed"
        claimed = connection.execute(
            """
            UPDATE automation.delivery_outbox SET status = 'sending', claimed_at = clock_timestamp()
            WHERE report_id = %s AND version = %s AND status = 'queued' AND mode = %s
            RETURNING report_id
            """,
            (report_id, row["version"], target[0]),
        ).fetchone()
        if claimed is None:
            raise HTTPException(409, "Yêu cầu gửi đã được nhận trước đó")
        connection.execute("UPDATE automation.reports SET state = 'sending' WHERE id = %s", (report_id,))
        audit(connection, report_id, row["version"], actor, "sending")
    outcome, message_id, error = send(target, message)
    with connection.transaction():
        lock_report(connection, report_id)
        updated = connection.execute(
            """
            UPDATE automation.delivery_outbox SET status = %s, message_id = %s, error_code = %s,
                finished_at = clock_timestamp()
            WHERE report_id = %s AND version = %s AND status = 'sending' RETURNING report_id
            """,
            (outcome, message_id, error, report_id, row["version"]),
        ).fetchone()
        if updated is None:
            return "unknown"
        connection.execute("UPDATE automation.reports SET state = %s WHERE id = %s", (outcome, report_id))
        audit(connection, report_id, row["version"], actor, outcome)
    return outcome


def expire_claims(connection):
    with connection.transaction():
        rows = connection.execute(
            """
            SELECT r.id, r.version FROM automation.reports r JOIN automation.delivery_outbox o
              ON (r.id, r.version) = (o.report_id, o.version)
            WHERE r.state = 'sending' AND o.claimed_at < clock_timestamp() - interval '2 minutes'
            FOR UPDATE OF r SKIP LOCKED LIMIT 50
            """
        ).fetchall()
        for row in rows:
            connection.execute("UPDATE automation.reports SET state = 'unknown' WHERE id = %s", (row["id"],))
            connection.execute(
                """
                UPDATE automation.delivery_outbox
                SET status = 'unknown', finished_at = clock_timestamp(), error_code = 'stale_claim'
                WHERE report_id = %s AND version = %s
                """,
                (row["id"], row["version"]),
            )
            audit(connection, row["id"], row["version"], "system", "unknown")

def notify_workflow(report_id, version):
    url = os.getenv("RETAILOPS_MASTER_WEBHOOK_URL")
    token = os.getenv("RETAILOPS_SERVICE_TOKEN")
    if not url or not token:
        return "manual"
    try:
        with httpx.Client(timeout=2, trust_env=False) as client:
            response = client.post(url, headers={"Authorization": f"Bearer {token}"},
                                   json={"report_id": str(report_id), "version": version})
            response.raise_for_status()
    except httpx.HTTPError:
        return "unavailable"
    return "accepted"
