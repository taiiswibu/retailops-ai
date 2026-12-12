import { lazy, Suspense } from 'react'
import { RetailApp, Load } from './RetailStore'
import { useStore } from './storeApi'
import { LoadingState } from './ui'
import type { EnvironmentStatus } from './EnvironmentNote'

const ArchiveApp = lazy(() => import('./ArchiveApp').then(module => ({ default: module.ArchiveApp })))

export function App() {
  const mode = useStore<{ operating: boolean; test_environment?: boolean; demo?: boolean; portfolio_simulation?: boolean }>("status")
  return <Load result={mode}>{data => {
    const environment: EnvironmentStatus | undefined = data.demo || data.test_environment
      ? { demo: data.demo, test_environment: data.test_environment }
      : undefined
    return data.operating
      ? <>{data.portfolio_simulation && <div role="status" style={{padding:"10px 18px",textAlign:"center",background:"#fff3cf",color:"#553500",fontWeight:700}}>PORTFOLIO · DỮ LIỆU MÔ PHỎNG — không có thanh toán, giao hàng hoặc thông báo thật</div>}<RetailApp environment={environment} /></>
      : <Suspense fallback={<LoadingState />}><ArchiveApp /></Suspense>
  }}</Load>
}
