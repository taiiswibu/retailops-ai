import { useState, type FormEvent } from "react";
import { Panel, Empty } from "./components";
import { Load } from "./RetailStore";
import { useStore, json, type Result, type Product } from "./storeApi";

export type InventoryProps = { token: string; revision: number; action: (path: string, init: RequestInit) => Promise<boolean> };
type Row = Record<string, unknown>;
type Supplier = { id: string; code: string; name: string; contact: string; address: string; tax_code: string; website: string | null; terms: string; active: boolean; version: number };
export function InventoryTable({ rows, select }: { rows: Row[]; select?: (row: Row) => void }) {
  if (!rows.length) return <Empty>Chưa có dữ liệu.</Empty>;
  const keys = Object.keys(rows[0]).filter(k => !["fingerprint"].includes(k));
  return <div className="admin-table-wrap"><table className="admin-table"><thead><tr>{keys.map(k => <th key={k}>{k}</th>)}{select && <th>Chi tiết</th>}</tr></thead>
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
