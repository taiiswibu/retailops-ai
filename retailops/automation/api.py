"""Local automation APIs. All consequential actions enforce role and version."""

import os
from contextlib import contextmanager
from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from retailops.api import services
from retailops.api.db import database
from retailops.api.schemas import Filters
from retailops.automation import delivery, providers, reports
from retailops.load import connect

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])
bearer = HTTPBearer(auto_error=False)
Agent = Literal["sales", "admin", "ai-ops"]
WORKFLOWS = {"WF05": "sales", "WF06": "admin", "WF07": "ai-ops"}


def authorized(*roles):
    def role(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        provided = credentials.credentials.encode() if credentials else b""
        for name in ("admin", "manager", "service"):
            token = os.getenv(f"RETAILOPS_{name.upper()}_TOKEN", "").encode()
            if token and compare_digest(token, provided):
                if name in roles:
                    return name
                raise HTTPException(403, "Vai trò không có quyền")
        raise HTTPException(401, "Cần mã truy cập hợp lệ")
    return Depends(role)


def automation_database():
    with connect() as connection:
        connection.autocommit = True
        connection.row_factory = dict_row
        connection.execute("SET statement_timeout = '15s'")
        yield connection


DB = Annotated[psycopg.Connection, Depends(automation_database)]
Manager = Annotated[str, authorized("admin", "manager")]
Service = Annotated[str, authorized("service")]


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9:_-]+$")
    filters: Filters = Field(default_factory=Filters)
    use_llm: bool = False


class VersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(gt=0)


class EditRequest(VersionRequest):
    note: str = Field(max_length=650)
    ordered_findings: list[str] | None = Field(default=None, max_length=10)


class RejectRequest(VersionRequest):
    reason: str = Field(min_length=1, max_length=650)


class WorkflowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str = Field(min_length=1, max_length=96, pattern=r"^[a-zA-Z0-9:_-]+$")
    slot: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    use_llm: bool = False
    trigger_error: bool = False


def run_agent(connection, agent, request, actor, prepare=None):
    request_hash = delivery.digest(request.model_dump(mode="json"))
    run = connection.execute(
        """
        INSERT INTO automation.agent_runs (agent, intent_key, request_hash, status)
        VALUES (%s,%s,%s,'running') ON CONFLICT (agent, intent_key) DO NOTHING RETURNING id
        """,
        (agent, request.intent, request_hash),
    ).fetchone()
    if run is None:
        previous = connection.execute(
            """
            SELECT a.*, r.id AS report_id FROM automation.agent_runs a
            LEFT JOIN automation.reports r ON r.run_id = a.id
            WHERE a.agent = %s AND a.intent_key = %s
            """,
            (agent, request.intent),
        ).fetchone()
        if previous["request_hash"] != request_hash:
            raise HTTPException(409, "Mã yêu cầu đã được dùng với tham số khác")
        return {"id": previous["id"], "status": previous["status"], "report_id": previous["report_id"]}
    run_id = run["id"]
    attempts = []
    try:
        if agent == "sales":
            with database_context() as reader:
                document = reports.sales_report(reader, request.filters)
            if prepare is None:
                attempts = providers.prioritize(document, request.use_llm)
        else:
            with connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                with database_context() as reader:
                    document = reports.operations_report(connection, agent, reader)
        if prepare is not None:
            prepare(document)
        period = document.get("period", {})
        with connection.transaction():
            report = connection.execute(
                """
                INSERT INTO automation.reports (run_id, title, snapshot_id, period_start, period_end)
                VALUES (%s,%s,%s,%s,%s) RETURNING id
                """,
                (run_id, document["title"], document.get("snapshot", {}).get("source_sha256"),
                 period.get("start"), period.get("end")),
            ).fetchone()
            connection.execute(
                "INSERT INTO automation.report_versions (report_id, version, content, author) VALUES (%s,1,%s,%s)",
                (report["id"], Jsonb(document), actor),
            )
            delivery.audit(connection, report["id"], 1, actor, "generated")
            connection.execute(
                """
                UPDATE automation.agent_runs SET status = 'succeeded', finished_at = clock_timestamp(), attempts = %s
                WHERE id = %s
                """,
                (Jsonb(attempts), run_id),
            )
        return {"id": run_id, "status": "succeeded", "report_id": report["id"]}
    except Exception as error:
        connection.execute(
            """
            UPDATE automation.agent_runs SET status = 'failed', finished_at = clock_timestamp(),
              error_code = %s, attempts = %s WHERE id = %s
            """,
            (type(error).__name__, Jsonb(attempts), run_id),
        )
        raise


