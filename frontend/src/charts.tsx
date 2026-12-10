import { BarChart, LineChart } from "echarts/charts"
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components"
import { init, use, type EChartsCoreOption } from "echarts/core"
import { CanvasRenderer } from "echarts/renderers"
import { useEffect, useRef } from "react"
import type { Grain, Period, TrendPoint } from "./api"
import { dateText, money, shiftDate } from "./format"

use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])
const numbers = new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 1 })

export function Chart({ option, label, onPoint }: { option: EChartsCoreOption; label: string;
  onPoint?: (index: number) => void }) {
  const element = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = element.current!
    const chart = init(node)
    chart.setOption(option)
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(node)
    if (onPoint) chart.on("click", event => {
      if (event.componentType === "series" && Number.isInteger(event.dataIndex)) onPoint(event.dataIndex)
    })
    return () => {
      observer.disconnect()
      chart.dispose()
    }
  }, [option, onPoint])
  return <div ref={element} className="plot" role="img" aria-label={label} />
}

export function lineOption(labels: string[], series: { name: string; color: string; values: (number | null)[];
  dashed?: boolean }[]): EChartsCoreOption {
  return {
    animation: false,
    legend: { bottom: 1, textStyle: { color: "#475569" }, itemWidth: 14 },
    grid: { left: 58, right: 20, top: 20, bottom: 66 },
    tooltip: { trigger: "axis", valueFormatter: (value: number | null) => money(value) },
    xAxis: { type: "category", data: labels, boundaryGap: false, axisLabel: { color: "#586781", hideOverlap: true },
      axisLine: { lineStyle: { color: "#d8e3f0" } } },
    yAxis: { type: "value", axisLabel: { color: "#586781", formatter: (value: number) => numbers.format(value) },
      splitLine: { lineStyle: { color: "#e8eef8", type: "dashed" } } },
    series: series.map(({ name, color, values, dashed }) => ({
      name, type: "line", color, data: values, connectNulls: false, symbolSize: 6,
      lineStyle: { width: 2.5, type: dashed ? "dashed" : "solid" },
    })),
  }
}

export function periodBuckets(period: Period, grain: Grain) {
  const date = new Date(`${period.start}T00:00:00Z`)
  let first = period.start
  if (grain === "week") first = shiftDate(first, -((date.getUTCDay() + 6) % 7))
  if (grain === "month") first = `${first.slice(0, 7)}-01`
  const buckets = []
  for (let bucket = first; bucket < period.end; ) {
    buckets.push(bucket)
    if (grain === "month") {
      const current = new Date(`${bucket}T00:00:00Z`)
      current.setUTCMonth(current.getUTCMonth() + 1)
      bucket = current.toISOString().slice(0, 10)
    } else {
      bucket = shiftDate(bucket, grain === "week" ? 7 : 1)
    }
  }
  return buckets
}

export function TrendChart({ points, period, grain, onPeriod }: { points: TrendPoint[]; period: Period; grain: Grain;
  onPeriod?: (period: Period) => void }) {
  // Only draw dates around recorded observations. Missing buckets inside that span stay null.
  const start = points[0]?.bucket ?? period.start
  const last = points.at(-1)?.bucket ?? period.start
  const buckets = periodBuckets({ ...period, start, end: shiftDate(last, 1) }, grain)
  const byDate = new Map(points.map(point => [point.bucket, point]))
  const values = (key: "gross_gbp" | "net_gbp" | "cancellation_gbp") =>
    buckets.map(date => byDate.has(date) ? Number(byDate.get(date)![key]) : null)
  const labels = buckets.map((date) => {
    const label = grain === "month" ? `${date.slice(5, 7)}/${date.slice(0, 4)}` : dateText(date)
    return byDate.get(date)?.coverage.coverage === "partial" ? `${label} *` : label
  })
  return <Chart label="Biểu đồ giá trị sale, giao dịch ròng và hủy theo kỳ"
    option={lineOption(labels, [
      { name: "Sale gộp", color: "#245cee", values: values("gross_gbp") },
      { name: "Ròng tạm tính", color: "#11927e", values: values("net_gbp") },
      { name: "Giá trị hủy", color: "#c76a37", values: values("cancellation_gbp"), dashed: true },
    ])}
    onPoint={onPeriod ? index => {
      const point = byDate.get(buckets[index])
      if (point) onPeriod(point.coverage)
    } : undefined} />
}
