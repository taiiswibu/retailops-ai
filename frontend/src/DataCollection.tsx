import { formatDate } from "./ui/formatters"
import { useEffect, useState } from 'react'
import { Load } from './RetailStore'
import { store, useStore, json, vnd } from './storeApi'

type Run = { id:string; state:string; source_selection:string; created_at:string; error:string|null;
  requests:number; next_page:number; new_products:number; updated_products:number; pending:number;
  images_verified:number; received:number; rejected:number; duplicates:number; captured_prices:number }
type Proposal = { barcode:string; kind:string; state:string; digest:string; warnings:string[];
  image_proof:{width:number;height:number}|null; base_version:number|null;
  payload:{name:string;name_vi?:string;package?:string;image_url?:string;source_item_url:string;reference_vnd?:number;price_observed_on?:string} }
type Detail = {items:Proposal[]; events:{stage:string;detail:string;created_at:string}[]}
const status:Record<string,string> = {queued:'Đang chờ',running:'Đang thu thập',failed:'Lỗi',ready:'Sẵn sàng duyệt',published:'Đã công bố',
  pending:'Chờ duyệt',approved:'Đã duyệt',rejected:'Đã từ chối',new:'Mới',updated:'Cập nhật',unchanged:'Không đổi'}

export function DataCollection({token, admin}:{token:string;admin:boolean}) {
  const [source,setSource] = useState('prices'), [revision,setRevision] = useState(0)
  const [selected,setSelected] = useState(''), [busy,setBusy] = useState(false), [error,setError] = useState('')
  const runs = useStore<Run[]>('staff/collection',token,revision)
  const detail = useStore<Detail>(selected ? `staff/collection/runs/${selected}` : '',token,revision)
  const active = runs.data?.some(r=>['queued','running'].includes(r.state))
  useEffect(()=>{if (!active) return; const t=window.setTimeout(()=>setRevision(v=>v+1),4000);return ()=>clearTimeout(t)},[active,revision])
  async function action(path:string,body?:unknown) {
    setBusy(true);setError('')
    try { await store(path,body ? json(body) : {method:'POST'},token);setRevision(v=>v+1) }
    catch(e) {setError((e as Error).message)} finally {setBusy(false)}
  }
  return <section className="retail-panel"><h2>Thu thập dữ liệu</h2>
    <p>API nguồn mở → kiểm tra GTIN, trùng và ảnh → staging → Admin đối chiếu digest → catalog.
      Giá tham chiếu không phải giá bán; LIVE không tự công bố. Lịch tự động đang tắt.</p>
    <p>Trên LIVE, Open Food Facts được giới hạn exact barcode của catalog hiện hành; chọn “Open Food Facts + Open Prices” để thử thêm giá VND/VN đúng GTIN.</p>
    <label>Chọn nguồn<select value={source} onChange={e=>setSource(e.target.value)}>
      <option value="prices">Open Prices · giá VND/VN và sản phẩm đúng barcode</option>
      <option value="off">Open Food Facts · catalog Việt Nam</option>
      <option value="both">Open Food Facts + Open Prices</option>
      <option value="vn">Genshai · giá tham chiếu Việt Nam đúng barcode</option>
    </select></label>
    <p><a href="https://openfoodfacts.github.io/openfoodfacts-server/api/" target="_blank" rel="noreferrer">Open Food Facts</a> ·
      <a href="https://openfoodfacts.github.io/open-prices/guides/data/" target="_blank" rel="noreferrer">Open Prices</a> · ODbL, ảnh CC BY-SA. Tên Việt/quy cách/giá có thể thiếu.</p>
    {admin && <button className="button primary" disabled={busy||active} onClick={()=>action('staff/collection/runs',{source})}>Thu thập</button>}
    <button className="button secondary" onClick={()=>setRevision(v=>v+1)}>Cập nhật trạng thái</button>
    {error && <p role="alert">{error}</p>}
    <h3>Lịch sử</h3>
    <Load result={runs}>{items=>items.length ? items.map(r=><article className="market-run" key={r.id}>
      <h3>{formatDate(r.created_at)} · {status[r.state]||r.state}</h3>
      <p>{r.source_selection} · {r.new_products} sản phẩm mới · {r.updated_products} cập nhật · {r.pending} chờ duyệt</p>
      <p>{r.received??0} mục nhận · {r.rejected??0} loại · {r.duplicates??0} trùng · {r.images_verified} ảnh đã giải mã · {r.captured_prices??0} giá khớp</p>
      <p>{r.requests} request API · checkpoint trang {r.next_page} · Lỗi: {r.error||'Không'}</p>
      <button className="button secondary" onClick={()=>setSelected(selected===r.id?'':r.id)}>Dữ liệu chờ duyệt và log</button>
      {admin && r.state==='failed' && <button className="button secondary" disabled={busy||active}
        onClick={()=>action(`staff/collection/runs/${r.id}/resume`)}>Thử lại từ checkpoint</button>}
      {selected===r.id && <Load result={detail}>{d=><>
        {d.items.map(p=><article className="retail-panel" key={p.barcode}>
          <h4>{p.payload.name_vi||p.payload.name} · {status[p.kind]} · {status[p.state]}</h4>
          <p>{p.barcode} · {p.payload.package||'Thiếu quy cách'} · phiên bản gốc {p.base_version??'mới'}</p>
          <p>Giá tham chiếu: {p.payload.reference_vnd?vnd(p.payload.reference_vnd):'Chưa có'} · {p.payload.price_observed_on}</p>
          <p><a href={p.payload.source_item_url} target="_blank" rel="noreferrer">Đối chiếu nguồn</a>{' · '}
            {p.payload.image_url && <a href={p.payload.image_url} target="_blank" rel="noreferrer">Ảnh nguồn</a>}
            {p.image_proof?` · Đã giải mã ${p.image_proof.width}×${p.image_proof.height}`:' · Chưa kiểm được ảnh'}</p>
          <p>{p.warnings.join(' · ')||'Không thiếu trường kiểm tra'}</p>
          <small style={{overflowWrap:'anywhere'}}>SHA256: {p.digest}</small>
          {admin && p.state==='pending' && r.state==='ready' && <div className="admin-actions">
            <button className="button primary" disabled={busy} onClick={()=>{
              if(window.confirm(`Đã đối chiếu ${p.barcode} với nguồn và duyệt đúng bản SHA256 này? SKU có giá bán cần quy trình riêng khi đổi phiên bản.`))
                void action(`staff/collection/runs/${r.id}/items/${p.barcode}/review`,{digest:p.digest,action:'approve',note:'Quản lý đối chiếu nguồn và duyệt bản đề xuất'})
            }}>Duyệt cập nhật catalog</button>
            <button className="button secondary" disabled={busy} onClick={()=>action(`staff/collection/runs/${r.id}/items/${p.barcode}/review`,{digest:p.digest,action:'reject',note:'Quản lý từ chối bản đề xuất'})}>Từ chối</button>
          </div>}
        </article>)}
        <details><summary>Log thực tế ({d.events.length} gần nhất)</summary><ul>{d.events.map((e,i)=><li key={i} style={{overflowWrap:'anywhere'}}>{e.created_at} · {e.stage} · {e.detail}</li>)}</ul></details>
      </>}</Load>}
    </article>) : <p>Chưa có lượt thu thập mới.</p>}</Load>
  </section>
}
