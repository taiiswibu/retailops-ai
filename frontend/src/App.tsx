import { RetailApp, Load } from './RetailStore'
import { useStore, store, json } from './storeApi'
import {
  Activity, BarChart3, Bot, Boxes, ChartNoAxesCombined, ClipboardCheck, Globe2, LayoutGrid, ListChecks,
  SlidersHorizontal, Telescope, UsersRound,
} from "lucide-react"
import { useEffect, useState, type FormEvent } from "react"
import { blankFilters } from "./api"
import { shiftDate } from "./format"
import { CommerceAdmin, StaffLogin } from './CommerceAdmin'
import { Storefront } from './Storefront'
import { ForecastPage } from "./ForecastPage"
import { AutomationPage } from "./AutomationPage"
import { DecisionsPage } from "./DecisionsPage"
import { CustomersPage, QualityPage, RankingPage, SalesPage } from "./pages"
import { href, readRoute, type PageName, type Route } from "./routing"

const pages = {
  overview: { title: "Tổng quan điều hành", label: "Tổng quan", icon: LayoutGrid,
    intro: "Theo dõi giá trị giao dịch và chọn điểm cần xem xét trong kỳ." },
  sales: { title: "Phân tích bán hàng", label: "Bán hàng", icon: ChartNoAxesCombined,
    intro: "Tìm xem biến động đến từ giá trị bán, số hóa đơn hay các giao dịch hủy." },
  products: { title: "Phân tích mã hàng", label: "Mã hàng", icon: Boxes,
    intro: "Xem mã đóng góp nhiều nhất hoặc cần ưu tiên rà soát giao dịch hủy." },
  customers: { title: "Phân tích khách hàng", label: "Khách hàng", icon: UsersRound,
    intro: "Xem hành vi mua của nhóm đã định danh. Kỳ mặc định là 12 tháng trước tháng cuối quan sát." },
  markets: { title: "Phân tích thị trường", label: "Thị trường", icon: Globe2,
    intro: "So sánh hoạt động giao dịch giữa các quốc gia trong kỳ đã chọn." },
  forecast: { title: "Dự báo và kiểm định", label: "Dự báo", icon: Telescope,
    intro: "Đánh giá dự báo giá trị sale trong 7 ngày từ một mốc lịch sử." },
  decisions: { title: "Trung tâm quyết định", label: "Quyết định", icon: ListChecks,
    intro: "Xem việc cần kiểm tra, số liệu đi kèm và người phụ trách." },
  automation: { title: "Tự động hóa báo cáo", label: "Automation", icon: Bot,
    intro: "Tạo, kiểm tra và duyệt báo cáo từ dữ liệu vận hành và snapshot lịch sử." },
  quality: { title: "Chất lượng dữ liệu", label: "Chất lượng dữ liệu", icon: ClipboardCheck,
    intro: "Kiểm tra snapshot và phạm vi sử dụng số liệu trong báo cáo." },
}
const navigation = Object.keys(pages) as PageName[]

function FilterBar({ route }: { route: Route }) {
  const { filters } = route
  const [validation, setValidation] = useState("")
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const start = String(form.get("start"))
    const last = String(form.get("last"))
    if ((!start !== !last) || (start && last < start)) {
      setValidation("Chọn đủ hai mốc và đặt ngày kết thúc từ ngày bắt đầu trở đi.")
      return
    }
    const target = href(route.page, {
      start, end: last ? shiftDate(last, 1) : "", country: String(form.get("country")).trim(),
      stock_code: String(form.get("stock_code")).trim(),
    }, { grain: route.grain, rank: route.rank })
    setValidation("")
    window.location.hash = target
  }
  return <form className="filter-bar" aria-label="Bộ lọc dữ liệu" onSubmit={submit}>
    <div className="filter-title"><SlidersHorizontal size={16} /><span>Bộ lọc</span></div>
    <label>Từ ngày<input type="date" name="start" defaultValue={filters.start} min="1900-01-01" max="2100-12-30" /></label>
    <label>Đến hết ngày<input type="date" name="last" defaultValue={filters.end ? shiftDate(filters.end, -1) : ""}
      min="1900-01-01" max="2100-12-30" /></label>
    <label>Thị trường<input name="country" placeholder="Tất cả" defaultValue={filters.country} maxLength={80} /></label>
    <label>Mã giao dịch<input name="stock_code" placeholder="Tất cả" defaultValue={filters.stock_code} maxLength={40} /></label>
    <div className="filter-actions">
      <button className="button primary" type="submit">Áp dụng</button>
      <a className="button secondary" href={href(route.page, blankFilters, { grain: route.grain, rank: route.rank })}>
        Đặt lại</a>
    </div>
    {validation && <p className="filter-error" role="alert">{validation}</p>}
  </form>
}

