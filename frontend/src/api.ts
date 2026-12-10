export type Coverage = "inside_observed_span" | "partial" | "outside_observed_span"
export type Grain = "day" | "week" | "month"
export type Filters = { start: string; end: string; country: string; stock_code: string }
export const blankFilters: Filters = { start: "", end: "", country: "", stock_code: "" }

export type Snapshot = {
  source_sha256: string
  processed_at: string
  loaded_at: string
  first_seen: string | null
  last_seen: string | null
  mode: "historical"
  currency: "GBP"
}
export type Period = { start: string; end: string; coverage: Coverage }
export type Report<T> = { snapshot: Snapshot; period: Period; country: string | null; stock_code: string | null; data: T }
export type Kpis = {
  lines: number; sale_lines: number; sale_invoices: number; cancellation_invoices: number; observed_days: number
  gross_gbp: string; cancellation_gbp: string; adjustment_gbp: string; net_gbp: string; aov_gbp: string | null
}
export type TrendPoint = Kpis & { bucket: string; coverage: Period }
export type Comparison = {
  current: Kpis; previous: Kpis; previous_period: Period; comparable: boolean
  gross_delta_gbp: string; cancellation_effect_gbp: string; net_delta_gbp: string
  invoice_delta: number; aov_delta_gbp: string | null
}
export type Ranked = Kpis & {
  key: string; kind: "market" | "sku_pattern" | "special_code" | "review_code"; gross_share: string | null
}
export type Page<T> = { items: T[]; next_offset: number | null }
export type CustomerSummary = {
  sale_lines: number; known_sale_lines: number; coverage_ratio: string | null; known_customers: number
  repeat_customers: number; repeat_ratio: string | null; average_invoices: string | null; known_gross_gbp: string
}
export type Segments = {
  summary: CustomerSummary
  as_of: string
  segments: { segment: string; customers: number; avg_recency_days: string; avg_frequency: string;
    gross_gbp: string; avg_r: string; avg_f: string; avg_m: string; action: string }[]
}
export type Quality = {
  raw: number; accepted: number; rejected: Record<string, number>
  missing_customer_accepted: number; missing_description_accepted: number
  rows_by_sheet: Record<string, number>; event_counts: Record<string, number>
  signed_value_gbp_by_kind: Record<string, string>
  reconciliation: "matched" | "mismatch" | "manifest_unavailable"
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

export function queryParams(filters: Record<string, string | number>) {
  return new URLSearchParams(Object.entries(filters).filter(([, value]) => value !== "")
    .map(([name, value]) => [name, String(value)]))
}


export async function request<T>(path: string, signal: AbortSignal, params = new URLSearchParams()): Promise<T> {
  const base = window.location.hash.startsWith('#/admin/history')
    ? '/api/v1/store/staff/historical/' : '/api/v1/'
  const response = await fetch(`${base}${path}?${params.toString()}`, { signal, credentials: "same-origin" })
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event("staff-session-ended"))
    if (response.status === 422) throw new ApiError(422, "Bộ lọc chưa hợp lệ. Kiểm tra mốc ngày và mã đã nhập.")
    throw new ApiError(response.status, "Chưa tải được dữ liệu. Kiểm tra kết nối với API rồi thử lại.")
  }
  return response.json() as Promise<T>
}

export function requestReport<T>(path: string, signal: AbortSignal, filters: Filters,
  extra: Record<string, string | number> = {}) {
  return request<Report<T>>(path, signal, queryParams({ ...filters, ...extra }))
}

export function ensureSnapshot(...reports: Report<unknown>[]) {
  if (reports.some(report => report.snapshot.source_sha256 !== reports[0]?.snapshot.source_sha256)) {
    throw new Error("Snapshot vừa thay đổi. Tải lại để xem cùng một bản dữ liệu.")
  }
}
