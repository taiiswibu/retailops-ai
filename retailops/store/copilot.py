"""Staff-only fixed task router; existing LIVE agent_runs and host worker."""
import os
import re
import unicodedata
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field
from psycopg.types.json import Jsonb

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff
from retailops.store.quality import Operations
from retailops.store import operating_store

router = APIRouter(prefix="/api/v1/store", tags=["admin copilot"])
TASKS = ("health", "qa", "reporting", "recent")


def route(message):
    q = " ".join("".join(c for c in unicodedata.normalize("NFD", message.casefold())
                         if unicodedata.category(c) != "Mn").replace("đ", "d").split())
    if re.search(r"\b(khong|dung|huy|xoa|sua|deploy|sql|secret|token|password)\b", q):
        return None
    if "telegram" in q or re.search(r"\bgui\b", q):
        return "approval"
    if any(w in q for w in ("kiem thu", "browser qa", "test website")):
        return "qa"
    if any(w in q for w in ("lich su", "gan day", "lan chay")):
        return "recent"
    if any(w in q for w in ("bao cao", "ban hang", "ton kho", "kiem kho", "ai ops")):
        return "reporting"
    if any(w in q for w in ("he thong", "health", "kiem tra n8n", "openclaw")):
        return "health"
    return None


class RequestTask(Input):
    message: str = Field(min_length=1, max_length=240)
    key: UUID


class Key(Input):
    key: UUID


class Step(Input):
    name: str = Field(min_length=1, max_length=100)
    status: Literal["PASS", "FAIL", "BLOCKED", "DONE"]
    detail: str = Field(default="", max_length=180)


class ReportRef(Input):
    agent: Literal["sales", "admin", "ai-ops"]
    report_id: UUID


class Completion(Input):
    status: Literal["succeeded", "failed"]
    steps: list[Step] = Field(min_length=1, max_length=25)
    reports: list[ReportRef] = Field(default_factory=list, max_length=3)
    execution_id: str | None = Field(default=None, pattern=r"^[1-9][0-9]{0,19}$")
    qa_run_id: UUID | None = None


def require_live(db):
    if db.info.dbname != "retailops" or not operating_store() or os.getenv("RETAILOPS_DEMO") == "1":
        raise HTTPException(403, "Admin Copilot chỉ chạy trên LIVE")


def recover(db):
    db.execute("""UPDATE retail.agent_runs SET state='failed',finished_at=now(),
        error='copilot_outcome_unknown',result=result || '{"runner":"expired"}'::jsonb
        WHERE agent='admin-copilot' AND state='running'
          AND started_at < now()-interval '8 minutes'""")


def view(row):
    return {"id": row["id"], "state": row["state"], "started_at": row["started_at"],
            "result": row["result"], "error": row["error"]}


@router.post("/staff/copilot/run")
def run(body: RequestTask, db: DB, role: Staff):
    require_live(db)
    task = route(body.message)
    if task == "approval":
        return {"redirect": "#/admin/approvals"}
    if task is None:
        raise HTTPException(422, "Chọn kiểm tra hệ thống, kiểm thử website, tạo báo cáo hoặc xem lịch sử. Gửi Telegram qua Approval Center.")
    if not os.getenv("RETAILOPS_OPERATIONS_TOKEN"):
        raise HTTPException(503, "Chưa cấu hình worker Operations")
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(724)")
        recover(db)
        old = db.execute("SELECT * FROM retail.agent_runs WHERE request_key=%s", (body.key,)).fetchone()
        if old:
            if old["agent"] != "admin-copilot" or (old["result"] or {}).get("task") != task or (old["result"] or {}).get("actor") != role:
                raise HTTPException(409, "Khóa tác vụ đã được sử dụng")
            return view(old)
        if db.execute("SELECT 1 FROM retail.agent_runs WHERE agent='admin-copilot' AND state='running'").fetchone():
            raise HTTPException(409, "Đang có tác vụ Copilot; xem kết quả trước khi chạy tiếp")
        if db.execute("SELECT count(*) n FROM retail.agent_runs WHERE agent='admin-copilot' AND started_at>now()-interval '1 hour'").fetchone()["n"] >= 12:
            raise HTTPException(429, "Giới hạn 12 tác vụ Copilot/giờ")
        data = {"task": task, "actor": role, "runner": "host_pending", "environment": "LIVE",
                "routing": "fixed_intent", "steps": []}
        row = db.execute("""INSERT INTO retail.agent_runs(agent,state,request_key,result)
            VALUES ('admin-copilot','running',%s,%s) RETURNING *""", (body.key, Jsonb(data))).fetchone()
    return view(row)


