import { formatDate } from "./ui/formatters"
import { useState, type FormEvent } from "react";
import { Panel, Empty, Metric } from "./components";
import { Chart } from "./charts";
import { Load, Photo } from "./RetailStore";
import { store, useStore, json, type Result, type Product } from "./storeApi";
import { Drawer, TableRegion } from './ui';
import { RecordDetails, RecordValue, isTechnicalField } from './BackofficeRecord';
import { BulkReceiving } from './BulkReceiving';

export type InventoryProps = { token: string; revision: number; action: (path: string, init: RequestInit) => Promise<boolean> };
type PurchaseItem = { id: string; product_id: string; sku: string; ordered: number; received: number; unit_cost_vnd: number; expiry_required: boolean };
type Purchase = { id: string; code: string; status: string; version: number; total_vnd: string; document: string; items: PurchaseItem[]; receipts: Row[] };
type Row = Record<string, unknown>;
function StockProduct({ sku }: { sku: string }) {
  const result = useStore<Result<Product>>(`staff/products?q=${encodeURIComponent(sku)}&limit=2`)
  const product = result.data?.items.find(p => p.sku === sku)
  return <div className="backoffice-product">{product && <Photo item={product}/>}<span>{product && <><strong>{product.name_vi || product.name}</strong><br/></>}<small>{sku}</small></span></div>
}
type Supplier = { id: string; code: string; name: string; contact: string; address: string; tax_code: string; website: string | null; terms: string; active: boolean; version: number };
const columnLabels: Record<string, string> = {sku:"SKU",code:"Mã",name:"Tên",contact:"Liên hệ",address:"Địa chỉ",tax_code:"Mã số thuế",website:"Website",terms:"Điều khoản",active:"Hoạt động",version:"Phiên bản",created_at:"Ngày tạo",status:"Trạng thái",expected_on:"Dự kiến nhận",notes:"Ghi chú",document:"Chứng từ",created_by:"Người tạo",approved_by:"Người duyệt",supplier:"Nhà cung cấp",total_vnd:"Tổng VND",ordered:"Đặt",received:"Đã nhận",accepted:"Chấp nhận",rejected:"Từ chối",unit_cost_vnd:"Giá nhập VND",supplier_lot:"Mã lô",source_evidence:"Chứng từ nguồn",received_at:"Ngày nhận",manufactured_on:"Ngày sản xuất",expires_on:"Hạn dùng",on_hand:"Trong kho",reserved:"Đang giữ",available:"Khả dụng",sellable:"Đủ điều kiện bán",stock_unit:"Đơn vị",minimum_stock:"Tối thiểu",expiry_required:"Bắt buộc hạn",verified_value_vnd:"Giá trị có giá vốn VND",uncosted_quantity:"Lượng thiếu giá vốn",kind:"Loại giao dịch",quantity:"Số lượng",evidence:"Bằng chứng",actor:"Người thực hiện",action:"Hành động",detail:"Chi tiết",confirmed_at:"Ngày xác nhận"};
Object.assign(columnLabels, {state:"Trạng thái",system_quantity:"Số sổ tại mốc",batch_version:"Phiên bản mốc",counted:"Đếm thực tế",reason:"Lý do",current_quantity:"Số sổ hiện tại",current_batch_version:"Phiên bản hiện tại",difference:"Chênh lệch"});
export function InventoryTable({ rows, select }: { rows: Row[]; select?: (row: Row) => void }) {
  if (!rows.length) return <Empty>Chưa có dữ liệu.</Empty>;
  const keys = Object.keys(rows[0]).filter(k => !isTechnicalField(k) && !['notes','terms','address','tax_code','website','contact','created_by','approved_by','source_evidence','detail','image_url'].includes(k));
  keys.sort((a,b) => (["sku","code","name","supplier","supplier_lot"].includes(a) ? 0 : 1) - (["sku","code","name","supplier","supplier_lot"].includes(b) ? 0 : 1));
  return <TableRegion label="Danh sách chứng từ hoặc tồn kho"><table className="admin-table"><thead><tr>{keys.map(k => <th scope="col" key={k}>{columnLabels[k] || k}</th>)}<th>Chi tiết</th></tr></thead>
    <tbody>{rows.map((row, i) => <tr key={String(row.id ?? i)}>{keys.map(k => <td key={k}>{k === 'sku' ? <StockProduct sku={String(row[k])}/> : <RecordValue name={k} value={row[k]} />}</td>)}
      <td>{select ? <button className="button secondary" onClick={() => select(row)}>Mở</button> : <details><summary>Đầy đủ</summary><RecordDetails row={row} labels={columnLabels} /></details>}</td></tr>)}</tbody></table></TableRegion>;
}
export function Pager({ offset, more, set }: { offset: number; more: boolean; set: (n: number) => void }) {
  return <div className="admin-actions"><button disabled={!offset} onClick={() => set(offset - 20)}>Trang trước</button><span>Trang {offset / 20 + 1}</span><button disabled={!more} onClick={() => set(offset + 20)}>Trang sau</button></div>;
}
export function SupplierPage(props: InventoryProps) {
  const { token, revision, action } = props;
  const [q, setQ] = useState(""); const [active, setActive] = useState(""); const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<Supplier | null>(null); const [detail, setDetail] = useState(""); const [busy, setBusy] = useState(false);
  const records = useStore<Result<Supplier>>(`staff/inventory/suppliers?q=${encodeURIComponent(q)}&offset=${offset}${active ? `&active=${active}` : ""}`, token, revision);
  const info = useStore<Supplier & { products: Row[]; audit: Row[]; purchases?: Row[] }>(detail ? `staff/inventory/suppliers/${detail}` : "", token, revision);
  const [linkedProduct,setLinkedProduct]=useState<Product|null>(null);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); if (busy) return; setBusy(true); const form = e.currentTarget; const data = new FormData(form);
    const body = Object.fromEntries(["code", "name", "contact", "address", "tax_code", "website", "terms"].map(k => [k, data.get(k) || (k === "website" ? null : "")]));
    try { if (await action(`staff/inventory/suppliers${editing ? `/${editing.id}` : ""}`, json({ ...body, active: data.get("active") === "on", expected_version: editing?.version ?? 1 }, editing ? "PUT" : "POST"))) { setEditing(null); form.reset(); } }
    finally { setBusy(false); }
  }
  return <><Panel title="Nhà cung cấp"><p>Chỉ khai báo đối tác đã xác nhận. Không có nhà cung cấp mẫu trong cửa hàng vận hành.</p>
    <div className="admin-actions"><label>Tìm mã hoặc tên<input value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} /></label>
      <label>Trạng thái<select value={active} onChange={e => { setActive(e.target.value); setOffset(0); }}><option value="">Tất cả</option><option value="true">Hoạt động</option><option value="false">Ngừng sử dụng</option></select></label></div>
    <Load result={records}>{d => <><InventoryTable rows={d.items} select={r => { setEditing(r as Supplier); setDetail(String(r.id)); }} /><Pager offset={offset} more={d.has_more} set={setOffset} /></>}</Load></Panel>
    <Panel title={editing ? `Sửa ${editing.code}` : "Thêm nhà cung cấp"}><form className="retail-form" key={editing?.id ?? "new"} onSubmit={save}>
      {([ ["code", "Mã nhà cung cấp"], ["name", "Tên doanh nghiệp"], ["contact", "Thông tin liên hệ"], ["address", "Địa chỉ"], ["tax_code", "Mã số thuế"], ["website", "Website HTTPS"], ["terms", "Điều khoản cung cấp"] ] as const).map(([k, title]) => <label key={k}>{title}<input name={k} required={k === "code" || k === "name"} maxLength={k === "terms" ? 2000 : k === "address" ? 1000 : 240} defaultValue={editing?.[k] ?? ""} /></label>)}
      <label><input name="active" type="checkbox" defaultChecked={editing?.active ?? true} /> Hoạt động</label><button disabled={busy}>Lưu nhà cung cấp</button>{editing && <button type="button" onClick={() => setEditing(null)}>Tạo mới</button>}</form></Panel>
    {detail && <Load result={info}>{d => <Panel title={`Chi tiết ${d.code}`}><p>{d.name} · {d.contact} · {d.address} · {d.terms}</p><h3>Sản phẩm đã xác nhận</h3><InventoryTable rows={d.products} />
      <ProductPicker token={token} choose={setLinkedProduct} /><form className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await action(`staff/inventory/suppliers/${d.id}/products`, json({ product_id: linkedProduct?.id, evidence: f.get("evidence") })); }}>
        <label>SKU nguồn đã chọn<input readOnly value={linkedProduct?.sku||"Chưa chọn SKU"}/></label>
        <label>Bằng chứng xác nhận cung cấp<input name="evidence" required maxLength={240} /></label><button disabled={!linkedProduct}>Xác nhận liên kết SKU</button></form>
      <h3>Lịch sử nhập hàng</h3><InventoryTable rows={d.purchases ?? []} /><h3>Audit</h3><InventoryTable rows={d.audit} /></Panel>}</Load>}</>;
}