database_context = contextmanager(database)


@router.get("/agents")
def agents(connection: DB, actor: Manager):
    return connection.execute("SELECT * FROM automation.agents ORDER BY name").fetchall()


@router.post("/agents/{agent}/runs")
def start(agent: Agent, request: RunRequest, connection: DB, actor: Manager):
    return run_agent(connection, agent, request, actor)


@router.get("/runs")
def runs(connection: DB, actor: Manager):
    return connection.execute(
        """
        SELECT a.id, a.agent, a.status, a.started_at, a.finished_at, a.error_code, a.attempts, r.id AS report_id
        FROM automation.agent_runs a LEFT JOIN automation.reports r ON r.run_id = a.id
        ORDER BY a.started_at DESC LIMIT 100
        """
    ).fetchall()


@router.get("/reports")
def report_list(connection: DB, actor: Manager):
    delivery.expire_claims(connection)
    return connection.execute("SELECT * FROM automation.reports ORDER BY created_at DESC LIMIT 100").fetchall()


@router.get("/reports/{report_id}")
def detail(report_id: UUID, connection: DB, actor: Manager):
    delivery.expire_claims(connection)
    with connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        report = delivery.lock_report(connection, report_id)
        report["versions"] = connection.execute(
            """
            SELECT version, content, author, created_at FROM automation.report_versions
            WHERE report_id = %s ORDER BY version DESC
            """, (report_id,),
        ).fetchall()
        report["audit"] = connection.execute(
            "SELECT version, actor, action, at FROM automation.audit_logs WHERE report_id = %s ORDER BY id",
            (report_id,),
        ).fetchall()
        report["decisions"] = connection.execute(
            "SELECT version, actor, decision, reason FROM automation.approvals WHERE report_id = %s ORDER BY version",
            (report_id,),
        ).fetchall()
        report["deliveries"] = connection.execute(
            """
            SELECT version, status, mode, message_id, error_code FROM automation.delivery_outbox
            WHERE report_id = %s ORDER BY version
            """, (report_id,),
        ).fetchall()
    return report


@router.patch("/reports/{report_id}")
def edit(report_id: UUID, request: EditRequest, connection: DB, actor: Manager):
    with connection.transaction():
        row = delivery.lock_report(connection, report_id)
        if row["version"] != request.version or row["state"] not in {
            "draft", "pending", "approved", "rejected", "failed"
        }:
            raise HTTPException(409, "Phiên bản hoặc trạng thái đã thay đổi")
        content = row["content"]
        content["note"] = request.note
        if request.ordered_findings is not None:
            known = set(content.get("ordered_findings", []))
            if set(request.ordered_findings) != known or len(request.ordered_findings) != len(known):
                raise HTTPException(422, "Cần giữ nguyên danh sách bằng chứng khi sắp xếp")
            content["ordered_findings"] = request.ordered_findings
        version = row["version"] + 1
        connection.execute(
            "INSERT INTO automation.report_versions (report_id,version,content,author) VALUES (%s,%s,%s,%s)",
            (report_id, version, Jsonb(content), actor),
        )
        connection.execute("UPDATE automation.reports SET version = %s, state = 'draft' WHERE id = %s",
                           (version, report_id))
        delivery.audit(connection, report_id, version, actor, "edited")
    return {"version": version, "state": "draft"}


