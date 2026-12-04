import type { Filters, Period } from "./api"
import { requestReport } from "./api"
import { Empty, LinkButton, Panel, Remote, ReportMeta } from "./components"
import { decimal, money, percent, periodText } from "./format"
import { href, type PageName, type Route } from "./routing"

type Evidence = { label: string; value: number | string | null; unit: "GBP" | "count" | "ratio" | "score" }
type Insight = {
  id: string; title: string; period: Period; priority: "high" | "medium" | "info"
  status: "review" | "observed" | "insufficient_data"; owner: string; evidence: Evidence[]
  action: string; limitation: string
  drilldown: Partial<Record<keyof Filters, string | null>> & {
    page: PageName; rank: "sales" | "cancellations" | null
  }
}

const priorities = { high: "Ưu tiên cao", medium: "Cần xem xét", info: "Tham khảo" }
const statusLabels = { review: "Đề xuất điều tra", observed: "Đã ghi nhận", insufficient_data: "Thiếu dữ liệu" }

function formatEvidence({ value, unit }: Evidence) {
  if (value === null) return "Chưa đủ"
  if (unit === "GBP") return money(value)
  if (unit === "ratio") return percent(value)
  return decimal(String(value))
}

export function DecisionsPage({ route }: { route: Route }) {
  const load = (signal: AbortSignal) => requestReport<Insight[]>("decisions", signal, route.filters)
  return <Remote load={load}>{report => <>
    <ReportMeta report={report} />
    {report.data.length === 0 ? <Empty /> : <div className="decision-grid">{report.data.map(insight => {
      const { drilldown } = insight
      const target = href(drilldown.page, {
        start: drilldown.start ?? "", end: drilldown.end ?? "", country: drilldown.country ?? "",
        stock_code: drilldown.stock_code ?? "",
      }, drilldown.rank ? { rank: drilldown.rank } : {})
      return <Panel key={insight.id} title={insight.title} subtitle={`${periodText(insight.period)} · ${insight.owner}`}
        action={<span className={`tag ${insight.priority === "info" ? "tag-muted" : "tag-amber"}`}>
          {priorities[insight.priority]}</span>}>
        <div className="panel-body">
          <p className="muted">{statusLabels[insight.status]}</p>
          <dl className="stat-list">{insight.evidence.map(item => <div key={item.label}>
            <dt>{item.label}</dt><dd>{formatEvidence(item)}</dd>
          </div>)}</dl>
          <p><strong>Việc tiếp theo</strong> {insight.action}</p>
          <p className="muted">{insight.limitation}</p>
          <LinkButton href={target}>Mở số liệu chi tiết</LinkButton>
        </div>
      </Panel>
    })}</div>}
  </>}</Remote>
}
