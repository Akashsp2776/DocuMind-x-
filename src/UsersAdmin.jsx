import { useCallback, useEffect, useState } from 'react'
import { Loader2, Search, ShieldCheck, Users } from 'lucide-react'
import { api, formatDate } from './api'
import { EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'

const ROLES = ['Admin', 'Auditor', 'Viewer']

export default function UsersAdmin() {
  const { push } = useToast()
  const [users, setUsers] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.users()
      setUsers(data.users || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const update = async (user, payload) => {
    setBusy(user.id)
    try {
      await api.updateUser(user.id, payload)
      push('User updated.')
      await load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy(null)
    }
  }

  const term = search.trim().toLowerCase()
  const visible = term
    ? users.filter((user) =>
        [user.full_name, user.email, user.employee_id, user.bank_name, user.role_key || user.role]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(term)),
      )
    : users

  if (loading) return <LoadingBlock label="Loading user directory…" rows={4} />
  if (error) return <ErrorBlock message={error} onRetry={load} />

  return (
    <>
      <PageHeader
        title="User Management"
        subtitle="Role-based access control. Public registration can never create an Admin account."
      />

      <div className="card flex flex-wrap items-center gap-2.5 p-4">
        <div className="relative min-w-[14rem] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            className="input pl-9"
            placeholder="Search by name, email or employee ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <span className="text-xs text-slate-400">
          {users.length} accounts · {users.filter((u) => u.is_active !== 0).length} active
        </span>
      </div>

      {visible.length === 0 ? (
        <div className="card">
          <EmptyState icon={Users} title="No matching accounts" description="Adjust the search to find a user." />
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Employee ID</th>
                  <th>Institution</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Joined</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map((user) => {
                  const role = user.role_key || user.role || 'Auditor'
                  return (
                    <tr key={user.id}>
                      <td>
                        <p className="font-medium text-slate-800">{user.full_name}</p>
                        <p className="text-xs text-slate-400">{user.email}</p>
                      </td>
                      <td className="text-slate-500">{user.employee_id || '—'}</td>
                      <td className="text-slate-500">{user.bank_name || '—'}</td>
                      <td>
                        <select
                          className="input w-auto py-1.5 text-xs"
                          value={role}
                          disabled={busy === user.id}
                          onChange={(e) => update(user, { role: e.target.value })}
                        >
                          {ROLES.map((option) => (
                            <option key={option} value={option}>
                              {option}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <Pill tone={user.is_active === 0 ? 'red' : 'emerald'}>
                          {user.is_active === 0 ? 'inactive' : 'active'}
                        </Pill>
                      </td>
                      <td className="whitespace-nowrap text-slate-500">{formatDate(user.created_at)}</td>
                      <td>
                        <button
                          onClick={() => update(user, { is_active: user.is_active === 0 })}
                          disabled={busy === user.id}
                          className="btn-secondary px-2.5 py-1 text-xs"
                        >
                          {busy === user.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <ShieldCheck className="h-3.5 w-3.5" />
                          )}
                          {user.is_active === 0 ? 'Activate' : 'Deactivate'}
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <p className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs leading-relaxed text-slate-500">
        <strong className="text-slate-700">Role permissions.</strong> Admins manage users and policies; Auditors upload
        documents and run audits; Viewers have read-only access to documents, findings and reports. Role changes apply to
        the next request the user makes with their token.
      </p>
    </>
  )
}
