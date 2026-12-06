import { useState, type FormEvent } from "react"
import { store, useStore, json } from "./storeApi"
import { Load } from "./RetailStore"

type User = { id: string; username: string; display_name: string; role: string; active: boolean }
type Props = { revision: number; action: (path: string, init: RequestInit) => Promise<boolean> }

export function StaffUsers({ revision, action }: Props) {
  const users = useStore<User[]>("staff/users", "", revision)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    setBusy(true); setError("")
    try {
      // Keep passwords out of notices and component state.
      await store("staff/users", json(Object.fromEntries(fields)))
      form.reset()
      await action("staff/session", { method: "GET" })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="retail-panel"><h2>Tài khoản nhân viên</h2>
    <form className="retail-form" onSubmit={submit}>
      <label>Tài khoản<input name="username" required minLength={3} maxLength={64} autoComplete="username" autoCapitalize="none" /></label>
      <label>Tên nhân viên<input name="display_name" required maxLength={120} /></label>
      <label>Vai trò<select name="role"><option value="manager">Manager</option><option value="admin">Admin</option></select></label>
      <label>Mật khẩu ban đầu<input type="password" name="password" minLength={12} maxLength={128} required autoComplete="new-password" /></label>
      <button className="button primary" disabled={busy}>Tạo tài khoản</button>
    </form>{error && <p role="alert">{error}</p>}
    <Load result={users}>{items => <ul>{items.map(user => <li key={user.id}>
      {user.display_name} · {user.username} · {user.role} · {user.active ? "Đang hoạt động" : "Đã khóa"}
      <button className="button secondary" onClick={() => action(`staff/users/${user.id}`, json({ active: !user.active }, "PATCH"))}>
        {user.active ? "Khóa tài khoản" : "Mở tài khoản"}
      </button>
    </li>)}</ul>}</Load>
  </section>
}