export function ProductPicker({ token, choose }: { token: string; choose: (p: Product) => void }) {
  const [q, setQ] = useState(""); const products = useStore<Result<Product>>(`staff/products?q=${encodeURIComponent(q)}&limit=20`, token);
  const [scanError,setScanError]=useState("");const [scanning,setScanning]=useState(false);
  async function scan(value:string){if(scanning)return;setScanning(true);setScanError("");try{const d=await store<Result<Product>>(`staff/products?q=${encodeURIComponent(value)}&limit=20`,{},token);const p=d.items.find(p=>p.barcode===value||p.sku===value.toUpperCase());if(p)choose(p);else setScanError("Không tìm thấy barcode/SKU khớp chính xác; kiểm lại mã.");}catch(e){setScanError((e as Error).message);}finally{setScanning(false);}}
  return <div className="retail-form"><label>Quét barcode hoặc tìm SKU<input value={q} maxLength={100} placeholder="Máy quét bàn phím hoặc nhập thủ công" onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); void scan(e.currentTarget.value.trim()); } }} /></label>
    {scanning&&<p role="status">Đang tra mã…</p>}{scanError&&<p role="alert">{scanError}</p>}
    <Load result={products}>{d => d.items.length ? <label>Chọn sản phẩm<select aria-label="Chọn sản phẩm" value="" onChange={e => { const p = d.items.find(p => p.id === e.target.value); if (p) choose(p); }}><option value="">Chọn SKU đã xác minh</option>{d.items.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.name_vi || p.name}</option>)}</select></label> : <Empty>Không tìm thấy SKU; kiểm lại mã nguồn.</Empty>}</Load></div>;
}

