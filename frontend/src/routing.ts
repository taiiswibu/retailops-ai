import { blankFilters, queryParams, type Filters, type Grain } from "./api"

export const pageNames = ["overview", "sales", "products", "customers", "markets", "forecast", "decisions", "quality", "automation"] as const
export type PageName = typeof pageNames[number]
export type Route = { page: PageName; filters: Filters; grain: Grain; offset: number; rank: "sales" | "cancellations" }

function dateParam(value: string | null) {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return ""
  const parsed = new Date(`${value}T00:00:00Z`)
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? value : ""
}

export function readRoute(): Route {
  const [path, query] = window.location.hash.slice(2).split("?")
  const params = new URLSearchParams(query)
  const page = pageNames.find(name => name === path) ?? "overview"
  const grain = params.get("grain")
  const offset = Number(params.get("offset"))
  return {
    page,
    filters: { start: dateParam(params.get("start")), end: dateParam(params.get("end")),
      country: params.get("country") ?? "", stock_code: params.get("stock_code") ?? "" },
    grain: grain === "week" || grain === "month" ? grain : "day",
    offset: Number.isInteger(offset) && offset >= 0 && offset <= 10000 ? offset : 0,
    rank: params.get("rank") === "cancellations" ? "cancellations" : "sales",
  }
}

export function href(page: PageName, filters: Filters = blankFilters,
  extra: Record<string, string | number> = {}) {
  const query = queryParams({ ...filters, ...extra }).toString()
  if (window.location.hash.startsWith('#/admin/history')) return `#/admin/history?view=${page}${query ? `&${query}` : ''}`
  return `#/${page}${query ? `?${query}` : ""}`
}
