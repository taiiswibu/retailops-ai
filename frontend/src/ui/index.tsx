import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type FormHTMLAttributes,
  type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react"
import { AlertTriangle, ChevronDown, ChevronLeft, ChevronRight, Inbox, LoaderCircle, Search, X } from "lucide-react"
import { formatBusinessId, formatStatus, type StatusDomain, type Tone } from "./formatters"

export function Button({ variant = "primary", pending = false, className = "", children, disabled, type = "button", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger"; pending?: boolean }) {
  return <button {...props} type={type} className={`button ds-button ${variant} ${className}`} disabled={disabled || pending} aria-busy={pending || undefined}>
    {pending && <LoaderCircle size={18} className="ds-spin" aria-hidden="true" />}{children}
  </button>
}

type FieldProps = { label: string; hint?: string; error?: string }
export const nativeDateHint = "Chọn ngày bằng lịch; định dạng ô nhập theo trình duyệt."
export function Input({ label, hint, error, id, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & FieldProps) {
  const generated = useId(), fieldId = id || generated
  return <div className={`ds-field ${className}`}><label htmlFor={fieldId}>{label}</label>
    <input {...props} id={fieldId} aria-invalid={!!error || undefined}
      aria-describedby={[props["aria-describedby"], hint && `${fieldId}-hint`, error && `${fieldId}-error`].filter(Boolean).join(" ") || undefined} />
    {hint && <small id={`${fieldId}-hint`}>{hint}</small>}{error && <small id={`${fieldId}-error`} role="alert">{error}</small>}
  </div>
}

export function Select({ label, hint, error, id, children, ...props }: SelectHTMLAttributes<HTMLSelectElement> & FieldProps) {
  const generated = useId(), fieldId = id || generated
  return <div className="ds-field"><label htmlFor={fieldId}>{label}</label>
    <select {...props} id={fieldId} aria-invalid={!!error || undefined}
      aria-describedby={[props["aria-describedby"], hint && `${fieldId}-hint`, error && `${fieldId}-error`].filter(Boolean).join(" ") || undefined}>{children}</select>
    {hint && <small id={`${fieldId}-hint`}>{hint}</small>}{error && <small id={`${fieldId}-error`} role="alert">{error}</small>}
  </div>
}

export function SearchField(props: InputHTMLAttributes<HTMLInputElement> & FieldProps) {
  return <div className="ds-search"><Search size={18} aria-hidden="true" /><Input {...props} type="search" /></div>
}
export function FilterBar({ children, className = "", ...props }: FormHTMLAttributes<HTMLFormElement>) {
  return <form {...props} className={`ds-filters ${className}`}>{children}</form>
}

export function Card({ title, subtitle, action, children, className = "" }: {
  title: string; subtitle?: string; action?: ReactNode; children: ReactNode; className?: string
}) {
  const id = useId()
  return <section className={`panel ds-card ${className}`} aria-labelledby={id}>
    <header className="panel-head"><div><h2 id={id}>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}
  </section>
}

export function KpiCard({ label, value, note, emphasis = false }: { label: string; value: string; note: string; emphasis?: boolean }) {
  return <div className={`metric ds-kpi${emphasis ? " metric-main" : ""}`}><div className="metric-label">{label}</div>
    <strong>{value}</strong><small>{note}</small></div>
}

export function TableRegion({ label, children }: { label: string; children: ReactNode }) {
  return <div className="ds-table-region" role="region" aria-label={label} tabIndex={0}>{children}</div>
}
export function Pagination({ page, hasNext, onPage, busy = false }: { page: number; hasNext: boolean; onPage: (page: number) => void; busy?: boolean }) {
  return <nav className="ds-pagination" aria-label="Phân trang"><Button variant="secondary" disabled={page <= 1 || busy} onClick={() => onPage(page - 1)}>
    <ChevronLeft size={18} aria-hidden="true" />Trang trước</Button><span aria-live="polite">Trang {page}</span>
    <Button variant="secondary" disabled={!hasNext || busy} onClick={() => onPage(page + 1)}>Trang sau<ChevronRight size={18} aria-hidden="true" /></Button></nav>
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  return <span className={`ds-badge ds-${tone}`}>{children}</span>
}
export function StatusBadge({ value, domain }: { value?: string | null; domain: StatusDomain }) {
  const status = formatStatus(value, domain)
  return <Badge tone={status.tone}>{status.label}</Badge>
}

export function Tabs({ label, items, value, onChange }: { label: string; items: { id: string; label: string; content: ReactNode }[];
  value: string; onChange: (value: string) => void }) {
  const id = useId(), root = useRef<HTMLDivElement>(null)
  return <div className="ds-tabs" ref={root}><div role="tablist" aria-label={label} aria-orientation="horizontal">
    {items.map((item, index) => <button key={item.id} type="button" role="tab" id={`${id}-tab-${item.id}`} aria-controls={`${id}-panel-${item.id}`}
      aria-selected={value === item.id} tabIndex={value === item.id ? 0 : -1} onClick={() => onChange(item.id)}
      onFocus={event => event.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" })} onKeyDown={event => {
        const next = event.key === "ArrowRight" ? (index + 1) % items.length : event.key === "ArrowLeft" ? (index + items.length - 1) % items.length :
          event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : null
        if (next === null) return
        event.preventDefault(); onChange(items[next].id)
        root.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next]?.focus()
      }}>{item.label}</button>)}
  </div>{items.map(item => <div key={item.id} id={`${id}-panel-${item.id}`} role="tabpanel" tabIndex={0}
    aria-labelledby={`${id}-tab-${item.id}`} hidden={value !== item.id}>{item.content}</div>)}</div>
}