export function PurchasePage(props: InventoryProps) {
  const { token, revision, action } = props;
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [offset, setOffset] = useState(0); const [selected, setSelected] = useState("");
  const [lines, setLines] = useState<{ product_id: string; sku: string; ordered: number; unit_cost_vnd: number | "" }[]>([]); const [reason, setReason] = useState("");
  const records = useStore<Result<Row>>(`staff/inventory/purchases?q=${encodeURIComponent(q)}&offset=${offset}${status ? `&status=${status}` : ""}`, token, revision);
  const [supplierQuery,setSupplierQuery]=useState("");
  const suppliers = useStore<Result<Supplier>>(`staff/inventory/suppliers?active=true&limit=100&q=${encodeURIComponent(supplierQuery)}`, token, revision);
  const detail = useStore<Purchase>(selected ? `staff/inventory/purchases/${selected}` : "", token, revision);
  return <><BulkReceiving {...props}/><Panel title="Đơn nhập hàng"><div className="admin-actions"><label>Tìm đơn hoặc nhà cung cấp<input value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} /></label>
    <label>Trạng thái<select value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }}><option value="">Tất cả</option>{["draft", "submitted", "approved", "partially_received", "received", "rejected", "cancelled"].map(s => <option key={s}>{s}</option>)}</select></label></div>
    <Load result={records}>{d => <><InventoryTable rows={d.items} select={r => setSelected(String(r.id))} /><Pager offset={offset} more={d.has_more} set={setOffset} /></>}</Load></Panel>
    <Panel title="Tạo đơn nhập"><p>Liên kết SKU với nhà cung cấp bằng chứng xác nhận trước. Duyệt đơn chưa làm tăng tồn. Xác nhận chính sách hạn dùng tại Cài đặt trước khi nhận hàng.</p><a href="#/admin/settings">Xác nhận chính sách SKU</a>
      <ProductPicker token={token} choose={p => setLines(old => old.some(l => l.product_id === p.id) ? old : [...old, { product_id: p.id, sku: p.sku, ordered: 1, unit_cost_vnd: "" }])} />
      <form className="retail-form" onSubmit={async e => { e.preventDefault(); const form = e.currentTarget; const f = new FormData(form); if (await action("staff/inventory/purchases", json({ code: f.get("code"), supplier_id: f.get("supplier_id"), expected_on: f.get("expected_on") || null, document: f.get("document"), notes: f.get("notes"), items: lines.map(({ product_id, ordered, unit_cost_vnd }) => ({ product_id, ordered, unit_cost_vnd })) }))) { setLines([]); form.reset(); } }}>
        <label>Mã đơn nhập<input name="code" required maxLength={40} /></label>
        <label>Tìm nhà cung cấp để đặt hàng<input value={supplierQuery} onChange={e=>setSupplierQuery(e.target.value)} maxLength={100}/></label>{suppliers.error&&<p role="alert">{suppliers.error}</p>}{suppliers.data?.has_more&&<p>Nhập tên hoặc mã để thu hẹp danh sách nhà cung cấp.</p>}<label>Nhà cung cấp<select name="supplier_id" required><option value="">Chọn nhà cung cấp</option>{suppliers.data?.items.map(s => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}</select></label>
        <label>Ngày dự kiến nhận<input name="expected_on" type="date" /></label><label>Chứng từ thỏa thuận<input name="document" required maxLength={240} /></label><label>Ghi chú<textarea name="notes" maxLength={2000} /></label>
        {lines.map((line, i) => <fieldset key={line.product_id}><legend>{line.sku}</legend><label>Số lượng đặt<input aria-label={`Số lượng ${line.sku}`} type="number" min={1} max={1000000} required value={line.ordered} onChange={e => setLines(old => old.map((l, j) => j === i ? { ...l, ordered: Number(e.target.value) } : l))} /></label>
          <label>Đơn giá nhập VND<input aria-label={`Giá nhập ${line.sku}`} type="number" min={1} max={9999999999} required value={line.unit_cost_vnd} onChange={e => setLines(old => old.map((l, j) => j === i ? { ...l, unit_cost_vnd: e.target.value ? Number(e.target.value) : "" } : l))} /></label><button type="button" onClick={() => setLines(old => old.filter((_, j) => j !== i))}>Bỏ SKU</button></fieldset>)}
        <button disabled={!lines.length}>Lưu đơn nháp</button></form></Panel>
    {selected && <Load result={detail}>{p => <Drawer open title={`Đơn ${p.code}`} onClose={() => setSelected("")}><p>{p.status} · phiên bản {p.version} · {BigInt(p.total_vnd).toLocaleString("vi-VN")} VND · {p.document}</p><InventoryTable rows={p.items} />
      <label>Lý do từ chối hoặc hủy<input value={reason} onChange={e => setReason(e.target.value)} maxLength={240} /></label><div className="admin-actions">
        {([ ["submit", "Trình duyệt", ["draft", "rejected"]], ["approve", "Duyệt đơn nhập", ["submitted"]], ["reject", "Từ chối", ["submitted"]], ["cancel", "Hủy đơn nhập", ["draft", "submitted", "approved", "rejected"]] ] as [string, string, string[]][]).filter(([, , states]) => states.includes(p.status)).map(([a, title]) => <button key={a} disabled={["reject", "cancel"].includes(a) && !reason.trim()} onClick={() => action(`staff/inventory/purchases/${p.id}/actions/${a}`, json({ version: p.version, reason: reason || null }))}>{title}</button>)}
      </div><h3>Phiếu nhận</h3><InventoryTable rows={p.receipts} />{["approved", "partially_received"].includes(p.status) && <ReceiptForm key={`${p.id}-${p.version}`} purchase={p} {...props} />}</Drawer>}</Load>}</>;
}

