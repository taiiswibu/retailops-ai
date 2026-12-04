import type { Period } from "./api"

const integers = new Intl.NumberFormat("vi-VN")
const decimals = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 })
const sterling = new Intl.NumberFormat("vi-VN", { style: "currency", currency: "GBP" })
const ratios = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 1 })
const dates = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" })

export const count = (value: number) => integers.format(value)
export const decimal = (value: string | null) => value === null ? "—" : decimals.format(Number(value))
export const money = (value: string | number | null) => value === null ? "—" : sterling.format(Number(value))
export const percent = (value: string | number | null) => value === null ? "—" : ratios.format(Number(value))
export const dateText = (value: string) => dates.format(new Date(`${value.slice(0, 10)}T00:00:00Z`))

export function shiftDate(value: string, days: number) {
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function periodText(period: Period) {
  return `${dateText(period.start)} – ${dateText(shiftDate(period.end, -1))}`
}

export const coverageText = {
  inside_observed_span: "Trong phạm vi quan sát",
  partial: "Kỳ chưa đầy đủ",
  outside_observed_span: "Ngoài phạm vi quan sát",
}