@router.post("/reports/{report_id}/{action}")
def transition(report_id: UUID, action: Literal["submit", "approve", "reject", "send"],
               request: VersionRequest | RejectRequest, connection: DB, actor: Manager):
    required, state = {
        "submit": ("draft", "pending"), "approve": ("pending", "approved"),
        "reject": ("pending", "rejected"), "send": ("approved", "queued"),
    }[action]
    if (action == "reject") != isinstance(request, RejectRequest):
        raise HTTPException(422, "Lý do chỉ dùng khi từ chối và là trường bắt buộc")
    with connection.transaction():
        row = delivery.lock_report(connection, report_id)
        if row["version"] != request.version or row["state"] != required:
            raise HTTPException(409, "Phiên bản hoặc trạng thái đã thay đổi")
        if action in {"approve", "reject"}:
            target = delivery.destination() if action == "approve" else None
            message = delivery.delivery_text(row["content"])
            if action == "approve" and len(message.encode("utf-16-le")) // 2 > 4096:
                raise HTTPException(422, "Nội dung vượt giới hạn gửi Telegram")
            connection.execute(
                """
                INSERT INTO automation.approvals
                  (report_id, version, actor, decision, reason, payload_hash, destination_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                """,
                (report_id, request.version, actor, state, getattr(request, "reason", None),
                 delivery.digest(message), delivery.digest(target)),
            )
        if action == "send":
            target = delivery.destination()
            delivery.check_approval(connection, row, target)
            connection.execute(
                """
                INSERT INTO automation.delivery_outbox (report_id, version, status, mode)
                VALUES (%s,%s,'queued',%s)
                """,
                (report_id, request.version, target[0]),
            )
        connection.execute("UPDATE automation.reports SET state = %s WHERE id = %s", (state, report_id))
        delivery.audit(connection, report_id, request.version, actor, state)
    result = {"version": request.version, "state": state}
    if action == "send":
        result["dispatch"] = delivery.notify_workflow(report_id, request.version)
    return result


@router.get("/workflows")
def workflows(connection: DB, actor: Manager):
    return connection.execute("SELECT * FROM automation.workflow_runs ORDER BY started_at DESC LIMIT 100").fetchall()


@router.get("/metrics")
def metrics(connection: DB, actor: Manager):
    return reports.operations_report(connection, "ai-ops")


@router.post("/workflows/{workflow}")
def workflow_run(workflow: Literal["WF04", "WF05", "WF06", "WF07", "WF08", "WF10"],
                 request: WorkflowRequest, connection: DB, actor: Service):
    run = connection.execute(
        """
        INSERT INTO automation.workflow_runs (workflow, execution_id, status) VALUES (%s,%s,'running')
        ON CONFLICT DO NOTHING RETURNING id
        """, (workflow, request.execution_id),
    ).fetchone()
    if run is None:
        return connection.execute(
            "SELECT * FROM automation.workflow_runs WHERE workflow = %s AND execution_id = %s",
            (workflow, request.execution_id),
        ).fetchone()
    status, error, agent_run, report_id = "succeeded", None, None, None
    try:
        if workflow in WORKFLOWS:
            result = run_agent(connection, WORKFLOWS[workflow], RunRequest(
                intent=f"{workflow}:{request.slot or request.execution_id}", use_llm=request.use_llm,
            ), actor)
            agent_run, report_id = result["id"], result["report_id"]
            if result["status"] != "succeeded":
                status, error = "failed", "agent_" + result["status"]
        elif workflow == "WF08":
            delivery.expire_claims(connection)
            queued = connection.execute(
                "SELECT report_id FROM automation.delivery_outbox WHERE status = 'queued' ORDER BY queued_at LIMIT 1"
            ).fetchone()
            if queued:
                report_id = queued["report_id"]
                outcome = delivery.deliver(connection, report_id, actor)
                if outcome != "sent":
                    status, error = outcome, "delivery_" + outcome
        elif workflow == "WF04":
            with database_context() as reader:
                quality = services.quality(reader, services.active_snapshot(reader))
            if quality["reconciliation"] != "matched":
                status, error = "failed", "quality_" + quality["reconciliation"]
        elif request.trigger_error:
            status, error = "failed", "n8n_execution_failed"
        else:
            error = "manual_check"
    except Exception as exc:
        status, error = "failed", type(exc).__name__
    return connection.execute(
        """
        UPDATE automation.workflow_runs SET status = %s, error_code = %s, agent_run_id = %s,
          report_id = %s, finished_at = clock_timestamp() WHERE id = %s RETURNING *
        """,
        (status, error, agent_run, report_id, run["id"]),
    ).fetchone()
