import { useState, type FormEvent } from "react";
import { Panel, Empty } from "./components";
import { Load } from "./RetailStore";
import { useStore, json, type Result, type Product } from "./storeApi";

export type InventoryProps = { token: string; revision: number; action: (path: string, init: RequestInit) => Promise<boolean> };
type PurchaseItem = { id: string; product_id: string; sku: string; ordered: number; received: number; unit_cost_vnd: number; expiry_required: boolean };
type Purchase = { id: string; code: string; status: string; version: number; total_vnd: number; document: string; items: PurchaseItem[]; receipts: Row[] };
type Row = Record<string, unknown>;
type Supplier = { id: string; code: string; name: string; contact: string; address: string; tax_code: string; website: string | null; terms: string; active: boolean; version: number };
const columnLabels: Record<string, string> = {sku:"SKU",code:"Mã",name:"Tên",contact:"Liên hệ",address:"Địa chỉ",tax_code:"Mã số thuế",website:"Website",terms:"Điều khoản",active:"Hoạt động",version:"Phiên bản",created_at:"Ngày tạo",status:"Trạng thái",expected_on:"Dự kiến nhận",notes:"Ghi chú",document:"Chứng từ",created_by:"Người tạo",approved_by:"Người duyệt",supplier:"Nhà cung cấp",total_vnd:"Tổng VND",ordered:"Đặt",received:"Đã nhận",accepted:"Chấp nhận",rejected:"Từ chối",unit_cost_vnd:"Giá nhập VND",supplier_lot:"Mã lô",source_evidence:"Chứng từ nguồn",received_at:"Ngày nhận",manufactured_on:"Ngày sản xuất",expires_on:"Hạn dùng",on_hand:"Trong kho",reserved:"Đang giữ",available:"Khả dụng",sellable:"Đủ điều kiện bán",stock_unit:"Đơn vị",minimum_stock:"Tối thiểu",expiry_required:"Bắt buộc hạn",verified_value_vnd:"Giá trị có giá vốn VND",uncosted_quantity:"Lượng thiếu giá vốn",kind:"Loại giao dịch",quantity:"Số lượng",evidence:"Bằng chứng",actor:"Người thực hiện",action:"Hành động",detail:"Chi tiết",confirmed_at:"Ngày xác nhận"};
export function InventoryTable({ rows, select }: { rows: Row[]; select?: (row: Row) => void }) {
  if (!rows.length) return <Empty>Chưa có dữ liệu.</Empty>;
  const keys = Object.keys(rows[0]).filter(k => !["fingerprint","id","product_id","supplier_id","purchase_id","receipt_item_id","purchase_item_id","order_id","batch_id","legacy"].includes(k));
  keys.sort((a,b) => (["sku","code","name","supplier","supplier_lot"].includes(a) ? 0 : 1) - (["sku","code","name","supplier","supplier_lot"].includes(b) ? 0 : 1));
  return <div className="admin-table-wrap"><table className="admin-table"><thead><tr>{keys.map(k => <th key={k}>{columnLabels[k] || k}</th>)}{select && <th>Chi tiết</th>}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={String(row.id ?? i)}>{keys.map(k => <td key={k}>{row[k] == null ? "Chưa có dữ liệu" : typeof row[k] === "object" ? JSON.stringify(row[k]) : String(row[k])}</td>)}
      {select && <td><button onClick={() => select(row)}>Mở</button></td>}</tr>)}</tbody></table></div>;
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
  const products = useStore<Result<Product>>("staff/products?limit=100", token, revision);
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
      <form className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await action(`staff/inventory/suppliers/${d.id}/products`, json({ product_id: f.get("product_id"), evidence: f.get("evidence") })); }}>
        <label>SKU nguồn<select name="product_id" required><option value="">Chọn SKU</option>{products.data?.items.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.name_vi || p.name}</option>)}</select></label>
        <label>Bằng chứng xác nhận cung cấp<input name="evidence" required maxLength={240} /></label><button>Xác nhận liên kết SKU</button></form>
      <h3>Lịch sử nhập hàng</h3><InventoryTable rows={d.purchases ?? []} /><h3>Audit</h3><InventoryTable rows={d.audit} /></Panel>}</Load>}</>;
}

export function ProductPicker({ token, choose }: { token: string; choose: (p: Product) => void }) {
  const [q, setQ] = useState(""); const products = useStore<Result<Product>>(`staff/products?q=${encodeURIComponent(q)}&limit=20`, token);
  return <div className="retail-form"><label>Quét barcode hoặc tìm SKU<input value={q} maxLength={100} placeholder="Máy quét bàn phím hoặc nhập thủ công" onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); const p = products.data?.items.find(p => p.barcode === q || p.sku === q); if (p) choose(p); } }} /></label>
    <Load result={products}>{d => d.items.length ? <label>Chọn sản phẩm<select aria-label="Chọn sản phẩm" value="" onChange={e => { const p = d.items.find(p => p.id === e.target.value); if (p) choose(p); }}><option value="">Chọn SKU đã xác minh</option>{d.items.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.name_vi || p.name}</option>)}</select></label> : <Empty>Không tìm thấy SKU; kiểm lại mã nguồn.</Empty>}</Load></div>;
}

