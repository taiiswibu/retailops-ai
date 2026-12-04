"""Narrow workflow endpoints. SQL/Python remain authoritative for published numbers."""

import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from retailops.api import decisions, repository, services
from retailops.api.schemas import CustomerSummary, Filters, Kpis, PageFilters, RankedItem
from retailops.automation import delivery, reports
from retailops.automation.api import Agent, DB, Manager, RunRequest, Service, VersionRequest, database_context, run_agent

router = APIRouter(prefix="/api/v1/automation/master", tags=["automation"])
Execution = Annotated[str, Field(pattern=r"^[0-9]{1,24}$")]
SnapshotId = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Provider = Literal["gemini", "groq"]


def allowed_models():
    allowed = os.getenv("RETAILOPS_N8N_LLM", "off").split(",")
    return {
        name: os.environ[f"{name.upper()}_MODEL"]
        for name in ("gemini", "groq")
        if name in allowed and os.getenv(f"{name.upper()}_MODEL") and os.getenv(f"{name.upper()}_API_KEY")
    }


@router.get("/context")
def context(actor: Service):
    with database_context() as reader:
        scope = services.ReportScope.resolve(reader, Filters())
    return {"snapshot": scope.snapshot.source_sha256, "period": scope.period, "models": allowed_models()}


@router.get("/analysis/{agent}")
def analysis(agent: Agent, connection: DB, actor: Service):
    with database_context() as reader:
        data = (reports.sales_report(reader, Filters()) if agent == "sales"
                else reports.operations_report(connection, agent, reader))
    return {"agent": agent, "data": data, "fingerprint": delivery.digest(data) if agent == "sales" else None}


def tool_data(reader, scope, tool):
    if tool == "kpi":
        return Kpis.model_validate(repository.kpis(reader, scope.parameters())).model_dump(mode="json")
    if tool == "products":
        rows = services.ranking(reader, scope, "stock_code", "gross_gbp")["items"]
        return [RankedItem.model_validate(row).model_dump(mode="json",
                include={"kind", "gross_gbp", "gross_share", "sale_invoices"}) for row in rows]
    if tool == "customers":
        return CustomerSummary.model_validate(repository.customer_summary(reader, scope.parameters())).model_dump(mode="json")
    if tool == "decisions":
        return [{"id": insight.id, "status": insight.status, "priority": insight.priority,
                 "evidence": [fact.model_dump(mode="json", exclude={"label"}) for fact in insight.evidence]}
                for insight in decisions.insights(reader, scope)]
    forecast = decisions.forecast_insight(scope)
    if forecast is None:
        return {"available": False}
    return {"available": True, **forecast.model_dump(mode="json", include={"period", "status", "evidence"})}


@router.get("/tools/{tool}")
def read_tool(tool: Literal["kpi", "products", "customers", "decisions", "forecast"],
              execution_id: Annotated[Execution, Query()], provider: Provider, snapshot: SnapshotId,
              connection: DB, actor: Service):
    key = f"{execution_id}:{provider}"
    with database_context() as reader, connection.transaction():
        scope = services.ReportScope.resolve(reader, PageFilters(limit=3))
        if scope.snapshot.source_sha256 != snapshot:
            raise HTTPException(409, "Snapshot đã thay đổi")
        reserved = connection.execute(
            """
            INSERT INTO automation.master_tool_reads (execution_id, tool, snapshot_id, result)
            VALUES (%s,%s,%s,'{}'::jsonb) ON CONFLICT DO NOTHING RETURNING tool
            """, (key, tool, snapshot),
        ).fetchone()
        if reserved is None:
            raise HTTPException(409, "Công cụ này đã được gọi trong lượt hiện tại")
        result = {"source": "historical", "snapshot": snapshot, "period": scope.period.model_dump(mode="json"),
                  "data": tool_data(reader, scope, tool)}
        connection.execute(
            "UPDATE automation.master_tool_reads SET result = %s WHERE execution_id = %s AND tool = %s",
            (Jsonb({"response_sha256": delivery.digest(result)}), key, tool),
        )
    return result


class SaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: Execution
    snapshot: SnapshotId
    fingerprint: SnapshotId | None = None
    provider: Provider | None = None
    ids: list[Annotated[str, Field(pattern=r"^[a-z_]{1,64}$")]] = Field(default_factory=list, max_length=3)


def prepare_report(document, agent, request, connection):
    if agent in {"sales", "admin"} and document["snapshot"]["source_sha256"] != request.snapshot:
        raise HTTPException(409, "Snapshot đã thay đổi trước khi lưu")
    if agent != "sales":
        return
    if request.fingerprint != delivery.digest(document):
        raise HTTPException(409, "Bằng chứng Sales đã thay đổi trước khi lưu")
    if not request.provider:
        return
    permitted = {item["id"] for item in document["findings"] if item["status"] != "insufficient_data"}
    if not request.ids or len(set(request.ids)) != len(request.ids) or set(request.ids) - permitted:
        raise HTTPException(422, "Agent phải chọn đúng ID bằng chứng")
    evidence = connection.execute(
        "SELECT 1 FROM automation.master_tool_reads WHERE execution_id = %s AND tool = 'decisions' AND snapshot_id = %s AND result ? 'response_sha256'",
        (f"{request.execution_id}:{request.provider}", request.snapshot),
    ).fetchone()
    if not evidence:
        raise HTTPException(422, "Thiếu lượt đọc Decision Center")
    document["narration"] = f"n8n-{request.provider}"
    document["ordered_findings"] = request.ids + [key for key in document["ordered_findings"] if key not in request.ids]


class MasterRunRequest(RunRequest):
    """Include the signed-off evidence inputs in the existing idempotency hash."""
    selection: SaveRequest


@router.post("/reports/{agent}")
def save(agent: Agent, request: SaveRequest, connection: DB, actor: Service):
    if (bool(request.ids) != bool(request.provider) or
        (agent != "sales" and (request.provider or request.fingerprint)) or
        (request.provider and request.provider not in allowed_models())):
        raise HTTPException(422, "Lựa chọn agent không hợp lệ")
    result = run_agent(connection, agent, MasterRunRequest(intent=f"master:{request.execution_id}", selection=request),
                       actor, lambda document: prepare_report(document, agent, request, connection))
    return {"agent": agent, **result}


class WorkflowEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: Execution
    status: Literal["succeeded", "failed", "unknown"]
    outcome: Literal["saved", "bad_quality", "delivery_sent", "delivery_failed", "delivery_unknown", "delivery_blocked"]
    report_id: UUID | None = None


@router.post("/audit")
def audit(event: WorkflowEvent, connection: DB, actor: Service):
    connection.execute(
        """
        INSERT INTO automation.workflow_runs (workflow, execution_id, status, error_code, report_id, finished_at)
        VALUES ('MASTER', %s, %s, %s, %s, clock_timestamp())
        ON CONFLICT (workflow, execution_id) DO NOTHING
        """, (event.execution_id, event.status, event.outcome, event.report_id),
    )
    return {"status": event.status, "outcome": event.outcome}


class DeliveryRequest(VersionRequest):
    report_id: UUID


@router.post("/delivery")
def deliver_report(request: DeliveryRequest, connection: DB, actor: Service):
    delivery.expire_claims(connection)
    report_id = request.report_id
    try:
        status = delivery.deliver(connection, report_id, actor, version=request.version)
    except HTTPException as error:
        if error.status_code not in (404, 409):
            raise
        status = "blocked"
        if error.status_code == 404:
            report_id = None
    return {"status": status, "report_id": report_id, "version": request.version}


@router.post("/reports/{report_id}/dispatch")
def retry_dispatch(report_id: UUID, request: VersionRequest, connection: DB, actor: Manager):
    with connection.transaction():
        row = delivery.lock_report(connection, report_id)
        if row["state"] != "queued" or row["version"] != request.version:
            raise HTTPException(409, "Báo cáo không còn trong hàng đợi")
    return {"dispatch": delivery.notify_workflow(report_id, request.version)}


@router.get("/settings")
def settings(actor: Manager):
    return {"mode": os.getenv("RETAILOPS_DELIVERY", "mock")}
