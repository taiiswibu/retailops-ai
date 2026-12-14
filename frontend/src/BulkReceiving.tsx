import { useState } from "react";
import { store, json } from "./storeApi";
import type { InventoryProps } from "./InventoryAdmin";

type Source = Record<string, string | number | boolean | null>;
type Line = { row: number; data: Source; identityErrors: string[]; selected: boolean; actual: string };
type Purchase = { id: string; code: string; version: number; status: string; items: { product_id: string; sku: string }[] };
type Batch = { po: Purchase; lines: Line[]; document: string; preview?: { valid: boolean; digest: string; errors: { row: number; message: string }[] } };
const columns = ["sku", "barcode", "stock_unit", "received", "accepted", "rejected", "supplier_lot", "manufactured_on", "expires_on", "unit_cost_vnd"];
const text = (line: Line, key: string) => String(line.data[key] ?? "").trim();
const number = (line: Line, key: string) => Number(line.data[key]);
const fake = /^(SIM(?:ULATED)?|TEST|DEMO|MOCK|FIXTURE|EXAMPLE)(\b|[-_])/i;

function errors(line: Line) {
  const d = line.data; const found = [...line.identityErrors];
  for (const key of ["Nhà cung cấp", "Tên nhà cung cấp", "Bằng chứng liên kết SKU", "Mã lô", "Hạn sử dụng", "Chứng từ"])
    if (!text(line, key)) found.push(`Thiếu ${key}`);
  if (!/^[A-Z0-9][A-Z0-9._-]{0,39}$/.test(text(line, "Nhà cung cấp"))) found.push("Mã nhà cung cấp sai định dạng");
  if (!Number.isSafeInteger(number(line, "Giá nhập VND")) || number(line, "Giá nhập VND") < 1) found.push("Giá nhập phải là VND nguyên dương");
  if (!Number.isSafeInteger(number(line, "Số lượng nhập")) || number(line, "Số lượng nhập") < 1 || number(line, "Số lượng nhập") > 1000000) found.push("Số lượng nhập không hợp lệ");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text(line, "Hạn sử dụng")) || text(line, "Hạn sử dụng") <= new Date().toISOString().slice(0,10)) found.push("Hạn sử dụng phải ở tương lai (YYYY-MM-DD)");
  if (text(line, "Mã lô").length > 120 || text(line, "Chứng từ").length > 240 || text(line, "Bằng chứng liên kết SKU").length > 240) found.push("Trường chứng từ hoặc mã lô quá dài");
  if (["Nhà cung cấp", "Tên nhà cung cấp", "Bằng chứng liên kết SKU", "Mã lô", "Chứng từ"].some(key => fake.test(text(line,key)))) found.push("Dữ liệu mẫu/mô phỏng không được nhập LIVE");
  if (!d["Mã sản phẩm"] || !d["SKU"]) found.push("Thiếu định danh SKU");
  return found;
}

function receiptCsv(lines: Line[]) {
  const escape = (value: string | number) => `"${String(value).replaceAll('"', '""')}"`;
  const rows = lines.filter(line => Number(line.actual) > 0).map(line => {
    const values = [text(line,"SKU"),text(line,"Barcode"),text(line,"Đơn vị bán/tồn"),line.actual,line.actual,"0",text(line,"Mã lô"),"",text(line,"Hạn sử dụng"),text(line,"Giá nhập VND")];
    return values.map(escape).join(",");
  });
  return [columns.join(","), ...rows].join("\r\n") + "\r\n";
}

