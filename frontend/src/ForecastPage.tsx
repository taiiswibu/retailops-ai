import { ApiError, request } from "./api"
import { Chart, lineOption } from "./charts"
import { Empty, Metric, Panel, Remote } from "./components"
import { count, dateText, money, percent } from "./format"

type ForecastModel = "seasonal_naive" | "ridge"
type ModelError = { mae_gbp: string | null; rmse_gbp: string | null; wape: number | null }
type Score = { compared_days: number } & Record<ForecastModel, ModelError>
type Point = { date: string; horizon: number; actual_gbp: string | null; seasonal_naive_gbp: string | null;
  ridge_gbp: string | null }
type Window = { start: string; end: string }
type ForecastMeta = { source_sha256: string; origin: string; trained_at: string; selected_model: ForecastModel }
type Forecast = ForecastMeta & { points: Point[] }
type Evaluation = ForecastMeta & { metrics: {
  initial_train: Window; validation: Window; test: Window; validation_score: Score; test_score: Score
  training_days_observed: number; training_days_missing: number; test_observed_days: number
  test_points: Point[]; folds: (Window & { split: string; score: Score })[]
  test_by_horizon: Record<string, Score>
} }

const modelLabels = { seasonal_naive: "Seasonal naive", ridge: "Ridge" }
const models = Object.keys(modelLabels) as ForecastModel[]
const dateRange = (window: Window) => `${dateText(window.start)} – ${dateText(window.end)}`

