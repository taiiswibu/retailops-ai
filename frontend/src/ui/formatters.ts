// Display only. Transactions and currency arithmetic remain on the server.
export type Numeric = string | number | null | undefined
export const missingText = "Chưa có dữ liệu"
const amounts = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 20 })
const currencies = {
  VND: new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND" }),
  GBP: new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" }),
}

function validNumber(value: Numeric): value is string | number {
  return value !== null && value !== undefined && String(value).trim() !== "" &&
    /^[-+]?\d+(\.\d+)?$/.test(String(value)) && Number.isFinite(Number(value)) &&
    (typeof value !== "number" || Math.abs(value) <= Number.MAX_SAFE_INTEGER)
}

export function formatMoney(value: Numeric, currency: "VND" | "GBP" = "VND") {
  if (!validNumber(value)) return missingText
  // Intl accepts decimal strings without first losing precision through Number().
  return currencies[currency].format(value as unknown as number)
}

export function formatQuantity(value: Numeric, unit?: string | null) {
  if (!validNumber(value)) return missingText
  const quantity = amounts.format(value as unknown as number)
  return unit?.trim() ? `${quantity} ${unit.trim()}` : quantity
}

const day = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", timeZone: "Asia/Ho_Chi_Minh",
})
const timestamp = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  hourCycle: "h23", timeZone: "Asia/Ho_Chi_Minh",
})

export function formatDate(value?: string | null, includeTime = true) {
  if (!value) return missingText
  // Python/psycopg serializes aware datetime with a space; retain its explicit offset.
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?[+-]\d{2}:\d{2}$/.test(value)) value = value.replace(' ', 'T')
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value)
  // A timestamp without an offset is ambiguous; never infer the browser timezone.
  if (!dateOnly && !/T\d{2}:\d{2}.*(?:Z|[+-]\d{2}:\d{2})$/i.test(value)) return "Ngày giờ không hợp lệ"
  const calendar = new Date(`${value.slice(0, 10)}T00:00:00Z`)
  if (Number.isNaN(calendar.getTime()) || calendar.toISOString().slice(0, 10) !== value.slice(0, 10)) return "Ngày giờ không hợp lệ"
  const parsed = new Date(dateOnly ? `${value}T00:00:00Z` : value)
  if (Number.isNaN(parsed.getTime()) || (dateOnly && parsed.toISOString().slice(0, 10) !== value)) return "Ngày giờ không hợp lệ"
  return (dateOnly || !includeTime ? day : timestamp).format(parsed)
}

export type StatusDomain = "order" | "payment" | "shipping" | "agent" | "workflow" | "catalog"
export type Tone = "neutral" | "info" | "success" | "warning" | "danger"
type Status = { label: string; tone: Tone }
const statuses: Record<StatusDomain, Record<string, [string, Tone]>> = {
  order: {
    held: ["Đang giữ hàng", "info"], reserved: ["Đang giữ hàng", "info"], pending: ["Chờ xác nhận", "warning"],
    pending_payment: ["Chờ thanh toán", "warning"], confirmed: ["Đã xác nhận", "info"],
    preparing: ["Đang chuẩn bị", "info"], processing: ["Đang xử lý", "info"],
    shipping: ["Đang giao / chờ nhận", "info"], completed: ["Hoàn thành", "success"],
    cancelled: ["Đã hủy", "neutral"], expired: ["Hết hạn giữ", "warning"],
  },
  payment: {
    unpaid: ["Chưa thanh toán", "warning"], paid: ["Đã thu tiền", "success"], pending: ["Đang chờ", "info"],
    failed: ["Thanh toán thất bại", "danger"], refunded: ["Đã hoàn tiền", "neutral"],
    cod: ["Thanh toán khi nhận hàng (COD)", "neutral"], vnpay: ["VNPAY Sandbox", "info"],
    unspecified: ["Chưa xác định phương thức", "neutral"],
  },
  shipping: { not_started: ["Chưa giao", "neutral"], pending: ["Đang chờ", "warning"], in_transit: ["Đang giao", "info"], delivered: ["Đã bàn giao", "success"], cancelled: ["Đã hủy", "neutral"] },
  agent: {
    running: ["Đang chạy", "info"], queued: ["Đang chờ chạy", "warning"], succeeded: ["Lượt chạy hoàn tất", "success"],
    failed: ["Lượt chạy thất bại", "danger"], blocked: ["Cần xử lý điều kiện", "warning"],
    local: ["Xử lý tại máy", "neutral"], llm_tools: ["Có hỗ trợ AI", "info"],
  },
  workflow: {
    active: ["Đang hoạt động", "success"], inactive: ["Đang tắt", "neutral"], disabled: ["Đang tắt", "neutral"],
    queued: ["Đã xếp hàng", "info"], running: ["Đang chạy", "info"], succeeded: ["Đã hoàn tất", "success"],
    failed: ["Thực thi thất bại", "danger"], pending: ["Đang chờ", "warning"],
    draft: ["Bản nháp", "neutral"], approved: ["Đã duyệt", "success"], sent: ["Đã gửi", "success"],
    mock_sent: ["Đã gửi mô phỏng", "info"],
  },
  catalog: { draft: ["Bản nháp", "warning"], published: ["Đã công bố", "success"], retired: ["Ngừng bán", "neutral"] },
}

export function formatStatus(value: string | null | undefined, domain: StatusDomain): Status {
  if (!value) return { label: missingText, tone: "neutral" }
  const known = statuses[domain][value]
  // Keep a new server enum visible and traceable instead of guessing its meaning.
  return known ? { label: known[0], tone: known[1] } : { label: `Trạng thái chưa hỗ trợ (${value})`, tone: "neutral" }
}

export function formatOrderLabel(value: string) {
  // Legacy mixed-domain call sites used "pending" for payment/fulfillment waiting.
  if (value === "pending") return statuses.payment.pending[0]
  for (const domain of ["order", "payment", "shipping"] as const) {
    if (statuses[domain][value]) return statuses[domain][value][0]
  }
  return formatStatus(value, "order").label
}

// Use full, unchanged IDs until a unique business code exists in the API.
export const formatBusinessId = (id?: string | null) => id?.trim() || missingText
export function formatProductIdentity(product: { sku: string; barcode?: string | null }) {
  return `SKU ${formatBusinessId(product.sku)}${product.barcode ? ` · Barcode ${product.barcode}` : ""}`
}

export function formatError(error: unknown) {
  const message = error instanceof Error ? error.message : typeof error === "string" ? error : ""
  if (error instanceof TypeError || /^(Failed to fetch|NetworkError|Load failed)/i.test(message)) {
    return "Chưa kết nối được máy chủ. Kiểm tra kết nối rồi thử lại."
  }
  return message.trim() || "Yêu cầu chưa hoàn tất. Thử lại hoặc liên hệ người phụ trách."
}
