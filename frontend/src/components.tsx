import { AlertTriangle, ArrowUpRight, CalendarDays, Database, RefreshCw } from "lucide-react"
import { useEffect, useState, type ReactNode } from "react"
import type { Kpis, Report } from "./api"
import { count, coverageText, money, periodText } from "./format"

export function Panel({ title, subtitle, action, children }: { title: string; subtitle?: string; action?: ReactNode;
  children: ReactNode }) {
  return <section className="panel">
    <header className="panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>
    {children}
  </section>
}

export function Metric({ label, value, note, emphasis = false }: { label: string; value: string; note: string;
  emphasis?: boolean }) {
  return <div className={`metric${emphasis ? " metric-main" : ""}`}>
    <div className="metric-label">{label}</div><strong>{value}</strong><small>{note}</small>
  </div>
}

export function Metrics({ kpis }: { kpis: Kpis }) {
  return <div className="metrics-grid">
    <Metric label="Ròng tạm tính" value={money(kpis.net_gbp)} note="Sale gộp trừ giá trị hủy" emphasis />
    <Metric label="Sale gộp" value={money(kpis.gross_gbp)} note="Tổng giá trị dòng sale" />
    <Metric label="Giá trị hủy" value={money(kpis.cancellation_gbp)} note="Dùng để ưu tiên điều tra" />
    <Metric label="Hóa đơn sale" value={count(kpis.sale_invoices)} note="Đếm mã hóa đơn phân biệt" />
    <Metric label="Giá trị bình quân" value={money(kpis.aov_gbp)} note="Sale gộp trên hóa đơn sale" />
  </div>
}

export function ReportMeta({ report }: { report: Report<unknown> }) {
  const { period, snapshot } = report
  return <div className="report-meta">
    <span><CalendarDays size={15} />{periodText(period)}</span>
    <span className={period.coverage === "inside_observed_span" ? "tag tag-green" : "tag tag-amber"}>
      {coverageText[period.coverage]}</span>
    <span title={snapshot.source_sha256}><Database size={15} />Snapshot {snapshot.source_sha256.slice(0, 10)}</span>
  </div>
}

export function Empty({ children = "Không có bản ghi khớp bộ lọc. Thử chọn kỳ hoặc phạm vi khác." }: {
  children?: ReactNode
}) {
  return <div className="message empty"><Database size={22} /><p>{children}</p></div>
}

export function LinkButton({ href, children }: { href: string; children: ReactNode }) {
  return <a className="button button-link" href={href}>{children}<ArrowUpRight size={15} /></a>
}

export function Remote<T>({ load, children }: { load: (signal: AbortSignal) => Promise<T>;
  children: (value: T) => ReactNode }) {
  const [retry, setRetry] = useState(0)
  const [result, setResult] = useState<{ value: T } | { error: string } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then(
      value => { if (!controller.signal.aborted) setResult({ value }) },
      error => {
        if (!controller.signal.aborted) setResult({ error: error instanceof Error ? error.message : "Lỗi tải dữ liệu." })
      },
    )
    return () => controller.abort()
  }, [load, retry])

  if (!result) return <div className="loading-panel" role="status">
    <div className="loading-bars" aria-hidden="true"><i /><i /><i /></div><span>Đang tải dữ liệu…</span>
  </div>
  if ("error" in result) return <div className="message error" role="alert">
    <AlertTriangle size={24} /><p>{result.error}</p>
    <button className="button secondary" onClick={() => { setResult(null); setRetry(retry + 1) }}>
      <RefreshCw size={15} />Thử lại
    </button>
  </div>
  return children(result.value)
}