type ReceiptPreview = { valid: boolean; digest: string; purchase_version: number; items: Row[]; errors: {row: number; message: string}[] };
function ReceiptCSVImport({ purchase, token, action }: InventoryProps & { purchase: Purchase }) {
  const [content, setContent] = useState("");
  const [document, setDocument] = useState("");
  const [preview, setPreview] = useState<ReceiptPreview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `staff/inventory/purchases/${purchase.id}/receipt-import/`;
  async function download() {
    try {
      const response = await fetch(`/api/v1/store/${base}template`, {credentials:"same-origin"});
      if (!response.ok) throw new Error("Chưa tải được mẫu; kiểm tra phiên đăng nhập rồi thử lại.");
      const url = URL.createObjectURL(await response.blob());
      const link = window.document.createElement("a"); link.href = url; link.download = "receipt-template.csv"; link.click(); URL.revokeObjectURL(url);
    } catch (e) { setError((e as Error).message); }
  }
  return <details><summary>Nhập phiếu nhận từ CSV</summary>
    <p>Mỗi tệp tối đa 100 SKU của PO này. Nhập số lượng theo đơn vị tồn; giá nhập lấy từ chứng từ, phải khớp PO. Giữ barcode dạng văn bản. Chưa hỗ trợ tự quy đổi lốc hoặc thùng.</p>
    <button type="button" onClick={download}>Tải mẫu CSV theo PO</button>
    <form className="retail-form" onSubmit={async e => {
      e.preventDefault(); setBusy(true); setError(""); setPreview(null);
      try { setPreview(await store<ReceiptPreview>(base+"preview", json({content,document}), token)); }
      catch (e) { setError((e as Error).message); } finally { setBusy(false); }
    }}>
      <label>Chứng từ cho tệp CSV<input required maxLength={240} value={document} onChange={e => {setDocument(e.target.value);setPreview(null);}} /></label>
      <label>Tệp CSV UTF-8<input type="file" accept=".csv,text/csv" required disabled={busy} onChange={async e => {
        setPreview(null); setContent(""); setError(""); const file = e.target.files?.[0];
        if (!file) return;
        if (file.size > 1_000_000) {setError("Tệp vượt 1 MB; tách theo PO/chứng từ.");return;}
        setContent(await file.text());
      }} /></label>
      <button disabled={busy || !content}>{busy ? "Đang kiểm tra…" : "Xem trước phiếu CSV"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {preview && <section aria-label="Kết quả kiểm tra CSV">
      <h4>Xem trước {preview.items.length} dòng · PO phiên bản {preview.purchase_version}</h4>
      <InventoryTable rows={preview.items} />
      {preview.errors.length > 0 && <ul role="alert">{preview.errors.map((e,i) => <li key={i}>{e.row ? `Dòng ${e.row}: ` : ""}{e.message}</li>)}</ul>}
      <p>Chỉ xác nhận sau khi đối chiếu toàn bộ dòng với chứng từ thật. Mọi dòng phải hợp lệ; gửi lại cùng phiếu sẽ trả kết quả cũ.</p>
      <button type="button" disabled={!preview.valid || busy} onClick={async () => {
        setBusy(true);
        try { if (await action(base+"confirm", json({content,document,expected_digest:preview.digest}))) {setPreview(null);setContent("");} }
        finally {setBusy(false);}
      }}>Xác nhận nhập {preview.items.length} dòng đã kiểm tra</button>
    </section>}
  </details>;
}

function ReceiptForm({ purchase, action, ...props }: InventoryProps & { purchase: Purchase }) {
  const [key] = useState(crypto.randomUUID());
  return <><ReceiptCSVImport purchase={purchase} action={action} {...props}/><h3>Nhận hàng theo lô</h3><p>Hàng từ chối không tăng tồn; giá nhập phải khớp PO.</p><form className="retail-form" onSubmit={async e => {
    e.preventDefault(); const f = new FormData(e.currentTarget);
    const items = purchase.items.filter(i => Number(f.get(`${i.id}-received`)) > 0).map(i => ({ purchase_item_id: i.id, received: Number(f.get(`${i.id}-received`)), accepted: Number(f.get(`${i.id}-accepted`)), rejected: Number(f.get(`${i.id}-rejected`)), supplier_lot: f.get(`${i.id}-lot`), manufactured_on: f.get(`${i.id}-manufactured`) || null, expires_on: f.get(`${i.id}-expiry`) || null, unit_cost_vnd: i.unit_cost_vnd }));
    await action(`staff/inventory/purchases/${purchase.id}/receipts`, json({ key, document: f.get("receipt_document"), items }));
  }}><label>Chứng từ nhận hàng<input name="receipt_document" required maxLength={240} /></label>
    {purchase.items.filter(i => i.received < i.ordered).map(i => <fieldset key={i.id}><legend>{i.sku} · còn nhận {i.ordered - i.received} · {i.unit_cost_vnd.toLocaleString("vi-VN")} VND/đơn vị</legend>
      <label>Số lượng nhận<input name={`${i.id}-received`} type="number" min={0} max={i.ordered - i.received} defaultValue={0} required /></label>
      <label>Chấp nhận<input name={`${i.id}-accepted`} type="number" min={0} max={i.ordered - i.received} defaultValue={0} required /></label><label>Từ chối<input name={`${i.id}-rejected`} type="number" min={0} defaultValue={0} required /></label>
      <label>Mã lô nhà cung cấp<input name={`${i.id}-lot`} maxLength={120} /></label><label>Ngày sản xuất<input name={`${i.id}-manufactured`} type="date" /></label><label>Hạn sử dụng {i.expiry_required && "(bắt buộc khi chấp nhận)"}<input name={`${i.id}-expiry`} type="date" /></label>
    </fieldset>)}<button>Xác nhận nhận hàng</button></form></>;
}

export function InventoryRecords({ kind, ...props }: InventoryProps & { kind: string }) {
  const query = new URLSearchParams(location.hash.split("?")[1]);
  const [q, setQ] = useState(query.get("q") || ""); const [offset, setOffset] = useState(0); const [state, setState] = useState(query.get("state") || (kind === "expiry" ? "near" : "all")); const [selected, setSelected] = useState<Row | null>(null);
  const api = kind === "inventory" || kind === "settings" ? "balances" : kind === "expiry" ? "batches" : kind;
  const records = useStore<Result<Row>>(`staff/inventory/${api}?q=${encodeURIComponent(q)}&offset=${offset}${api === "batches" ? `&state=${state}` : api === "balances" ? `&issue=${query.get("issue") || "all"}` : ""}`, props.token, props.revision);
  const receipt = useStore<Row & { items: Row[] }>(selected && api === "receipts" ? `staff/inventory/receipts/${selected.id}` : "", props.token, props.revision);
  return <Panel title={{ inventory: "Tồn kho theo SKU và đơn vị", batches: "Lô hàng · FEFO", expiry: "Hạn sử dụng theo chính sách cửa hàng", receipts: "Phiếu nhận hàng", movements: "Sổ nhập xuất tồn", "cost-history":"Lịch sử giá nhập và giá vốn theo lô" }[kind] || kind}>
    <div className="admin-actions"><label>Tìm SKU, mã lô hoặc chứng từ<input value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} /></label>
      {api === "batches" && <label>Bộ lọc lô<select value={state} onChange={e => { setState(e.target.value); setOffset(0); }}>{[ ["all", "Tất cả"], ["near", "Cận hạn"], ["expired", "Hết hạn"], ["valid", "Còn hạn"], ["stocked", "Có hàng"], ["empty", "Hết hàng"] ].map(([v, title]) => <option key={v} value={v}>{title}</option>)}</select></label>}<a href="#/admin/purchases">Nhận hàng từ đơn nhập</a></div>
    <p>Available = on-hand − reserved. Sellable loại lô hết hạn/bị khóa/thiếu hạn bắt buộc. Giá vốn trống không được tính thành giá trị tồn đã xác minh.</p>
    <Load result={records}>{d => <><InventoryTable rows={d.items} select={setSelected} /><Pager offset={offset} more={d.has_more} set={setOffset} /></>}</Load>
    {selected && <Drawer open title="Chi tiết tồn kho và chứng từ" onClose={() => setSelected(null)}>
      <RecordDetails row={selected} labels={columnLabels} />
      {api === "receipts" && <Load result={receipt}>{d => <InventoryTable rows={d.items} />}</Load>}
      <a href={`#/admin/catalog?q=${encodeURIComponent(String(selected.sku || ""))}`}>Mở sản phẩm và giá bán</a>
    </Drawer>}
    {kind === "inventory" && <a href="#/admin/settings">Chính sách giữ hàng, hạn dùng và tồn tối thiểu</a>}
    {kind === "settings" && <InventoryPolicy {...props} />}</Panel>;
}

