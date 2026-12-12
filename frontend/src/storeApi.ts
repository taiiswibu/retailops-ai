import { useEffect, useState } from "react"
import { formatMoney } from "./ui/formatters"

export type Product = {
  name_vi_origin?: "source" | "editorial_translation" | null;
  quality_warnings?: string[] | null;
  expiry_required: boolean; expiry_policy_confirmed: boolean; stock_unit: string; minimum_stock: number
  id: string; sku: string; barcode: string | null; version: number; current_version: number; published_version: number | null
  name: string; name_vi: string | null; brand: string | null; category: string | null; brand_id: string | null
  category_id: string | null; package: string | null; description: string | null
  image_url: string | null; image_checked_at: string | null
  source_id: string; source: string; source_url: string; source_item_url: string | null
  license: string; observed_at: string; price_observed_on: string | null; reference_url: string | null
  reference_vnd: number | null; sale_vnd: number | null; price_kind?: "portfolio_assumed" | "approved_sourced" | null; available: number; active: boolean; can_order: boolean
}
export type Term = { id: string; name: string; parent_id?: string | null }
export type Facets = { categories: Term[]; brands: Term[] }
export type Result<T> = { items: T[]; has_more: boolean }
export type Account = { id: string; email: string }
export type Order = { id: string; total_vnd: number; status: "reserved" | "cancelled" | "expired" | "confirmed"; created_at?: string; expires_at?: string }
export type Source = { id: string; name: string; url: string; license: string; evidence: string }
export type Quality = { total: number; published: number; names_vi: number; image_urls: number; verified_images: number; reference_prices: number; brands: number; categories: number; packages: number; ready_to_sell: number }

export async function store<T>(path: string, options: RequestInit = {}, _token = ""): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body) headers.set("Content-Type", "application/json")
  if (options.method && options.method !== "GET") headers.set("X-RetailOps-Action", "store")
  const response = await fetch(`/api/v1/store/${path}`, { ...options, headers, credentials: "same-origin" })
  if (!response.ok) {
    if (response.status === 401 && path.startsWith("staff/") && path !== "staff/login") {
      window.dispatchEvent(new Event("staff-session-ended"))
    }
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === "string" ? error.detail : "Không tải được dữ liệu.")
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function useStore<T>(path: string, token = "", revision = 0) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    const signal = new AbortController()
    setState({})
    if (!path) return
    store<T>(path, { signal: signal.signal }, token).then(
      data => { if (!signal.signal.aborted) setState({ data }) },
      error => { if (!signal.signal.aborted) setState({ error: error.message }) },
    )
    return () => signal.abort()
  }, [path, token, revision])
  return state
}

export const vnd = formatMoney
export const label = (item: Product) => item.name_vi || item.name
export const json = (body: unknown, method = "POST"): RequestInit => ({ method, body: JSON.stringify(body) })
