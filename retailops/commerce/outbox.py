"""Lease and retry committed sandbox events. Webhook acknowledgement is durable in PostgreSQL."""
import asyncio
import logging
import os

import httpx
import psycopg
from fastapi import HTTPException

from retailops.commerce.auth import database

ATTEMPT_LIMIT = 6
logger = logging.getLogger(__name__)


def accept(db, event_id):
    with db.transaction():
        event = db.execute("""
            SELECT e.id, e.order_id, e.event_type, e.status, e.processed_at, o.status AS current_status
            FROM sandbox.order_events e JOIN sandbox.orders o ON o.id = e.order_id
            WHERE e.id = %s FOR UPDATE OF e
        """, (event_id,)).fetchone()
        if not event:
            raise HTTPException(404, "Không tìm thấy sự kiện")
        duplicate = event["processed_at"] is not None
        if not duplicate:
            db.execute("UPDATE sandbox.order_events SET processed_at = now() WHERE id = %s", (event_id,))
            db.execute("UPDATE sandbox.order_outbox SET last_error = NULL WHERE event_id = %s", (event_id,))
        return {"event_id": event_id, "order_id": event["order_id"], "duplicate": duplicate,
                "event_type": event["event_type"], "event_status": event["status"],
                "current_status": event["current_status"]}


def dispatch_once(db, client, url, service_token):
    jobs = db.execute("""
        WITH due AS (
            SELECT b.event_id FROM sandbox.order_outbox b JOIN sandbox.order_events e ON e.id = b.event_id
            WHERE b.next_attempt_at <= now() AND b.attempts < %s AND e.processed_at IS NULL
            ORDER BY b.next_attempt_at, b.event_id LIMIT 8 FOR UPDATE OF b SKIP LOCKED
        )
        UPDATE sandbox.order_outbox b
        SET attempts = attempts + 1,
            next_attempt_at = now() + make_interval(secs => greatest(60, 10 * (2 ^ b.attempts)::integer))
        FROM due WHERE b.event_id = due.event_id RETURNING b.event_id
    """, (ATTEMPT_LIMIT,)).fetchall()
    for job in jobs:
        event_id = job["event_id"]
        try:
            response = client.post(url, headers={"Authorization": f"Bearer {service_token}"},
                                   json={"event_id": str(event_id)})
            error = "missing_ack" if response.is_success else f"http_{response.status_code}"
        except httpx.RequestError:
            error = "transport"
        db.execute("""
            UPDATE sandbox.order_outbox b SET last_error = %s
            WHERE b.event_id = %s AND NOT EXISTS (
                SELECT 1 FROM sandbox.order_events e WHERE e.id = b.event_id AND e.processed_at IS NOT NULL
            )
        """, (error, event_id))
    return len(jobs)


def dispatch():
    url = os.getenv("RETAILOPS_ORDER_WEBHOOK_URL")
    token = os.getenv("RETAILOPS_SERVICE_TOKEN")
    if not url or not token:
        return
    session = database()
    db = next(session)
    try:
        with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
            dispatch_once(db, client, url, token)
    finally:
        session.close()


async def run_worker(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(dispatch)
        except psycopg.Error as error:
            logger.warning("Sandbox outbox unavailable (%s)", error.sqlstate or type(error).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            pass