type Stocktake = {id:string;code:string;state:string;version:number;items:({batch_id:string;sku:string;supplier_lot:string;system_quantity:number;counted:number|null;reason:string|null;difference:number|null;current_quantity:number;batch_version:number;current_batch_version:number})[]};
export function StocktakePage(props: InventoryProps) {
  const {token,revision,action}=props; const [q,setQ]=useState(""); const [offset,setOffset]=useState(0); const [selected,setSelected]=useState(""); const [checked,setChecked]=useState<string[]>([]); const [reason,setReason]=useState("");
  const sessions=useStore<Result<Row>>(`staff/inventory/stocktakes?q=${encodeURIComponent(q)}&offset=${offset}`,token,revision);
  const batches=useStore<Result<Row>>(`staff/inventory/batches?q=${encodeURIComponent(q)}&offset=${offset}`,token,revision);
  const detail=useStore<Stocktake>(selected?`staff/inventory/stocktakes/${selected}`:"",token,revision);
  return <><Panel title="Kiểm kê có duyệt"><p>Mốc hệ thống theo lô được chụp khi tạo phiên. Phát sinh giữ/nhả/nhập/xuất sau mốc sẽ yêu cầu kiểm lại. Chỉ movement điều chỉnh sau duyệt mới đổi tồn.</p>
    <label>Tìm mã kiểm kê hoặc SKU/lô<input value={q} onChange={e=>{setQ(e.target.value);setOffset(0);}} /></label><Load result={sessions}>{d=><><InventoryTable rows={d.items} select={r=>setSelected(String(r.id))} /><Pager offset={offset} more={d.has_more} set={setOffset}/></>}</Load></Panel>
    <Panel title="Tạo phiên kiểm kê"><Load result={batches}>{d=><><div className="retail-form">{d.items.map(b=><label key={String(b.id)}><input type="checkbox" checked={checked.includes(String(b.id))} onChange={e=>setChecked(old=>e.target.checked?[...old,String(b.id)]:old.filter(id=>id!==b.id))}/>{String(b.sku)} · {String(b.supplier_lot)} · trong kho {String(b.on_hand)}</label>)}</div><Pager offset={offset} more={d.has_more} set={setOffset}/></>}</Load>
    <form className="retail-form" onSubmit={async e=>{e.preventDefault();const form=e.currentTarget; if(await action("staff/inventory/stocktakes",json({code:new FormData(form).get("code"),batches:checked}))){setChecked([]);form.reset();}}}><label>Mã kiểm kê<input name="code" required maxLength={40}/></label><p>Đã chọn {checked.length} lô</p><button disabled={!checked.length}>Chụp mốc và tạo phiên</button></form></Panel>
    {selected&&<Load result={detail}>{d=><Panel title={`Phiên ${d.code}`}><p>{d.state} · phiên bản {d.version}</p><InventoryTable rows={d.items}/>
      {d.state==="draft"&&<form key={d.version} className="retail-form" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);await action(`staff/inventory/stocktakes/${d.id}/counts`,json({version:d.version,items:d.items.map(i=>({batch_id:i.batch_id,counted:Number(f.get(`${i.batch_id}-counted`)),reason:f.get(`${i.batch_id}-reason`)}))},"PUT"));}}>
        {d.items.map(i=><fieldset key={i.batch_id}><legend>{i.sku} · {i.supplier_lot} · hệ thống {i.system_quantity}</legend><label>Đếm thực tế<input name={`${i.batch_id}-counted`} type="number" min={0} max={1000000} required defaultValue={i.counted??""}/></label><label>Lý do / biên bản đếm<input name={`${i.batch_id}-reason`} required maxLength={240} defaultValue={i.reason??""}/></label></fieldset>)}<button>Lưu số đếm</button></form>}
      <label>Lý do từ chối<input value={reason} onChange={e=>setReason(e.target.value)} maxLength={240}/></label><div className="admin-actions">
        {d.state==="draft"&&<button disabled={d.items.some(i=>i.counted===null)} onClick={()=>action(`staff/inventory/stocktakes/${d.id}/actions/submit`,json({version:d.version}))}>Trình kiểm kê</button>}
        {d.state==="submitted"&&<><button onClick={()=>action(`staff/inventory/stocktakes/${d.id}/actions/approve`,json({version:d.version}))}>Duyệt điều chỉnh tồn</button><button disabled={!reason.trim()} onClick={()=>action(`staff/inventory/stocktakes/${d.id}/actions/reject`,json({version:d.version,reason}))}>Từ chối kiểm kê</button></>}
      </div></Panel>}</Load>}</>;
}

