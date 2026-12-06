import { useCallback, useEffect, useState } from 'react'
import { Activity, BadgeCheck, Building2, Database, IdCard, Mail, ShieldCheck, UserCircle2 } from 'lucide-react'
import { api, formatDate } from './api'
import { EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'

const PERMISSION_LABELS = [
  ['can_view_documents', 'View documents'],
  ['can_upload_documents', 'Upload documents'],
  ['can_run_audits', 'Run audits'],
  ['can_delete_documents', 'Delete documents'],
  ['can_view_reports', 'View reports'],
  ['can_manage_policies', 'Manage policies'],
  ['can_manage_users', 'Manage users'],
]

export default function Profile({ session }) {
  const { push } = useToast()
  const user = session?.user || {}
  const permissions = session?.permissions || {}
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.auditLogs()
      const list = data.logs || data.audit_logs || []
      setLogs(list.filter((log) => !log.user_id || log.user_id === user.id).slice(0, 12))
    } catch (err) {
      if (err.status === 403) setLogs([])
      else setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [user.id])

  useEffect(() => {
    load()
  }, [load])

  const role = user.role_key || user.role || 'Auditor'

  return (
    <>
      <PageHeader title="My Profile" subtitle="Your DocuMind-X identity, role and effective permissions." />

      <div className="grid gap-5 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900 text-lg font-bold text-white">
              {(user.full_name || 'U')
                .split(' ')
                .map((part) => part[0])
                .slice(0, 2)
                .join('')}
            </div>
            <div className="min-w-0">
              <h2 className="truncate text-lg font-bold text-slate-900">{user.full_name || 'Signed-in user'}</h2>
              <p className="flex items-center gap-1.5 text-sm text-slate-500">
                <Mail className="h-3.5 w-3.5" /> {user.email}
              </p>
            </div>
            <div className="ml-auto flex flex-col items-end gap-1.5">
              <Pill tone={role === 'Admin' ? 'sky' : role === 'Auditor' ? 'emerald' : 'slate'}>{role}</Pill>
              <Pill tone={user.is_active === 0 ? 'red' : 'emerald'}>
                {user.is_active === 0 ? 'inactive' : 'active'}
              </Pill>
            </div>
          </div>

          <dl className="mt-5 grid gap-3 sm:grid-cols-2">
            {[
              [IdCard, 'Employee ID', user.employee_id || '—'],
              [Building2, 'Institution', user.bank_name || '—'],
              [BadgeCheck, 'Member since', formatDate(user.created_at)],
              [Activity, 'Last sign-in', formatDate(user.last_login_at)],
            ].map(([Icon, label, value]) => (
              <div key={label} className="flex items-start gap-2.5 rounded-xl border border-slate-200 p-3">
                <Icon className="mt-0.5 h-4 w-4 text-slate-400" />
                <div>
                  <dt className="stat-label">{label}</dt>
                  <dd className="text-sm font-semibold text-slate-800">{value}</dd>
                </div>
              </div>
            ))}
          </dl>

          <p className="mt-4 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-500">
            Passwords are stored as PBKDF2 hashes and never returned by the API. Sessions use signed JWT bearer tokens
            that expire automatically; signing out clears the token from this browser.
          </p>
        </section>

        <section className="card p-5">
          <h2 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <ShieldCheck className="h-4 w-4 text-sky-600" /> Effective permissions
          </h2>
          <ul className="space-y-1.5">
            {PERMISSION_LABELS.map(([key, label]) => (
              <li key={key} className="flex items-center justify-between gap-2 text-xs">
                <span className="text-slate-600">{label}</span>
                <span className={permissions[key] ? 'font-semibold text-emerald-600' : 'text-slate-400'}>
                  {permissions[key] ? 'allowed' : 'restricted'}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="card p-5">
        <h2 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
          <Database className="h-4 w-4 text-slate-400" /> My recent activity
        </h2>
        {error && <ErrorBlock message={error} onRetry={load} />}
        {loading ? (
          <LoadingBlock label="Loading activity…" rows={2} />
        ) : logs.length === 0 ? (
          <EmptyState
            icon={UserCircle2}
            title="No activity recorded yet"
            description="Uploads, audits and policy changes are written to the audit trail with your account."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {logs.map((log) => (
              <li key={log.id} className="flex flex-wrap items-center gap-2 py-2">
                <Pill tone="slate">{log.action || 'activity'}</Pill>
                <span className="min-w-0 flex-1 truncate text-xs text-slate-600">{log.description || log.file_name}</span>
                <span className="text-[11px] text-slate-400">{formatDate(log.timestamp)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
