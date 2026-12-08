import { useState } from 'react'
import { store,useStore,json } from './storeApi'
import { Load,OrderSummary,orderLabel,type OrderView } from './RetailStore'

export function CheckoutAdmin(){
 const [q,setQ]=useState(''),[state,setState]=useState('all'),[offset,setOffset]=useState(0),[id,select]=useState(''),[revision,refresh]=useState(0),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 const rows=useStore<(OrderView&{email:string})[]>(`staff/order-management?q=${encodeURIComponent(q)}&state=${state}&offset=${offset}`,'',revision)
 const detail=useStore<OrderView>(id?`staff/order-management/${id}`:'','',revision)
 return <section className="retail-panel"><h2>Xử lý đơn hàng</h2><label>Tìm mã đơn, email, người nhận<input value={q} onChange={e=>{setQ(e.target.value);setOffset(0)}}/></label>
 <label>Trạng thái<select value={state} onChange={e=>{setState(e.target.value);setOffset(0)}}>{['all','held','pending_payment','confirmed','preparing','shipping','completed','cancelled','expired'].map(s=><option key={s} value={s}>{s==='all'?'Tất cả':orderLabel(s)}</option>)}</select></label>
 {error&&<p role="alert">{error}</p>}<Load result={rows}>{orders=><><ul>{orders.map(o=><li key={o.id}><button onClick={()=>select(o.id)}>{o.id}</button> · {o.email} · {orderLabel(o.order_state)}</li>)}</ul><button disabled={!offset} onClick={()=>setOffset(offset-30)}>Trước</button><button disabled={orders.length<30} onClick={()=>setOffset(offset+30)}>Sau</button></>}</Load>
 {id&&<Load result={detail}>{o=><><OrderSummary order={o}/><form key={o.version} className="retail-form" onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');const data=new FormData(e.currentTarget);try{if(data.get('action')==='quote'&&!String(data.get('fee')||'').trim())throw new Error('Nhập phí giao rõ ràng, kể cả 0 nếu miễn phí');await store(`staff/order-management/${id}/${data.get('action')}`,json({version:o.version,evidence:String(data.get('evidence')),...(data.get('action')==='quote'?{shipping_fee_vnd:Number(data.get('fee'))}:{})}));refresh(v=>v+1)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>
 <label>Thao tác<select name="action">{['quote','pending_payment','confirmed','preparing','shipping','completed','cancelled'].map(a=><option key={a} value={a}>{a==='quote'?'Báo phí giao hàng':orderLabel(a)}</option>)}</select></label>
 <label>Phí giao (chỉ khi báo phí)<input name="fee" type="number" min={0} max={9999999999}/></label><label>Căn cứ thao tác<input name="evidence" minLength={3} maxLength={240} required/></label><button disabled={busy}>Áp dụng theo phiên bản</button></form></>}</Load>}</section>
}
