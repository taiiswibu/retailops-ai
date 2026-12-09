import { useState } from 'react'
import { formatDate, formatMoney, formatBusinessId } from './ui/formatters'

export const isTechnicalField = (key: string) => key === 'id' || key.endsWith('_id') || ['fingerprint', 'legacy', 'version', 'current_version', 'published_version'].includes(key)
export function RecordValue({ name, value }: { name: string; value: unknown }) {
  if (value == null) return <>Chưa có dữ liệu</>
  if (['state','status'].includes(name) && typeof value === 'string') {
    const labels: Record<string,string> = {draft:'Nháp',submitted:'Chờ duyệt',pending:'Chờ duyệt',approved:'Đã duyệt',rejected:'Từ chối',cancelled:'Đã hủy',partially_received:'Nhận một phần',received:'Đã nhận đủ',active:'Đang sử dụng',blocked:'Bị khóa',closed:'Đã đóng',completed:'Hoàn tất',succeeded:'Lượt chạy hoàn tất',failed:'Lỗi đã ghi',running:'Đang thực thi',queued:'Đang chờ',sending:'Đang gửi',sent:'Đã gửi',unknown:'Cần đối soát'}
    if (labels[value]) return <>{labels[value]}</>
  }
  if (typeof value === 'boolean') return <>{value ? 'Có' : 'Không'}</>
  if (typeof value === 'object') return <details><summary>Xem nội dung</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
  if (name.endsWith('_at') || name.endsWith('_on')) return <>{formatDate(String(value))}</>
  if (name.endsWith('_vnd')) return <>{formatMoney(value as string | number)}</>
  if (isTechnicalField(name) && typeof value === 'string' && /^[0-9a-f-]{36}$/i.test(value)) return <>{formatBusinessId(value)}</>
  return <>{String(value)}</>
}

export function RecordDetails({ row, labels = {} }: { row: Record<string, unknown>; labels?: Record<string, string> }) {
  const [notice, setNotice] = useState('')
  return <div className="backoffice-record-details"><dl>{Object.entries(row).map(([key, value]) => <div key={key}>
    <dt>{labels[key] || key}</dt><dd>{isTechnicalField(key) && typeof value === 'string' ? <>
      <code>{value}</code> <button type="button" className="button secondary" aria-label={`Sao chép ${labels[key] || key}`} onClick={async () => {
        try { await navigator.clipboard.writeText(value); setNotice('Đã sao chép mã đầy đủ') }
        catch { setNotice('Chưa sao chép được. Chọn mã đầy đủ và sao chép thủ công.') }
      }}>Sao chép</button></> : <RecordValue name={key} value={value} />}</dd>
  </div>)}</dl><p role="status">{notice}</p></div>
}
