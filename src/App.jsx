import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  BadgeCheck,
  FileStack,
  Gauge,
  History,
  LogOut,
  Menu,
  Receipt,
  ScanSearch,
  ShieldCheck,
  UserCircle2,
  Users,
  X,
} from 'lucide-react'
import { api, clearSession, loadSession } from './api'
import { ToastProvider, useToast } from './ui'
import AuthScreen from './AuthScreen'
import Dashboard from './Dashboard'
import Documents from './Documents'
import NewAudit from './NewAudit'
import AuditHistory from './AuditHistory'
import AuditReportView from './AuditReportView'
import Policies from './Policies'
import Reconciliation from './Reconciliation'
import Profile from './Profile'
import UsersAdmin from './UsersAdmin'

const NAV = [
  { key: 'dashboard', label: 'Dashboard', icon: Gauge, permission: 'can_view_documents' },
  { key: 'documents', label: 'Documents', icon: FileStack, permission: 'can_view_documents' },
  { key: 'audit', label: 'New AI Audit', icon: ScanSearch, permission: 'can_run_audits' },
  { key: 'history', label: 'Audit History', icon: History, permission: 'can_view_reports' },
  { key: 'reconciliation', label: 'Reconciliation', icon: Receipt, permission: 'can_view_reports' },
  { key: 'policies', label: 'Compliance Policies', icon: ShieldCheck, permission: 'can_view_documents' },
  { key: 'users', label: 'User Management', icon: Users, permission: 'can_manage_users' },
  { key: 'profile', label: 'My Profile', icon: UserCircle2, permission: 'can_view_documents' },
]

function Shell({ session, onLogout }) {
  const { push } = useToast()
  const [view, setView] = useState('dashboard')
  const [params, setParams] = useState({})
  const [navOpen, setNavOpen] = useState(false)
  const [health, setHealth] = useState(null)

  const permissions = session.permissions || {}
  const user = session.user || {}

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth({ status: 'unreachable' }))
  }, [])

  const navigate = useCallback((next, nextParams = {}) => {
    setView(next)
    setParams(nextParams)
    setNavOpen(false)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [])

  const items = useMemo(() => NAV.filter((item) => permissions[item.permission] !== false), [permissions])

  const signOut = async () => {
    await api.logout()
    clearSession()
    onLogout()
    push('Signed out.', 'info')
  }

  const content = () => {
    switch (view) {
      case 'documents':
        return <Documents permissions={permissions} onNavigate={navigate} />
      case 'audit':
        return <NewAudit permissions={permissions} onNavigate={navigate} />
      case 'history':
        return <AuditHistory onNavigate={navigate} />
      case 'audit-detail':
        return <AuditReportView documentId={params.documentId} onNavigate={navigate} permissions={permissions} />
      case 'reconciliation':
        return <Reconciliation onNavigate={navigate} permissions={permissions} />
      case 'policies':
        return <Policies permissions={permissions} />
      case 'users':
        return <UsersAdmin />
      case 'profile':
        return <Profile session={session} />
      default:
        return <Dashboard permissions={permissions} onNavigate={navigate} />
    }
  }

  const engineOnline = health?.gemini_configured

  return (
    <div className="min-h-screen bg-slate-100/70">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-72 flex-col bg-navy-900 text-slate-300 transition-transform duration-200 lg:translate-x-0 ${
          navOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center gap-2.5 border-b border-white/10 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
            <BadgeCheck className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-bold tracking-tight text-white">DocuMind-X</p>
            <p className="truncate text-[11px] text-slate-400">Contract &amp; Invoice Auditor</p>
          </div>
          <button onClick={() => setNavOpen(false)} className="ml-auto text-slate-400 lg:hidden">
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {items.map((item) => {
            const active = view === item.key || (view === 'audit-detail' && item.key === 'history')
            return (
              <button
                key={item.key}
                onClick={() => navigate(item.key)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? 'bg-sky-500/15 text-white shadow-inner'
                    : 'text-slate-400 hover:bg-white/5 hover:text-white'
                }`}
              >
                <item.icon className="h-4.5 w-4.5 shrink-0" style={{ width: 18, height: 18 }} />
                {item.label}
              </button>
            )
          })}
        </nav>

        <div className="border-t border-white/10 p-3">
          <div className="mb-2 rounded-lg bg-white/5 px-3 py-2.5">
            <p className="text-[11px] uppercase tracking-wide text-slate-500">Signed in as</p>
            <p className="truncate text-sm font-semibold text-white">{user.full_name || user.email}</p>
            <p className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-400">
              <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-semibold text-sky-300">
                {user.role || 'Viewer'}
              </span>
              {user.bank_name || ''}
            </p>
          </div>
          <button
            onClick={signOut}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-400 transition hover:bg-white/5 hover:text-white"
          >
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </aside>

      {navOpen && (
        <div onClick={() => setNavOpen(false)} className="fixed inset-0 z-40 bg-slate-950/50 lg:hidden" />
      )}

      {/* Main */}
      <div className="lg:pl-72">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur no-print">
          <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:px-6">
            <button onClick={() => setNavOpen(true)} className="text-slate-500 lg:hidden">
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold uppercase tracking-wider text-slate-400">
                Visionet Talent Quest Techthon 2026 · BFSI + AI
              </p>
              <p className="truncate text-sm font-semibold text-slate-700">
                Multi-Modal Intelligent Document &amp; Legacy Contract Auditor
              </p>
            </div>
            <span
              className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold sm:inline-flex ${
                engineOnline
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                  : 'border-amber-200 bg-amber-50 text-amber-700'
              }`}
              title={
                engineOnline
                  ? `Gemini ${health?.gemini_model || ''} connected`
                  : 'GEMINI_API_KEY not set — audits use the labelled deterministic rules engine'
              }
            >
              <span className={`h-1.5 w-1.5 rounded-full ${engineOnline ? 'bg-emerald-500' : 'bg-amber-500'}`} />
              {engineOnline ? 'Gemini live' : 'Rules engine'}
            </span>
          </div>
        </header>

        <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">{content()}</main>

        <footer className="mx-auto max-w-7xl px-4 pb-8 text-center text-xs text-slate-400 sm:px-6">
          DocuMind-X · Demo policies are illustrative samples, not legal advice. AI findings require human
          verification.
        </footer>
      </div>
    </div>
  )
}

export default function App() {
  const [session, setSession] = useState(() => loadSession())

  useEffect(() => {
    const handler = () => setSession(null)
    window.addEventListener('documind-logout', handler)
    return () => window.removeEventListener('documind-logout', handler)
  }, [])

  // Validate a restored token against the backend.
  useEffect(() => {
    if (!session?.token) return
    let cancelled = false
    api
      .me()
      .then((data) => {
        if (cancelled) return
        setSession((prev) => (prev ? { ...prev, user: data.user, permissions: data.permissions } : prev))
      })
      .catch(() => {
        if (!cancelled) {
          clearSession()
          setSession(null)
        }
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <ToastProvider>
      {session ? (
        <Shell
          session={session}
          onLogout={() => {
            clearSession()
            setSession(null)
          }}
        />
      ) : (
        <AuthScreen onLogin={(result) => setSession(result)} />
      )}
    </ToastProvider>
  )
}