async function loadForecast(signal: AbortSignal) {
  try {
    const [forecast, evaluation] = await Promise.all([
      request<Forecast>("ml/forecast", signal), request<Evaluation>("ml/metrics", signal),
    ])
    if (forecast.source_sha256 !== evaluation.source_sha256 || forecast.trained_at !== evaluation.trained_at) {
      throw new Error("Phiên bản dự báo vừa thay đổi. Tải lại để xem cùng một kết quả.")
    }
    return { forecast, evaluation }
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

function ScoreTable({ validation, test }: { validation: Score; test: Score }) {
  return <div className="table-scroll"><table>
    <thead><tr><th scope="col">Tập</th><th scope="col">Mô hình</th><th scope="col">Số ngày so sánh</th>
      <th scope="col">MAE</th><th scope="col">RMSE</th><th scope="col">WAPE</th></tr></thead>
    <tbody>{([["Validation", validation], ["Test", test]] as const).flatMap(([name, score]) => models.map(key =>
      <tr key={name + key}><th scope="row">{name}</th><td>{modelLabels[key]}</td>
        <td>{count(score.compared_days)}</td><td>{money(score[key].mae_gbp)}</td>
        <td>{money(score[key].rmse_gbp)}</td><td>{percent(score[key].wape)}</td></tr>,
    ))}</tbody>
  </table></div>
}

export function ForecastPage() {
  return <Remote load={loadForecast}>{result => {
    if (!result) return <Empty>Chưa có dự báo cho snapshot hiện hành. Chạy lệnh huấn luyện trong README để tạo kết quả.</Empty>
    const { forecast, evaluation } = result
    const metrics = evaluation.metrics
    const selected = forecast.selected_model
    const value = (point: Point, model: ForecastModel) => point[`${model}_gbp`]
    const supported = forecast.points.filter(point => value(point, selected) !== null).length
    return <>
      <div className="report-meta">
        <span>Mốc {dateText(forecast.origin)}</span><span className="tag tag-muted">Dự báo lịch sử toàn bộ thị trường</span>
        <span title={forecast.source_sha256}>Snapshot {forecast.source_sha256.slice(0, 10)}</span>
      </div>
      <div className="metrics-grid four">
        <Metric label="Mô hình được chọn" value={modelLabels[selected]} note="So sánh cùng ngày và cùng horizon" emphasis />
        <Metric label="WAPE trên tập test" value={percent(metrics.test_score[selected].wape)}
          note={`${metrics.test_score.compared_days} ngày có thể đối chiếu`} />
        <Metric label="Ngày có dự báo" value={`${supported} / 7`} note="Ngày thiếu dữ liệu cùng thứ được để trống" />
        <Metric label="Độ phủ lịch sử đến mốc chốt" value={count(metrics.training_days_observed)}
          note={`${count(metrics.training_days_missing)} ngày không có dòng giao dịch`} />
      </div>
      <Panel title="Thực tế và dự báo trên tập test"
        subtitle={`${dateRange(metrics.test)} · Dự báo từ từng mốc tuần, đơn vị GBP`}>
        <Chart label="Giá trị sale thực tế và dự báo trong tập test"
          option={lineOption(metrics.test_points.map(point => dateText(point.date)), [
            { name: "Thực tế", values: metrics.test_points.map(point => point.actual_gbp === null ? null : Number(point.actual_gbp)),
              color: "#245cee" },
            ...models.map(model => ({ name: modelLabels[model], color: model === "ridge" ? "#11927e" : "#c76a37",
              dashed: model === "seasonal_naive",
              values: metrics.test_points.map(point => value(point, model) === null ? null : Number(value(point, model))) })),
          ])} />
        <p className="panel-foot">Khoảng trống là ngày thiếu bản ghi hoặc không đủ đầu vào để dự báo.</p>
      </Panel>
      <Panel title="Dự báo bảy ngày sau mốc lịch sử" subtitle="Planning dùng để xem xét kịch bản về giá trị sale">
        <div className="table-scroll"><table><thead><tr>
          <th scope="col">Ngày</th><th scope="col">Ước tính sử dụng</th><th scope="col">Seasonal naive</th>
          <th scope="col">Ridge</th><th scope="col">Độ phủ</th>
        </tr></thead><tbody>{forecast.points.map(point => <tr key={point.date}>
          <th scope="row">{dateText(point.date)}</th><td>{money(value(point, selected))}</td>
          <td>{money(point.seasonal_naive_gbp)}</td><td>{money(point.ridge_gbp)}</td>
          <td>{value(point, selected) === null ? "Thiếu giá trị cùng thứ tuần trước" : "Có đầu vào"}</td>
        </tr>)}</tbody></table></div>
      </Panel>
      <Panel title="Đối chứng mô hình"
        subtitle={`Train ban đầu ${dateRange(metrics.initial_train)} · Validation ${dateRange(metrics.validation)} · Test ${dateRange(metrics.test)}`}>
        <ScoreTable validation={metrics.validation_score} test={metrics.test_score} />
        <div className="panel-body">
          <p>{selected === "ridge" ? "Ridge có WAPE thấp hơn seasonal naive trên cả validation và test."
            : "Giữ seasonal naive vì Ridge chưa giảm WAPE trên cả validation và test."}</p>
          <p className="muted">Bộ kiểm định có {metrics.test_observed_days} ngày quan sát trên 56 ngày lịch.
            Dữ liệu hỗ trợ xem xét kịch bản lịch sử. Muốn áp dụng vào nhập hàng cần thêm tồn kho, lead time và giao dịch hiện tại.</p>
          <details><summary>Sai số WAPE theo tuần</summary><div className="table-scroll"><table>
            <thead><tr><th scope="col">Tập</th><th scope="col">Kỳ</th><th scope="col">Ngày so sánh</th>
              <th scope="col">Seasonal naive</th><th scope="col">Ridge</th></tr></thead>
            <tbody>{metrics.folds.map(fold => <tr key={fold.start}>
              <th scope="row">{fold.split}</th><td>{dateRange(fold)}</td><td>{fold.score.compared_days}</td>
              <td>{percent(fold.score.seasonal_naive.wape)}</td><td>{percent(fold.score.ridge.wape)}</td>
            </tr>)}</tbody>
          </table></div></details>
        </div>
      </Panel>
    </>
  }}</Remote>
}
