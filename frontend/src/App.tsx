import { lazy, Suspense } from 'react'
import { RetailApp, Load } from './RetailStore'
import { useStore } from './storeApi'
import { LoadingState } from './ui'

const ArchiveApp = lazy(() => import('./ArchiveApp').then(module => ({ default: module.ArchiveApp })))

export function App() {
  const mode = useStore<{ operating: boolean; test_environment?: boolean; demo?: boolean }>("status")
  return <Load result={mode}>{data => <>{(data.demo || data.test_environment) && <div className="retail-test-banner" role="status">MÔI TRƯỜNG {data.demo ? "DEMO" : "TEST"} · Giá/tồn và đơn mô phỏng · Không thu tiền</div>}{data.operating ? <RetailApp /> : <Suspense fallback={<LoadingState />}><ArchiveApp /></Suspense>}</>}</Load>
}
