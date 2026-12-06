import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, Loader2, X } from 'lucide-react'

/* -------------------------------------------------------------------------- */
/* Toasts                                                                      */
/* -------------------------------------------------------------------------- */
const ToastContext = createContext({ push: () => {} })

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const remove = useCallback((id) => {
    setToasts((list) => list.filter((t) => t.id !== id))
  }, [])

  const push = useCallback(
    (message, tone = 'success') => {
      const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`
      setToasts((list) => [...list, { id, message, tone }])
      setTimeout(() => remove(id), tone === 'error' ? 7000 : 4200)
    },
    [remove],
  )

  const value = useMemo(() => ({ push }), [push])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-5 right-5 z-[60] flex w-[min(92vw,22rem)] flex-col gap-2 no-print">
        {toasts.map((toast) => {
          const Icon = toast.tone === 'error' ? AlertTriangle : toast.tone === 'info' ? Info : CheckCircle2
          const tone =
            toast.tone === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : toast.tone === 'info'
                ? 'border-sky-200 bg-sky-50 text-sky-800'
                : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          return (
            <div
              key={toast.id}
              className={`animate-fade-up flex items-start gap-2.5 rounded-xl border px-3.5 py-3 shadow-lg shadow-slate-900/5 ${tone}`}
            >
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />
              <p className="flex-1 text-sm leading-snug">{toast.message}</p>
              <button onClick={() => remove(toast.id)} className="opacity-60 transition hover:opacity-100">
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  return useContext(ToastContext)
}

/* -------------------------------------------------------------------------- */
/* Layout primitives                                                           */
/* -------------------------------------------------------------------------- */
export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 no-print">{actions}</div>}
    </div>
  )
}

export function StatCard({ icon: Icon, label, value, sub, accent = 'bg-sky-50 text-sky-600' }) {
  return (
    <div className="card animate-fade-up flex items-start gap-3.5 p-5">
      <div className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${accent}`}>
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="stat-label">{label}</p>
        <p className="mt-0.5 truncate text-2xl font-bold text-slate-900">{value}</p>
        {sub && <p className="mt-0.5 text-xs text-slate-500">{sub}</p>}
      </div>
    </div>
  )
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      {Icon && (
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <p className="text-sm font-semibold text-slate-700">{title}</p>
      {description && <p className="mt-1 max-w-md text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function LoadingBlock({ label = 'Loading…', rows = 3 }) {
  return (
    <div className="card space-y-3 p-6">
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" /> {label}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton h-10 w-full" />
      ))}
    </div>
  )
}

export function ErrorBlock({ message, onRetry }) {
  return (
    <div className="card flex flex-wrap items-center gap-3 border-red-200 bg-red-50/60 p-5 text-red-800">
      <AlertTriangle className="h-5 w-5 shrink-0" />
      <p className="flex-1 text-sm">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="btn-secondary">
          Retry
        </button>
      )}
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Delete', busy, onCancel, onConfirm }) {
  useEffect(() => {
    if (!open) return undefined
    const handler = (e) => {
      if (e.key === 'Escape') onCancel?.()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onCancel])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/50 p-4 no-print">
      <div className="animate-fade-up w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl">
        <h3 className="text-lg font-bold text-slate-900">{title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{message}</p>
        <div className="mt-6 flex justify-end gap-2">
          <button onClick={onCancel} disabled={busy} className="btn-secondary">
            Cancel
          </button>
          <button
            onClick={onConfirm}
            disabled={busy}
            className="btn-danger"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

export function Pill({ children, tone = 'slate' }) {
  const tones = {
    slate: 'bg-slate-100 text-slate-600 border-slate-200',
    sky: 'bg-sky-50 text-sky-700 border-sky-200',
    emerald: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    amber: 'bg-amber-50 text-amber-700 border-amber-200',
    red: 'bg-red-50 text-red-700 border-red-200',
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${tones[tone] || tones.slate}`}>
      {children}
    </span>
  )
}

export function Bar({ label, value, total, color = 'bg-sky-500' }) {
  const pct = total > 0 ? Math.round((value / total) * 100) : 0
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between text-sm">
        <span className="font-medium text-slate-600">{label}</span>
        <span className="font-bold text-slate-900">
          {value}
          <span className="ml-1 text-xs font-medium text-slate-400">{pct}%</span>
        </span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
        <div className={`h-full rounded-full ${color} transition-all duration-700`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

export function ActivityChart({ activity }) {
  const max = Math.max(1, ...activity.map((a) => Math.max(a.documents, a.audits)))
  return (
    <div>
      <div className="flex h-40 items-end gap-1.5">
        {activity.map((day) => (
          <div key={day.date} className="group relative flex flex-1 flex-col items-center justify-end gap-0.5">
            <div className="flex w-full items-end justify-center gap-[2px]">
              <div
                className="w-1/2 rounded-t bg-slate-300 transition-all group-hover:bg-slate-400"
                style={{ height: `${Math.max(2, (day.documents / max) * 128)}px` }}
                title={`${day.date}: ${day.documents} uploaded`}
              />
              <div
                className="w-1/2 rounded-t bg-sky-500 transition-all group-hover:bg-sky-600"
                style={{ height: `${Math.max(2, (day.audits / max) * 128)}px` }}
                title={`${day.date}: ${day.audits} audited`}
              />
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2 flex items-center justify-between text-[10px] uppercase tracking-wide text-slate-400">
        <span>14 days ago</span>
        <span className="flex items-center gap-3">
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-slate-300" /> uploaded</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-sky-500" /> audited</span>
        </span>
        <span>today</span>
      </div>
    </div>
  )
}
