import { useEffect, useState } from 'react'
import { SalesPage, CustomersPage, RankingPage, QualityPage } from './pages'
import { ForecastPage } from './ForecastPage'
import { DecisionsPage } from './DecisionsPage'
import { blankFilters, request, type Snapshot } from './api'
import { type Route, pageNames } from './routing'
import { formatDate } from './ui/formatters'

export function HistoricalBI({ query }: { query: string }) {
  const params = new URLSearchParams(query)
  const view = params.get('view') || 'sales'
  const route: Route = { page: pageNames.find(p => p === view) || 'sales', grain: params.get('grain') === 'month' ? 'month' : params.get('grain') === 'week' ? 'week' : 'day',
    filters: { ...blankFilters, ...Object.fromEntries(['start','end','country','stock_code'].map(k => [k, params.get(k) || ''])) },
    offset: Math.max(0, Math.min(10000, Number(params.get('offset')) || 0)), rank: params.get('rank') === 'cancellations' ? 'cancellations' : 'sales' }
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => { const c = new AbortController(); setError(false)
    request<Snapshot>('data/snapshot',c.signal).then(setSnapshot).catch(e => { if(e.name !== 'AbortError')setError(true) })
    return () => c.abort()
  }, [retry])
  return <>
    <p>UCI Online Retail II · lịch sử GBP. Không dùng số liệu này để quyết định tồn, giá hoặc doanh thu hiện tại của cửa hàng Việt Nam.</p>
    <nav className="admin-context-nav" aria-label="Phân tích lịch sử">{[['sales','Bán hàng'],['customers','RFM'],['forecast','Dự báo'],['products','Mã hàng'],['quality','Chất lượng']].map(([id,name]) => <a key={id} href={`#/admin/history?view=${id}`} aria-current={route.page===id?'page':undefined}>{name}</a>)}</nav>
    {error ? <section className="backoffice-section"><h2>Chưa truy cập được nguồn lịch sử</h2><p>Chưa xác minh được snapshot. Runtime vận hành tách tuyến lưu trữ; IT kiểm tra route, dịch vụ và database lịch sử theo runbook. Không lấy dữ liệu DEMO/LIVE VND để thay thế.</p><button className="button secondary" onClick={() => setRetry(n => n+1)}>Thử lại nguồn lịch sử</button></section>
      : !snapshot ? <p role="status">Đang kiểm tra nguồn lịch sử…</p> : <>
        <p className="admin-meta">Kỳ nguồn {formatDate(snapshot.first_seen?.slice(0,10),false)} – {formatDate(snapshot.last_seen?.slice(0,10),false)} · GBP · Snapshot {snapshot.source_sha256.slice(0,12)}</p>
        {route.page === 'forecast' ? <ForecastPage /> : route.page === 'customers' ? <CustomersPage key={query} route={route}/> : route.page === 'quality' ? <QualityPage/> : route.page === 'products' || route.page === 'markets' ? <RankingPage key={query} route={route} markets={route.page === 'markets'}/> : route.page === 'decisions' ? <DecisionsPage key={query} route={route}/> : <SalesPage key={query} route={route} overview={false}/>}
      </>}
  </>
}