export function PurchasePage(props: InventoryProps) {
  const { token, revision, action } = props;
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [offset, setOffset] = useState(0); const [selected, setSelected] = useState("");
  const [lines, setLines] = useState<{ product_id: string; sku: string; ordered: number; unit_cost_vnd: number | "" }[]>([]); const [reason, setReason] = useState("");
  const records = useStore<Result<Row>>(`staff/inventory/purchases?q=${encodeURIComponent(q)}&offset=${offset}${status ? `&status=${status}` : ""}`, token, revision);
  const suppliers = useStore<Result<Supplier>>("staff/inventory/suppliers?active=true&limit=100", token, revision);
  const detail = useStore<Purchase>(selected ? `staff/inventory/purchases/${selected}` : "", token, revision);
  return <><Panel title="Đơn nhập hàng"><div className="admin-actions"><label>Tìm đơn hoặc nhà cung cấp<input value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} /></label>
    <label>Trạng thái<select value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }}><option value="">Tất cả</option>{["draft", "submitted", "approved", "partially_received", "received", "rejected", "cancelled"].map(s => <option key={s}>{s}</option>)}</select></label></div>
    <Load result={records}>{d => <><InventoryTable rows={d.items} select={r => setSelected(String(r.id))} /><Pager offset={offset} more={d.has_more} set={setOffset} /></>}</Load></Panel>
    <Panel title="Tạo đơn nhập"><p>Liên kết SKU với nhà cung cấp bằng chứng xác nhận trước. Duyệt đơn chưa làm tăng tồn.</p>
      <ProductPicker token={token} choose={p => setLines(old => old.some(l => l.product_id === p.id) ? old : [...old, { product_id: p.id, sku: p.sku, ordered: 1, unit_cost_vnd: "" }])} />
      <form className="retail-form" onSubmit={async e => { e.preventDefault(); const form = e.currentTarget; const f = new FormData(form); if (await action("staff/inventory/purchases", json({ code: f.get("code"), supplier_id: f.get("supplier_id"), expected_on: f.get("expected_on") || null, document: f.get("document"), notes: f.get("notes"), items: lines.map(({ product_id, ordered, unit_cost_vnd }) => ({ product_id, ordered, unit_cost_vnd })) }))) { setLines([]); form.reset(); } }}>
        <label>Mã đơn nhập<input name="code" required maxLength={40} /></label>
        <label>Nhà cung cấp<select name="supplier_id" required><option value="">Chọn nhà cung cấp</option>{suppliers.data?.items.map(s => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}</select></label>
        <label>Ngày dự kiến nhận<input name="expected_on" type="date" /></label><label>Chứng từ thỏa thuận<input name="document" required maxLength={240} /></label><label>Ghi chú<textarea name="notes" maxLength={2000} /></label>
        {lines.map((line, i) => <fieldset key={line.product_id}><legend>{line.sku}</legend><label>Số lượng đặt<input aria-label={`Số lượng ${line.sku}`} type="number" min={1} max={1000000} required value={line.ordered} onChange={e => setLines(old => old.map((l, j) => j === i ? { ...l, ordered: Number(e.target.value) } : l))} /></label>
          <label>Đơn giá nhập VND<input aria-label={`Giá nhập ${line.sku}`} type="number" min={1} max={9999999999} required value={line.unit_cost_vnd} onChange={e => setLines(old => old.map((l, j) => j === i ? { ...l, unit_cost_vnd: e.target.value ? Number(e.target.value) : "" } : l))} /></label><button type="button" onClick={() => setLines(old => old.filter((_, j) => j !== i))}>Bỏ SKU</button></fieldset>)}
        <button disabled={!lines.length}>Lưu đơn nháp</button></form></Panel>
    {selected && <Load result={detail}>{p => <Panel title={`Đơn ${p.code}`}><p>{p.status} · phiên bản {p.version} · {p.total_vnd.toLocaleString("vi-VN")} VND · {p.document}</p><InventoryTable rows={p.items} />
      <label>Lý do từ chối hoặc hủy<input value={reason} onChange={e => setReason(e.target.value)} maxLength={240} /></label><div className="admin-actions">
        {([ ["submit", "Trình duyệt", ["draft", "rejected"]], ["approve", "Duyệt đơn nhập", ["submitted"]], ["reject", "Từ chối", ["submitted"]], ["cancel", "Hủy đơn nhập", ["draft", "submitted", "approved", "rejected"]] ] as [string, string, string[]][]).filter(([, , states]) => states.includes(p.status)).map(([a, title]) => <button key={a} disabled={["reject", "cancel"].includes(a) && !reason.trim()} onClick={() => action(`staff/inventory/purchases/${p.id}/actions/${a}`, json({ version: p.version, reason: reason || null }))}>{title}</button>)}
      </div><h3>Phiếu nhận</h3><InventoryTable rows={p.receipts} />{["approved", "partially_received"].includes(p.status) && <ReceiptForm key={`${p.id}-${p.version}`} purchase={p} {...props} />}</Panel>}</Load>}</>;
}

