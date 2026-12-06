export type Product = {
  sku: string; description: string; price_gbp: string; source_sha256: string
  source_sheet: string; source_row: number; observed_on: string
  barcode?: string; brand?: string; category?: string; package?: string; unit?: string
  original_name?: string; name_vi?: string; product_description?: string; image_url?: string
  source_name?: string; source_url?: string; price_amount?: string; original_amount?: string
  price_observed_on?: string; price_source_url?: string; orderable?: boolean
}
export type CatalogMode = { mode: "open_data" | "uci"; currency: "VND" | "GBP"; release: string | null
  categories: string[] | null; brands: string[] | null }
export type PriceObservation = { source_price_id: number; amount: string; observed_on: string; source_url: string }
export type Account = { id: string; email: string; role: "customer" }
export type OrderStatus = "pending" | "confirmed" | "processing" | "completed" | "cancelled"
export const statusLabel: Record<OrderStatus, string> = {
  pending: "Chờ xác nhận", confirmed: "Đã xác nhận", processing: "Đang xử lý",
  completed: "Hoàn thành", cancelled: "Đã hủy",
}
export type Order = { id: string; status: OrderStatus; total_gbp: string; total_vnd?: string; currency?: "VND" | "GBP"; created_at: string; email?: string }
export type OrderDetail = Order & {
  items: { sku: string; description: string; price_gbp: string; quantity: number; subtotal_gbp: string; price_vnd?: string; subtotal_vnd?: string }[]
  events: { id: string; event_type: string; previous_status?: OrderStatus; status: OrderStatus
    created_at: string; actor?: string; processed_at?: string; attempts?: number; last_error?: string }[]
  allowed_transitions: OrderStatus[]
}
export type Ticket = { id: string; email?: string; message: string; created_at: string; resolved_at: string | null }
export type Document = { id: string; version: number; title: string; content: string; source: string; chunk_id: string }
export type Answer = {
  status: "answered" | "needs_support" | "sign_in"; text: string; mode: "local"
  citations: { id: string; title: string; source: string; version?: number; chunk_id?: string; href?: string }[]
}

export class CommerceError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

export async function commerce<T>(path: string, options: RequestInit = {}, _token = ""): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body) headers.set("Content-Type", "application/json")
  if (options.method && options.method !== "GET") headers.set("X-RetailOps-Action", "sandbox")
  const response = await fetch(`/api/v1/commerce/${path}`, { ...options, headers })
  if (!response.ok) {
    if (response.status === 401 && path.startsWith("staff/")) window.dispatchEvent(new Event("staff-session-ended"))
    const payload = await response.json().catch(() => null)
    throw new CommerceError(response.status, typeof payload?.detail === "string" ? payload.detail : "Yêu cầu chưa hoàn tất.")
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function json(method: string, body: unknown): RequestInit {
  return { method, body: JSON.stringify(body) }
}

export function gbp(value: string | number) {
  return new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" }).format(Number(value))
}

export function money(value: string | number, currency: "GBP" | "VND") {
  return currency === "GBP" ? gbp(value) : new Intl.NumberFormat("vi-VN", { style: "currency", currency }).format(Number(value))
}

export function orderAmount(order: Order) {
  return order.total_vnd ? money(order.total_vnd, "VND") : gbp(order.total_gbp)
}

export function productAmount(product: Product) {
  if (!product.barcode) return gbp(product.price_gbp)
  return product.price_amount ? money(product.price_amount, "VND") : "Chưa có giá VND"
}

export function dateTime(value: string) {
  return new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" }).format(new Date(value))
}