type InventoryMetrics={stocked_skus:number;out_skus:number;low_skus:number;near_batches:number;expired_batches:number;verified_value_vnd:string|null;uncosted_skus:number;pending_purchases:number;receipts:number;adjustments:number;expiry_days:number;as_of:string;scope:string;limitations:string;units:{stock_unit:string;on_hand:number;reserved:number;available:number;sellable:number;uncosted_quantity:number}[]};
export function InventoryAnalytics(props: InventoryProps) {
  const metrics=useStore<InventoryMetrics>("staff/inventory/analytics",props.token,props.revision);
  return <Load result={metrics}>{d=><><Panel title="Inventory Analytics"><p>{d.scope} · {formatDate(d.as_of)}</p><p>{d.limitations}</p><div className="admin-metrics">
    {([ ["SKU có tồn",d.stocked_skus,"inventory"],["SKU hết hàng",d.out_skus,"inventory?issue=out"],["SKU dưới ngưỡng",d.low_skus,"inventory?issue=low"],[`Lô cận hạn ${d.expiry_days} ngày`,d.near_batches,"expiry?state=near"],["Lô hết hạn",d.expired_batches,"expiry?state=expired"],["PO đang chờ",d.pending_purchases,"purchases"],["Phiếu nhận",d.receipts,"receipts"],["Movement điều chỉnh",d.adjustments,"movements"],["SKU thiếu giá vốn",d.uncosted_skus,"inventory"] ] as [string,number,string][]).map(([name,value,path])=><a key={name} href={`#/admin/${path}`}><Metric label={name} note="PostgreSQL retail · mở bản ghi liên quan" value={value.toLocaleString("vi-VN")}/></a>)}
    <Metric label="Giá trị có giá vốn VND" note="Chỉ phần tồn có giá vốn chứng từ" value={d.verified_value_vnd===null?"Chưa có dữ liệu":BigInt(d.verified_value_vnd).toLocaleString("vi-VN")}/></div></Panel>
    {d.units.map(u=><Panel key={u.stock_unit} title={`Số lượng theo đơn vị: ${u.stock_unit}`}><InventoryTable rows={[u]}/><Chart label={`Số lượng tồn ${u.stock_unit}`} option={{tooltip:{trigger:"axis"},xAxis:{type:"category",data:["Trong kho","Đang giữ","Khả dụng","Đủ bán"]},yAxis:{type:"value",min:0},series:[{type:"bar",data:[u.on_hand,u.reserved,u.available,u.sellable],itemStyle:{color:"#275394"}}]}}/></Panel>)}
    <Panel title="Báo cáo và đối soát"><p>SQL và quy tắc tính chỉ số. Mỗi cảnh báo có owner, bằng chứng và hành động. Không có dự báo hoặc tự đặt mua.</p><button onClick={()=>props.action("staff/agents/inventory/run",json({key:crypto.randomUUID()}))}>Chạy Inventory Agent</button><a href="#/admin/approvals">Duyệt báo cáo đúng phiên bản</a></Panel></>}</Load>;
}