// Native disclosure: links/buttons retain their normal Tab/Enter keyboard behavior.
export function Dropdown({ label, children }: { label: string; children: ReactNode }) {
  const root = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const pointer = (event: PointerEvent) => { if (!root.current?.contains(event.target as Node)) root.current?.removeAttribute("open") }
    document.addEventListener("pointerdown", pointer)
    return () => document.removeEventListener("pointerdown", pointer)
  }, [])
  return <details className="ds-dropdown" ref={root} onKeyDown={event => {
    if (event.key === "Escape" && root.current?.open) {
      event.preventDefault(); event.stopPropagation(); root.current.open = false; root.current.querySelector("summary")?.focus()
    }
  }}><summary>{label}<ChevronDown size={18} aria-hidden="true" /></summary><div className="ds-dropdown-content">{children}</div></details>
}

type DialogProps = { open: boolean; title: string; children: ReactNode; onClose: () => void; variant?: "modal" | "drawer" }
export function Dialog({ open, title, children, onClose, variant = "modal" }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null), titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (!open || !dialog) return
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const overflow = document.body.style.overflow
    dialog.showModal(); document.body.style.overflow = "hidden"
    return () => { dialog.close(); document.body.style.overflow = overflow; if (previous?.isConnected) previous.focus() }
  }, [open])
  return <dialog ref={ref} className={`ds-dialog ds-${variant}`} aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); onClose() }} onKeyDown={event => {
      if (event.key !== "Tab") return
      const controls = [...(ref.current?.querySelectorAll<HTMLElement>('a[href], button, input, select, textarea, summary, [tabindex]') || [])]
        .filter(element => !element.matches(':disabled, [tabindex="-1"]') && element.getClientRects().length > 0)
      const first = controls[0], last = controls.at(-1)
      // Chromium can move focus to browser chrome after the last native dialog control.
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
    }}>
    <header><h2 id={titleId}>{title}</h2><Button variant="secondary" autoFocus onClick={onClose} aria-label="Đóng chi tiết"><X size={20} aria-hidden="true" /></Button></header>
    {open && <div className="ds-dialog-body">{children}</div>}
  </dialog>
}
export function Drawer(props: Omit<DialogProps, "variant">) { return <Dialog {...props} variant="drawer" /> }
export function DetailPanel({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return <section className="ds-detail" aria-labelledby={id}><h3 id={id}>{title}</h3>{children}</section>
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return <div className="ds-skeleton" aria-hidden="true">{Array.from({ length: lines }, (_, index) => <span key={index} />)}</div>
}
export function LoadingState({ label = "Đang tải dữ liệu…" }: { label?: string }) {
  return <div className="ds-state" role="status"><LoaderCircle size={22} className="ds-spin" aria-hidden="true" /><p>{label}</p><Skeleton /></div>
}
export function EmptyState({ title = "Chưa có dữ liệu", children, action, headingLevel = 3 }: { title?: string; children?: ReactNode; action?: ReactNode; headingLevel?: 2 | 3 }) {
  const Heading = headingLevel === 2 ? "h2" : "h3"
  return <div className="ds-state ds-empty"><Inbox size={28} aria-hidden="true" /><Heading>{title}</Heading>{children && <p>{children}</p>}{action}</div>
}
export function ErrorState({ message, onRetry, reference }: { message: string; onRetry?: () => void; reference?: string }) {
  return <div className="ds-state ds-error" role="alert"><AlertTriangle size={24} aria-hidden="true" /><h3>Chưa hoàn tất yêu cầu</h3><p>{message}</p>
    {reference && <p>Mã tra cứu: <code>{formatBusinessId(reference)}</code></p>}{onRetry && <Button variant="secondary" onClick={onRetry}>Thử lại</Button>}</div>
}
export function BusinessId({ value }: { value: string }) { return <code className="ds-id">{formatBusinessId(value)}</code> }

export function CopyOrderId({ value }: { value: string }) {
  const [state, setState] = useState<"idle" | "pending" | "copied" | "failed">("idle")
  useEffect(() => setState("idle"), [value])
  async function copy() {
    setState("pending")
    try { await navigator.clipboard.writeText(value); setState("copied") }
    catch { setState("failed") }
  }
  return <div className="ds-business-id">
    <span>Mã đơn</span><BusinessId value={value} />
    <Button variant="secondary" aria-label="Sao chép mã đơn" pending={state === "pending"} onClick={copy}>Sao chép</Button>
    <p role="status">{state === "copied" ? "Đã sao chép mã đơn đầy đủ" : state === "failed" ? "Chưa sao chép được. Chọn mã đầy đủ để sao chép thủ công." : ""}</p>
  </div>
}