export function BulkReceiving({ token }: InventoryProps) {
  const [lines, setLines] = useState<Line[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [bulk, setBulk] = useState({ supplier: "", name: "", evidence: "", document: "", cost:"", quantity:"", lot:"", expiry:"" });
  const valid = lines.filter(line => errors(line).length === 0);
  const chosen = valid.filter(line => line.selected);
  const batchInvalid = batches.some(batch => batch.lines.some(item => errors(lines.find(line => line.row === item.row) || item).length > 0));
  const update = (row: number, key: string, value: string) => {
    setLines(old => old.map(line => line.row === row ? { ...line, data: { ...line.data, [key]: value }, actual:key === "Số lượng nhập" ? value : line.actual, selected: false } : line));
    setBatches(old => old.map(batch => ({...batch,preview:undefined})));
  };
  async function download() {
    try {
      const response = await fetch("/api/v1/store/staff/inventory/bulk/template", { credentials: "same-origin" });
      if (!response.ok) throw Error("Chưa tải được mẫu; kiểm tra phiên Admin.");
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = "retailops-live-receiving.xlsx"; anchor.click();
      URL.revokeObjectURL(url);
    } catch (error) { setMessage((error as Error).message); }
  }
  async function upload(file?: File) {
    if (!file) return;
    if (file.size > 1_000_000) { setMessage("Tệp vượt 1 MB."); return; }
    setBusy(true); setMessage(""); setBatches([]);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = ""; for (const byte of bytes) binary += String.fromCharCode(byte);
      const parsed = await store<{ items: { row: number; data: Source; errors: string[] }[] }>("staff/inventory/bulk/upload", json({ filename: file.name, content_base64: btoa(binary) }), token);
      setLines(parsed.items.map(item => ({ row: item.row, data: item.data, identityErrors: item.errors, selected: false, actual: String(item.data["Số lượng nhập"] ?? "") })));
      setMessage(`Đã đọc ${parsed.items.length} dòng; sửa lỗi rồi chọn các dòng hợp lệ.`);
    } catch (error) { setMessage((error as Error).message); } finally { setBusy(false); }
  }
  async function create() {
    if (!chosen.length || batches.length || busy) return;
    setBusy(true); setMessage("");
    try {
      const bySupplier = new Map<string, { id: string; name: string }>();
      for (const code of [...new Set(chosen.map(line => text(line,"Nhà cung cấp")))]) {
        const names = [...new Set(chosen.filter(line => text(line,"Nhà cung cấp") === code).map(line => text(line,"Tên nhà cung cấp")))];
        if (names.length !== 1) throw Error(`Tên nhà cung cấp ${code} không nhất quán.`);
        const found = await store<{items:{id:string;code:string;name:string}[]}>(`staff/inventory/suppliers?q=${encodeURIComponent(code)}&limit=100`, {}, token);
        const prior = found.items.find(item => item.code === code);
        if (prior && prior.name !== names[0]) throw Error(`Mã nhà cung cấp ${code} đang gắn tên khác.`);
        const supplier = prior || await store<{id:string;code:string;name:string}>("staff/inventory/suppliers", json({code,name:names[0]}), token);
        bySupplier.set(code, supplier);
      }
      for (const line of chosen) {
        const id = text(line,"Mã sản phẩm"); const supplier = bySupplier.get(text(line,"Nhà cung cấp"))!;
        await store(`staff/inventory/suppliers/${supplier.id}/products`, json({ product_id:id, evidence:text(line,"Bằng chứng liên kết SKU") }), token);
        await store(`staff/inventory/products/${id}/policy`, json({ expiry_required:true, stock_unit:text(line,"Đơn vị bán/tồn"), minimum_stock:0,
          evidence:`Chính sách hạn dùng theo chứng từ ${text(line,"Chứng từ")}` }, "PUT"), token);
      }
      const groups = new Map<string, Line[]>();
      for (const line of chosen) { const key = `${text(line,"Nhà cung cấp")}\u0000${text(line,"Chứng từ")}`; groups.set(key, [...(groups.get(key) || []), line]); }
      let index = 0;
      for (const [key, group] of groups) for (let start = 0; start < group.length; start += 100) {
        const chunk = group.slice(start,start+100); const [code,document] = key.split("\u0000");
        const po = await store<Purchase>("staff/inventory/purchases", json({ code:`BULK-${Date.now().toString(36).toUpperCase()}-${++index}`, supplier_id:bySupplier.get(code)!.id,
          document, notes:"Nhập hàng loạt từ Admin LIVE", items:chunk.map(line => ({ product_id:text(line,"Mã sản phẩm"), ordered:number(line,"Số lượng nhập"), unit_cost_vnd:number(line,"Giá nhập VND") })) }), token);
        setBatches(old => [...old, {po,lines:chunk,document}]);
      }
      setMessage("Đã tạo PO nháp. Kiểm danh sách rồi trình duyệt.");
    } catch (error) { setMessage(`Dừng tại bước lỗi: ${(error as Error).message}. Kiểm PO đã tạo trước khi làm lại.`); }
    finally { setBusy(false); }
  }
  async function transition(action: "submit" | "approve") {
    setBusy(true); setMessage("");
    try {
      for (const batch of batches) {
        if (batch.po.status === (action === "submit" ? "draft" : "submitted")) {
          const po = await store<Purchase>(`staff/inventory/purchases/${batch.po.id}/actions/${action}`, json({version:batch.po.version}),token);
          setBatches(old => old.map(item => item.po.id === po.id ? {...item,po} : item));
        }
      }
      setMessage(action === "submit" ? "Đã trình các PO nháp." : "Đã duyệt các PO đã trình.");
    } catch (error) { setMessage(`Lô dừng tại PO lỗi: ${(error as Error).message}`); } finally { setBusy(false); }
  }
  async function preview() {
    setBusy(true); setMessage("");
    try {
      for (const batch of batches) if (batch.po.status === "approved" || batch.po.status === "partially_received") {
        const current = batch.lines.map(item => lines.find(line => line.row === item.row) || item);
        for (const line of current) if (!Number.isSafeInteger(Number(line.actual)) || Number(line.actual) < 0 || Number(line.actual) > number(line,"Số lượng nhập"))
          throw Error(`Dòng ${line.row}: số thực nhận phải từ 0 đến số đã đặt.`);
        const result = await store<NonNullable<Batch["preview"]>>(`staff/inventory/purchases/${batch.po.id}/receipt-import/preview`,json({ content:receiptCsv(current), document:batch.document }),token);
        setBatches(old => old.map(item => item.po.id === batch.po.id ? {...item,preview:result} : item));
      }
      setMessage("Đã xem trước phiếu nhận; xử lý mọi lỗi từng dòng trước khi xác nhận.");
    } catch (error) { setMessage((error as Error).message); } finally { setBusy(false); }
  }
  async function receive() {
    if (!batches.length || batches.some(batch => batch.po.status !== "received" && !batch.preview?.valid)) return;
    setBusy(true); setMessage("");
    try {
      for (const batch of batches) {
        if (batch.po.status === "received") continue;
        const current = batch.lines.map(item => lines.find(line => line.row === item.row) || item);
        await store(`staff/inventory/purchases/${batch.po.id}/receipt-import/confirm`, json({content:receiptCsv(current),document:batch.document,expected_digest:batch.preview!.digest}),token);
        const po = await store<Purchase>(`staff/inventory/purchases/${batch.po.id}`,{},token);
        setBatches(old => old.map(item => item.po.id === po.id ? {...item,po,preview:undefined} : item));
      }
      setMessage("Đã xác nhận phiếu nhận. Tồn và nút mua được tính lại từ ledger theo giá bán hợp lệ.");
    } catch (error) { setMessage(`Dừng tại phiếu lỗi: ${(error as Error).message}. Phiếu đã xác nhận trước đó vẫn được giữ.`); }
    finally { setBusy(false); }
  }
  return <section className="retail-panel" aria-label="Nhập hàng loạt LIVE"><h2>Nhập hàng loạt · LIVE</h2>
    <p>Chỉ nhập hàng có chứng từ thật. Mẫu có toàn bộ SKU hiện hành; mỗi PO tối đa 100 dòng. Dòng thiếu giá nhập, số lượng, lô, hạn, nhà cung cấp hoặc chứng từ không được chọn.</p>
    <div className="admin-actions"><button type="button" onClick={download}>Tải mẫu Excel SKU LIVE</button>
      <label>Upload Excel hoặc CSV<input type="file" accept=".xlsx,.csv" disabled={busy || batches.length > 0} onChange={event => void upload(event.target.files?.[0])}/></label></div>
    {lines.length > 0 && <><h3>Chỉnh sửa hàng loạt</h3><div className="admin-actions">
      {([ ["supplier","Mã nhà cung cấp"], ["name","Tên nhà cung cấp"], ["evidence","Bằng chứng liên kết"], ["document","Chứng từ"],
        ["cost","Giá nhập VND"], ["quantity","Số lượng nhập"], ["lot","Mã lô"], ["expiry","Hạn sử dụng"] ] as const).map(([key,label]) =>
        <label key={key}>{label}<input type={key==="expiry"?"date":key==="cost"||key==="quantity"?"number":"text"} value={bulk[key]} onChange={event => setBulk(old => ({...old,[key]:event.target.value}))}/></label>)}
      <button type="button" disabled={busy || batches.length>0} onClick={() => setLines(old => old.map(line => ({...line,data:{...line.data,
        ...(bulk.supplier ? {"Nhà cung cấp":bulk.supplier}:{}), ...(bulk.name ? {"Tên nhà cung cấp":bulk.name}:{}),
        ...(bulk.evidence ? {"Bằng chứng liên kết SKU":bulk.evidence}:{}), ...(bulk.document ? {"Chứng từ":bulk.document}:{}),
        ...(bulk.cost ? {"Giá nhập VND":bulk.cost}:{}), ...(bulk.quantity ? {"Số lượng nhập":bulk.quantity}:{}),
        ...(bulk.lot ? {"Mã lô":bulk.lot}:{}), ...(bulk.expiry ? {"Hạn sử dụng":bulk.expiry}:{}),
      },actual:bulk.quantity || line.actual,selected:false})))}>Áp dụng cho {lines.length} dòng</button></div>
      <p>{lines.length} dòng · {valid.length} hợp lệ · {chosen.length} đã chọn.</p>
      <div className="admin-actions"><button type="button" disabled={!valid.length || busy || batches.length>0} onClick={() => setLines(old => old.map(line => ({...line,selected:errors(line).length===0})))}>Chọn tất cả hợp lệ</button>
        <button type="button" disabled={!chosen.length || busy || batches.length>0} onClick={() => void create()}>Tạo PO hàng loạt ({chosen.length} SKU)</button></div>
      <div className="table-region" style={{maxHeight:480,overflow:"auto"}}><table className="admin-table"><thead><tr><th>Chọn</th><th>Dòng / SKU</th><th>Sản phẩm / quy cách / giá bán</th><th>Nhà cung cấp</th><th>Giá nhập</th><th>Đặt / thực nhận</th><th>Mã lô</th><th>Hạn dùng</th><th>Chứng từ</th><th>Validation</th></tr></thead><tbody>
        {lines.map(line => { const issue = errors(line); return <tr key={line.row}><td><input type="checkbox" aria-label={`Chọn dòng ${line.row}`} checked={line.selected && !issue.length} disabled={!!issue.length || busy || batches.length>0} onChange={event => setLines(old => old.map(item => item.row===line.row ? {...item,selected:event.target.checked}:item))}/></td>
          <td>{line.row} · {text(line,"SKU")}<br/><small>{text(line,"Barcode")}</small></td><td>{text(line,"Tên sản phẩm")} · {text(line,"Quy cách")} · {text(line,"Đơn vị bán/tồn")}<br/>{text(line,"Giá bán VND") || "Chưa có giá bán"}</td>
          <td><input disabled={batches.length>0} aria-label={`Nhà cung cấp dòng ${line.row}`} value={text(line,"Nhà cung cấp")} onChange={e=>update(line.row,"Nhà cung cấp",e.target.value)}/><input disabled={batches.length>0} aria-label={`Tên nhà cung cấp dòng ${line.row}`} value={text(line,"Tên nhà cung cấp")} onChange={e=>update(line.row,"Tên nhà cung cấp",e.target.value)}/><input disabled={batches.length>0} aria-label={`Bằng chứng liên kết dòng ${line.row}`} value={text(line,"Bằng chứng liên kết SKU")} onChange={e=>update(line.row,"Bằng chứng liên kết SKU",e.target.value)}/></td>
          <td><input type="number" min="1" disabled={batches.length>0} aria-label={`Giá nhập dòng ${line.row}`} value={text(line,"Giá nhập VND")} onChange={e=>update(line.row,"Giá nhập VND",e.target.value)}/></td>
          <td><input type="number" min="1" disabled={batches.length>0} aria-label={`Số đặt dòng ${line.row}`} value={text(line,"Số lượng nhập")} onChange={e=>update(line.row,"Số lượng nhập",e.target.value)}/>
            {batches.length>0 && <input type="number" min="0" aria-label={`Thực nhận dòng ${line.row}`} value={line.actual} onChange={e=>{setLines(old=>old.map(item=>item.row===line.row?{...item,actual:e.target.value}:item));setBatches(old=>old.map(batch=>({...batch,preview:undefined})));}}/>}</td>
          <td><input aria-label={`Mã lô dòng ${line.row}`} value={text(line,"Mã lô")} onChange={e=>update(line.row,"Mã lô",e.target.value)}/></td><td><input type="date" aria-label={`Hạn dùng dòng ${line.row}`} value={text(line,"Hạn sử dụng").slice(0,10)} onChange={e=>update(line.row,"Hạn sử dụng",e.target.value)}/></td>
          <td><input disabled={batches.length>0} aria-label={`Chứng từ dòng ${line.row}`} value={text(line,"Chứng từ")} onChange={e=>update(line.row,"Chứng từ",e.target.value)}/></td><td>{issue.length ? <span role="alert">{issue.join("; ")}</span>:"Hợp lệ"}</td></tr>; })}
      </tbody></table></div></>}
    {batches.length>0 && <div><h3>Đơn nhập và phiếu nhận</h3><ul>{batches.map(batch=><li key={batch.po.id}>{batch.po.code} · {batch.lines.length} SKU · {batch.po.status} {batch.preview && (batch.preview.valid ? "· preview hợp lệ" : `· ${batch.preview.errors.map(e=>`dòng ${e.row}: ${e.message}`).join('; ')}`)}</li>)}</ul>
      <div className="admin-actions"><button type="button" disabled={busy || !batches.some(b=>b.po.status==="draft")} onClick={()=>void transition("submit")}>Trình duyệt hàng loạt</button>
      <button type="button" disabled={busy || batchInvalid || !batches.some(b=>b.po.status==="submitted")} title={batchInvalid?"Có dòng thiếu dữ liệu bắt buộc":""} onClick={()=>void transition("approve")}>Duyệt hàng loạt</button>
      <button type="button" disabled={busy || !batches.some(b=>["approved","partially_received"].includes(b.po.status))} onClick={()=>void preview()}>Xem trước thực nhận</button>
      <button type="button" disabled={busy || batchInvalid || !batches.length || batches.some(b=>b.po.status!=="received" && !b.preview?.valid)} onClick={()=>void receive()}>Xác nhận nhận hàng hàng loạt</button></div>{batchInvalid&&<p role="alert">Không thể duyệt hoặc nhận: còn dòng thiếu dữ liệu bắt buộc.</p>}</div>}
    {message && <p role="status">{message}</p>}
  </section>;
}