export function InventoryPolicy(props: InventoryProps) {
  const policy = useStore<{ version: number; hold_minutes: number; expiry_days: number }>("staff/inventory/policy", props.token, props.revision); const [product, setProduct] = useState<Product | null>(null);
  return <><h3>Chính sách cửa hàng</h3><Load result={policy}>{p => <form key={p.version} className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await props.action("staff/inventory/policy", json({ version: p.version, hold_minutes: Number(f.get("hold_minutes")), expiry_days: Number(f.get("expiry_days")) }, "PUT")); }}>
    <label>Thời hạn giữ (phút)<input name="hold_minutes" type="number" min={1} max={1440} defaultValue={p.hold_minutes} required /></label><label>Ngưỡng cận hạn (ngày)<select name="expiry_days" defaultValue={p.expiry_days}>{[7, 15, 30].map(n => <option key={n}>{n}</option>)}</select></label><button>Lưu chính sách</button></form>}</Load>
    <button onClick={() => props.action("staff/inventory/expire", json({}))}>Giải phóng giữ hàng quá hạn</button><h3>Chính sách SKU</h3><ProductPicker token={props.token} choose={setProduct} />
    {product && <form key={product.id} className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await props.action(`staff/inventory/products/${product.id}/policy`, json({ expiry_required: f.get("expiry_required") === "on", stock_unit: f.get("stock_unit"), minimum_stock: Number(f.get("minimum_stock")), evidence: f.get("evidence") }, "PUT")); }}><p>{product.sku}</p>
      <label><input name="expiry_required" type="checkbox" defaultChecked={product.expiry_required} /> Bắt buộc hạn sử dụng</label><label>Đơn vị tồn<input name="stock_unit" defaultValue={product.stock_unit} required /></label><label>Tồn tối thiểu<input name="minimum_stock" type="number" min={0} defaultValue={product.minimum_stock} required /></label><label>Căn cứ phân loại<input name="evidence" required maxLength={240} /></label><button>Lưu chính sách SKU</button></form>}</>;
}