function ReceiptForm({ purchase, action }: InventoryProps & { purchase: Purchase }) {
  const [key] = useState(crypto.randomUUID());
  return <><h3>Nhận hàng theo lô</h3><p>Hàng từ chối không tăng tồn; giá nhập phải khớp PO.</p><form className="retail-form" onSubmit={async e => {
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
  const [q, setQ] = useState(""); const [offset, setOffset] = useState(0); const [state, setState] = useState(kind === "expiry" ? "near" : "all"); const [selected, setSelected] = useState<Row | null>(null);
  const api = kind === "inventory" ? "balances" : kind === "expiry" ? "batches" : kind;
  const records = useStore<Result<Row>>(`staff/inventory/${api}?q=${encodeURIComponent(q)}&offset=${offset}${api === "batches" ? `&state=${state}` : ""}`, props.token, props.revision);
  const receipt = useStore<Row & { items: Row[] }>(selected && api === "receipts" ? `staff/inventory/receipts/${selected.id}` : "", props.token, props.revision);
  return <Panel title={{ inventory: "Tồn kho theo SKU và đơn vị", batches: "Lô hàng · FEFO", expiry: "Hạn sử dụng theo chính sách cửa hàng", receipts: "Phiếu nhận hàng", movements: "Sổ nhập xuất tồn" }[kind] || kind}>
    <div className="admin-actions"><label>Tìm SKU, mã lô hoặc chứng từ<input value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} /></label>
      {api === "batches" && <label>Bộ lọc lô<select value={state} onChange={e => { setState(e.target.value); setOffset(0); }}>{[ ["all", "Tất cả"], ["near", "Cận hạn"], ["expired", "Hết hạn"], ["valid", "Còn hạn"], ["stocked", "Có hàng"], ["empty", "Hết hàng"] ].map(([v, title]) => <option key={v} value={v}>{title}</option>)}</select></label>}<a href="#/admin/purchases">Nhận hàng từ đơn nhập</a></div>
    <p>Available = on-hand − reserved. Sellable loại lô hết hạn/bị khóa/thiếu hạn bắt buộc. Giá vốn trống không được tính thành giá trị tồn đã xác minh.</p>
    <Load result={records}>{d => <><InventoryTable rows={d.items} select={setSelected} /><Pager offset={offset} more={d.has_more} set={setOffset} /></>}</Load>
    {selected && api === "receipts" && <Load result={receipt}>{d => <InventoryTable rows={d.items} />}</Load>}
    {selected && api !== "receipts" && <><h3>Chi tiết bản ghi</h3><InventoryTable rows={[selected]} /><a href={`#/admin/catalog?q=${encodeURIComponent(String(selected.sku || ""))}`}>Mở SKU và giá bán</a></>}
    {kind === "inventory" && <InventoryPolicy {...props} />}</Panel>;
}

function InventoryPolicy(props: InventoryProps) {
  const policy = useStore<{ version: number; hold_minutes: number; expiry_days: number }>("staff/inventory/policy", props.token, props.revision); const [product, setProduct] = useState<Product | null>(null);
  return <><h3>Chính sách cửa hàng</h3><Load result={policy}>{p => <form key={p.version} className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await props.action("staff/inventory/policy", json({ version: p.version, hold_minutes: Number(f.get("hold_minutes")), expiry_days: Number(f.get("expiry_days")) }, "PUT")); }}>
    <label>Thời hạn giữ (phút)<input name="hold_minutes" type="number" min={1} max={1440} defaultValue={p.hold_minutes} required /></label><label>Ngưỡng cận hạn (ngày)<select name="expiry_days" defaultValue={p.expiry_days}>{[7, 15, 30].map(n => <option key={n}>{n}</option>)}</select></label><button>Lưu chính sách</button></form>}</Load>
    <button onClick={() => props.action("staff/inventory/expire", json({}))}>Giải phóng giữ hàng quá hạn</button><h3>Chính sách SKU</h3><ProductPicker token={props.token} choose={setProduct} />
    {product && <form key={product.id} className="retail-form" onSubmit={async e => { e.preventDefault(); const f = new FormData(e.currentTarget); await props.action(`staff/inventory/products/${product.id}/policy`, json({ expiry_required: f.get("expiry_required") === "on", stock_unit: f.get("stock_unit"), minimum_stock: Number(f.get("minimum_stock")), evidence: f.get("evidence") }, "PUT")); }}><p>{product.sku}</p>
      <label><input name="expiry_required" type="checkbox" defaultChecked={product.expiry_required} /> Bắt buộc hạn sử dụng</label><label>Đơn vị tồn<input name="stock_unit" defaultValue={product.stock_unit} required /></label><label>Tồn tối thiểu<input name="minimum_stock" type="number" min={0} defaultValue={product.minimum_stock} required /></label><label>Căn cứ phân loại<input name="evidence" required maxLength={240} /></label><button>Lưu chính sách SKU</button></form>}</>;
}