@router.get("/staff/copilot/recent")
def recent(db: DB, role: Staff):
    require_live(db)
    recover(db)
    rows = db.execute("""SELECT * FROM retail.agent_runs WHERE agent='admin-copilot'
        AND result->>'actor'=%s ORDER BY started_at DESC LIMIT 10""", (role,)).fetchall()
    return [view(row) for row in rows]


@router.get("/staff/copilot/runs/{run_id}")
def status(run_id: UUID, db: DB, role: Staff):
    require_live(db)
    recover(db)
    row = db.execute("SELECT * FROM retail.agent_runs WHERE id=%s AND agent='admin-copilot' AND result->>'actor'=%s", (run_id, role)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return view(row)


@router.post("/service/operations/copilot-jobs/claim")
def claim(db: DB, auth: Operations):
    require_live(db)
    with db.transaction():
        recover(db)
        row = db.execute("""SELECT id,result FROM retail.agent_runs
            WHERE agent='admin-copilot' AND state='running' AND result->>'runner'='host_pending'
            ORDER BY started_at FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
        if not row:
            return None
        if row["result"].get("task") not in TASKS:
            raise HTTPException(409, "Invalid fixed Copilot task")
        db.execute("""UPDATE retail.agent_runs SET result=result || '{"runner":"host_claimed"}'::jsonb WHERE id=%s""", (row["id"],))
        return {"id": row["id"], "task": row["result"]["task"]}


@router.post("/service/operations/copilot-jobs/{run_id}/complete")
def complete(run_id: UUID, body: Completion, db: DB, auth: Operations):
    require_live(db)
    with db.transaction():
        row = db.execute("SELECT * FROM retail.agent_runs WHERE id=%s AND agent='admin-copilot' FOR UPDATE", (run_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown Copilot run")
        if row["state"] != "running":
            return view(row)
        task = row["result"]["task"]
        if row["result"].get("runner") != "host_claimed":
            raise HTTPException(409, "Claim required")
        if body.reports and task != "reporting":
            raise HTTPException(422, "Unexpected reports")
        if task == "reporting" and body.status == "succeeded":
            if len(body.reports) != 3 or len({r.agent for r in body.reports}) != 3 or not body.execution_id:
                raise HTTPException(422, "Three persisted reports and execution ID required")
            for report in body.reports:
                found = db.execute("""SELECT 1 FROM retail.agent_runs
                    WHERE agent=%s AND state='succeeded' AND result->>'report_id'=%s
                    AND result->>'execution_id'=%s""",
                    (report.agent, str(report.report_id), body.execution_id)).fetchone()
                if not found:
                    raise HTTPException(409, "Reporting checkpoint not found")
        data = {**row["result"], **body.model_dump(mode="json", exclude={"status"}), "runner": "host_completed"}
        updated = db.execute("""UPDATE retail.agent_runs SET state=%s,result=%s,finished_at=now(),
            duration_ms=greatest(0,round(extract(epoch FROM clock_timestamp()-started_at)*1000)::integer),
            error=%s WHERE id=%s RETURNING *""", (body.status, Jsonb(data),
                None if body.status == "succeeded" else "copilot_blocked_or_failed", run_id)).fetchone()
        return view(updated)


@router.post("/service/operations/copilot-reporting")
def reporting(body: Key, db: DB, auth: Operations):
    require_live(db)
    token = os.getenv("RETAILOPS_SERVICE_TOKEN", "")
    if not token:
        raise HTTPException(503, "n8n service credential missing")
    with db.transaction():
        row = db.execute("SELECT state,result FROM retail.agent_runs WHERE id=%s AND agent='admin-copilot' FOR UPDATE", (body.key,)).fetchone()
        if not row or row["state"] != "running" or row["result"].get("task") != "reporting" or row["result"].get("runner") != "host_claimed" or row["result"].get("dispatch"):
            raise HTTPException(409, "Claimed reporting task required; never redispatch unknown outcome")
        db.execute("""UPDATE retail.agent_runs SET result=result || '{"dispatch":"claimed"}'::jsonb WHERE id=%s""", (body.key,))
    try:
        with httpx.Client(timeout=110, trust_env=False, follow_redirects=False) as client:
            response = client.post("http://n8n:5678/webhook/retailops-master-reporting",
                                   headers={"Authorization": "Bearer " + token}, json={})
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get("state") != "draft":
            raise ValueError()
        reports = [ReportRef.model_validate(item).model_dump(mode="json") for item in result["reports"]]
        execution = str(result["execution_id"])
        if len(reports) != 3 or len({item["agent"] for item in reports}) != 3 or not re.fullmatch(r"[1-9][0-9]{0,19}", execution):
            raise ValueError()
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "n8n reporting chưa xác nhận kết quả; kiểm tra execution trước khi chạy lại") from None
    return {"state": "draft", "execution_id": execution, "reports": reports}
