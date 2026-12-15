import { lazy, Suspense } from 'react'
import { RetailApp, Load } from './RetailStore'
import { useStore } from './storeApi'
import { LoadingState } from './ui'
import type { EnvironmentStatus } from './EnvironmentNote'

const ArchiveApp = lazy(() => import('./ArchiveApp').then(module => ({ default: module.ArchiveApp })))

export function App() {
  const mode = useStore<{ operating: boolean; test_environment?: boolean; demo?: boolean; portfolio_simulation?: boolean }>("status")
  return <Load result={mode}>{data => {
    const environment: EnvironmentStatus | undefined = data.demo || data.test_environment || data.portfolio_simulation
      ? { demo: data.demo, test_environment: data.test_environment, portfolio_simulation: data.portfolio_simulation }
      : undefined
    return data.operating
      ? <RetailApp environment={environment} />
      : <Suspense fallback={<LoadingState />}><ArchiveApp /></Suspense>
  }}</Load>
}