function Content({ route }: { route: Route }) {
  switch (route.page) {
    case "overview": return <SalesPage route={route} overview />
    case "sales": return <SalesPage route={route} overview={false} />
    case "products": return <RankingPage route={route} markets={false} />
    case "markets": return <RankingPage route={route} markets />
    case "customers": return <CustomersPage route={route} />
    case "forecast": return <ForecastPage />
    case "decisions": return <DecisionsPage route={route} />
    case "quality": return <QualityPage />
  }
}

function ArchiveApp() {
  const [route, setRoute] = useState(readRoute)
  const [token, setToken] = useState('')
  const [staffRole, setStaffRole] = useState('')
  const [path, setPath] = useState(() => window.location.hash.slice(1))
  useEffect(() => {
    const onHashChange = () => { setRoute(readRoute()); setPath(window.location.hash.slice(1)); window.scrollTo(0, 0) }
    window.addEventListener("hashchange", onHashChange)
    return () => window.removeEventListener("hashchange", onHashChange)
  }, [])
  const login = (value: string, role: string) => {
    setToken(value); setStaffRole(role)
  }
  const logout = () => { void store("staff/logout", json({})).then(() => login("", "")) }
  useEffect(() => {
    const ended = () => login("", "")
    window.addEventListener("staff-session-ended", ended)
    store<{ role: string }>("staff/session").then(identity => login("session", identity.role)).catch(() => {})
    return () => window.removeEventListener("staff-session-ended", ended)
  }, [])
  if (!path || /^\/store(?:[/?]|$)/.test(path)) return <Storefront path={path || "/store"} />
  if (!staffRole) return <StaffLogin onLogin={login} />
  if (/^\/commerce-admin(?:[/?]|$)/.test(path)) {
    return <CommerceAdmin token={token} role={staffRole} path={path} logout={logout} />
  }
  const page = pages[route.page]
  const key = JSON.stringify(route)
  return <div className="shell">
    <a className="skip-link" href="#content" onClick={event => {
      event.preventDefault(); document.getElementById("content")?.focus()
    }}>Đến nội dung chính</a>
    <aside className="sidebar">
      <a className="brand" href={href("overview")} aria-label="RetailOps AI, Tổng quan">
        <span className="brand-icon"><BarChart3 size={24} /></span>
        <span><strong>RetailOps AI</strong><small>Phân tích bán lẻ</small></span>
      </a>
      <nav aria-label="Chức năng" className="navigation">
        {navigation.map(name => {
          const { label, icon: Icon } = pages[name]
          return <a key={name} href={href(name, route.filters)} aria-current={name === route.page ? "page" : undefined}>
            <Icon size={19} strokeWidth={1.9} /><span>{label}</span>
          </a>
        })}
      </nav>
      <div className="sidebar-footer"><Activity size={17} /><div><strong>UCI Online Retail II</strong><small>Dữ liệu lịch sử · GBP</small></div></div>
    </aside>
    <div className="workspace">
      <header className="topbar"><span>Phân tích vận hành</span>
        <div><a href="#/commerce-admin">Quản trị sandbox</a> · <a href="#/store">Cửa hàng</a> · <button className="button secondary" onClick={logout}>Đăng xuất</button></div></header>
      <main id="content" tabIndex={-1} className="content">
        <header className="page-heading">
          <div><h1>{page.title}</h1><p>{page.intro}</p></div>
          <span className="data-mode"><i />Lịch sử · GBP</span>
        </header>
        {route.page !== "quality" && route.page !== "forecast" &&
          <FilterBar key={route.page + JSON.stringify(route.filters)} route={route} />}
        {route.page === "automation" ? <AutomationPage key={key} token={token} setToken={value => value ? setToken(value) : logout()} filters={route.filters} /> : <Content key={key} route={route} />}
      </main>
    </div>
  </div>
}


export function App() {
  const mode = useStore<{ operating: boolean; test_environment?: boolean; demo?: boolean }>("status")
  return <Load result={mode}>{data => <>{(data.demo || data.test_environment) && <div className="retail-test-banner" role="status">MÔI TRƯỜNG {data.demo ? "DEMO" : "TEST"} · Giá bán, giá vốn, tồn kho và giao dịch mô phỏng · Metadata/giá tham chiếu có nguồn riêng · Telegram mock · Chưa có thanh toán trực tuyến</div>}{data.operating ? <RetailApp /> : <ArchiveApp />}</>}</Load>
}
