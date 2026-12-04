"""Build evidence with the same historical rules as the BI portal."""

from retailops.api import decisions, services
from retailops.api.schemas import Comparison, DataQuality, Filters, Insight, PageFilters, RankedItem


def sales_report(connection, filters: Filters):
    scope = services.ReportScope.resolve(connection, PageFilters(**filters.model_dump(), limit=1))
    comparison = Comparison.model_validate(services.comparison(connection, scope))
    findings = [
        Insight.model_validate(insight).model_dump(mode="json")
        for insight in decisions.insights(connection, scope)
    ]
    leaders = {}
    for key, group, order in (
        ("product", "stock_code", "gross_gbp"),
        ("market", "country", "market"),
    ):
        rows = services.ranking(connection, scope, group, order)["items"]
        leaders[key] = RankedItem.model_validate(rows[0]).model_dump(mode="json") if rows else None
    return {
        "title": "Báo cáo Sales lịch sử",
        "source": "historical",
        "snapshot": scope.snapshot.model_dump(mode="json"),
        "period": scope.period.model_dump(mode="json"),
        "filters": filters.model_dump(mode="json"),
        "comparison": comparison.model_dump(mode="json"),
        "leaders": leaders,
        "findings": findings,
        "ordered_findings": [row["id"] for row in findings],
        "narration": "local-template",
        "note": "",
        "limitations": [
            "Nguồn UCI lịch sử. Giá trị ròng là số tạm tính từ giao dịch quan sát.",
            "Dữ liệu thiếu giá vốn, tồn kho và nguyên nhân hủy. Kỳ thiếu độ phủ cần xem riêng.",
        ],
    }


def operations_report(connection, agent, reader=None):
    if agent == "admin":
        snapshot = services.active_snapshot(reader)
        quality = services.quality(reader, snapshot)
        counters = connection.execute(
            """
            SELECT
              (SELECT count(*) FROM automation.reports WHERE state = 'pending') AS pending,
              (SELECT count(*) FROM automation.workflow_runs WHERE status = 'failed') AS workflows_failed,
              (SELECT count(*) FROM automation.agent_runs WHERE status = 'failed') AS jobs_failed,
              (SELECT count(*) FROM automation.delivery_outbox WHERE status = 'unknown') AS deliveries_unknown
            """
        ).fetchone()
        return {
            "title": "Báo cáo vận hành",
            "source": "local",
            "snapshot": snapshot.model_dump(mode="json"),
            "database": "reachable",
            "quality": DataQuality.model_validate(quality).model_dump(mode="json"),
            "metrics": counters,
            "action": "Kiểm tra lượt lỗi và xác minh gửi chưa rõ kết quả trước khi gửi tiếp.",
            "owner": "Operations Manager",
            "priority": "high" if counters["deliveries_unknown"] or quality["reconciliation"] == "mismatch" else "normal",
            "limitations": ["Chỉ tổng hợp log của hệ thống local và snapshot đang hoạt động."],
        }
    counters = connection.execute(
        """
        SELECT count(*) FILTER (WHERE status = 'succeeded') AS succeeded,
               count(*) FILTER (WHERE status = 'failed') AS failed,
               round(avg(extract(epoch FROM finished_at - started_at) * 1000))::int AS avg_ms
        FROM automation.agent_runs
        """
    ).fetchone()
    attempts = connection.execute(
        """
        SELECT attempt->>'provider' AS provider, attempt->>'model' AS model,
               count(*) AS calls, sum((attempt->>'input_tokens')::int) AS input_tokens,
               sum((attempt->>'output_tokens')::int) AS output_tokens,
               count(*) FILTER (WHERE attempt->>'outcome' = 'schema') AS schema_errors,
               round(avg((attempt->>'latency_ms')::int))::int AS avg_ms
        FROM automation.agent_runs CROSS JOIN LATERAL jsonb_array_elements(attempts) AS attempt
        GROUP BY 1, 2 ORDER BY 1, 2
        """
    ).fetchall()
    return {
        "title": "Báo cáo AI Ops",
        "source": "local",
        "metrics": counters,
        "providers": attempts,
        "action": "Đối chiếu lỗi, độ trễ và lượt sửa báo cáo trước khi cân nhắc đổi cấu hình.",
        "owner": "AI Engineer",
        "priority": "high" if counters["failed"] else "normal",
        "limitations": ["Chi phí chưa xác minh. Token null khi nguồn không trả số liệu."],
    }


def delivery_text(content):
    lines = [content["title"]]
    if content["source"] == "historical":
        period = content["period"]
        current = content["comparison"]["current"]
        lines.append(f"UCI lịch sử {period['start']}–{period['end']} (cuối kỳ loại, {period['coverage']})")
        lines.append(f"Snapshot {content['snapshot']['source_sha256']}")
        if current["lines"]:
            lines.extend([
                f"Sale {current['gross_gbp']} GBP | Hủy {current['cancellation_gbp']} GBP",
                f"Ròng tạm tính {current['net_gbp']} GBP | Hóa đơn sale {current['sale_invoices']}",
                f"AOV {current['aov_gbp']} GBP" if current["aov_gbp"] is not None else "AOV chưa đủ mẫu",
            ])
        else:
            lines.append("Không có dòng giao dịch trong bộ lọc.")
        if content["comparison"]["comparable"]:
            lines.append(f"Chênh ròng so với kỳ trước {content['comparison']['net_delta_gbp']} GBP")
        else:
            lines.append("Kỳ đối chiếu chưa đủ điều kiện so sánh.")
        findings = {row["id"]: row for row in content["findings"]}
        for key in content["ordered_findings"][:3]:
            row = findings[key]
            lines.append(f"{row['priority']} · {row['owner']} · {row['action']}")
    else:
        lines.extend(f"{key}: {value}" for key, value in content["metrics"].items())
        lines.append(f"{content['priority']} · {content['owner']} · {content['action']}")
    lines.extend(content["limitations"])
    if content.get("note"):
        lines.append(f"Ghi chú quản lý: {content['note']}")
    return "\n".join(lines)
