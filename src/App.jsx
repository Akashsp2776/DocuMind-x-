import { useEffect, useState } from 'react'
import { FileSearch, LayoutDashboard, FileText, ScrollText, ShieldCheck, Upload, LogOut, Menu, X } from 'lucide-react'
import { loadSession, clearSession, api } from './api'
import Landing from './Landing.jsx'
import AuthScreen from './AuthScreen.jsx'
import Dashboard from './Dashboard.jsx'
import NewAudit from './NewAudit.jsx'
import Documents from './Documents.jsx'
import DocumentDetail from './DocumentDetail.jsx'
import Policies from './Policies.jsx'

const NAV = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'new-audit', label: 'New Audit', icon: Upload },
  { id: 'documents', label: 'Documents', icon: FileText },
  { id: 'policies', label: 'Policies', icon: ShieldCheck },
  { id: 'activity', label: 'Audit History', icon: ScrollText },
]

function AuditHistory({ logs, loading, error, onRetry }) {
  if (loading) return null
  if (error) {
    return (
      <div className="card p-6 flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-5 h-5" /> {error}
        <button onClick={onRetry} className="btn-secondary ml-auto">Retry</button>
      </div>
    )
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Audit History</h1>
        <p className="text-sm text-slate-500 mt-0.5">Every audit run through the platform, with LangGraph trace data</p>
      </div>
      {logs.length ? (
        <div className="space-y-4">
          {logs.map((l) => (
            <div key={l.id} className="card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-900 text-sm">{l.file_name}</p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {l.user_name} ({l.user_role}) · {l.bank_name} · {new Date(l.timestamp.replace('Z', '+00:00')).toLocaleString('en-IN')}
                  </p>
                </div>
                <div className="flex items-center gap-4 text-sm">
                  <span className="text-slate-600">{l.findings_count} findings</span>
                  <span className={l.high_risk_count > 0 ? 'font-semibold text-red-600' : 'text-slate-400'}>{l.high_risk_count} high risk</span>
                  <span className="font-semibold text-emerald-700">₹{(l.leakage_inr || 0).toLocaleString('en-IN')}</span>
                </div>
              </div>
              {l.langgraph_trace?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {l.langgraph_trace.map((t, i) => (
                    <span key={i} className="text-xs bg-slate-100 text-slate-600 rounded-md px-2 py-1 font-mono">{t.split(':')[0]}</span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="card p-12 text-center text-sm text-slate-500">No audit history yet.</div>
      )}
    </div>
  )
}

export default function App() {
  const [session, setSession] = useState(() => loadSession())
  const [showAuth, setShowAuth] = useState(null) // null = landing, 'login' | 'register'
  const [page, setPage] = useState('dashboard')
  const [openDocId, setOpenDocId] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [logs, setLogs] = useState([])
  const [logsState, setLogsState] = useState({ loading: false, error: '' })

  function loadLogs() {
    setLogsState({ loading: true, error: '' })
    api.auditLogs()
      .then((l) => { setLogs(Array.isArray(l) ? l : []); setLogsState({ loading: false, error: '' }) })
      .catch((e) => setLogsState({ loading: false, error: e.message }))
  }

  useEffect(() => {
    if (session) loadLogs()
  }, [session])

  useEffect(() => {
    const onLogout = () => setSession(null)
    window.addEventListener('documind-logout', onLogout)
    return () => window.removeEventListener('documind-logout', onLogout)
  }, [])

  if (!session) {
    if (showAuth) {
      return <AuthScreen initialMode={showAuth} onLogin={(user) => { setSession({ user }); setPage('dashboard') }} onBack={() => setShowAuth(null)} />
    }
    return <Landing onSignIn={() => setShowAuth('login')} onRegister={() => setShowAuth('register')} />
  }

  const user = session.user

  function navigate(id) {
    setOpenDocId(null)
    setPage(id)
    setSidebarOpen(false)
    if (id === 'activity') loadLogs()
  }

  function logout() {
    clearSession()
    setSession(null)
  }

  const openDocument = (id) => { setOpenDocId(id); setPage('documents'); setSidebarOpen(false) }

  const content = openDocId ? (
    <DocumentDetail documentId={openDocId} onBack={() => setOpenDocId(null)} />
  ) : page === 'dashboard' ? (
    <Dashboard onOpenDocument={openDocument} onNewAudit={() => navigate('new-audit')} />
  ) : page === 'new-audit' ? (
    <NewAudit onCompleted={loadLogs} />
  ) : page === 'documents' ? (
    <Documents onOpenDocument={openDocument} onNewAudit={() => navigate('new-audit')} />
  ) : page === 'policies' ? (
    <Policies />
  ) : (
    <AuditHistory logs={logs} loading={logsState.loading} error={logsState.error} onRetry={loadLogs} />
  )

  return (
    <div className="min-h-screen flex bg-slate-100">
      {sidebarOpen && <div className="fixed inset-0 bg-slate-900/50 z-30 lg:hidden" onClick={() => setSidebarOpen(false)} />}
      <aside className={`fixed lg:sticky top-0 z-40 h-screen w-64 shrink-0 bg-slate-950 flex flex-col transition-transform duration-200 ${sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}>
        <div className="flex items-center gap-3 px-5 h-16 border-b border-white/10">
          <div className="w-9 h-9 rounded-xl bg-sky-500 flex items-center justify-center">
            <FileSearch className="w-5 h-5 text-slate-950" />
          </div>
          <div>
            <p className="text-white font-bold leading-tight">DocuMind-X</p>
            <p className="text-[10px] text-slate-400 uppercase tracking-wider">BFSI Audit Platform</p>
          </div>
          <button className="ml-auto text-slate-400 lg:hidden" onClick={() => setSidebarOpen(false)}><X className="w-5 h-5" /></button>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => navigate(id)} className={`nav-item w-full ${page === id && !openDocId ? 'nav-item-active' : ''}`}>
              <Icon className="w-4.5 h-4.5 w-[18px] h-[18px]" />
              {label}
            </button>
          ))}
        </nav>
        <div className="px-3 py-4 border-t border-white/10">
          <div className="flex items-center gap-3 px-2 py-2">
            <div className="w-9 h-9 rounded-full bg-sky-500/20 text-sky-300 flex items-center justify-center text-sm font-bold shrink-0">
              {(user.full_name || 'U').split(' ').map((n) => n[0]).slice(0, 2).join('')}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-white truncate">{user.full_name}</p>
              <p className="text-xs text-slate-400 truncate">{user.role}</p>
            </div>
            <button onClick={logout} title="Sign out" className="text-slate-400 hover:text-white transition-colors">
              <LogOut className="w-4.5 h-4.5 w-[18px] h-[18px]" />
            </button>
          </div>
        </div>
      </aside>

      <div className="flex-1 min-w-0">
        <header className="lg:hidden sticky top-0 z-20 h-14 bg-white border-b border-slate-200 flex items-center px-4 gap-3">
          <button onClick={() => setSidebarOpen(true)} className="text-slate-600"><Menu className="w-5 h-5" /></button>
          <span className="font-bold text-slate-900">DocuMind-X</span>
        </header>
        <main className="p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto print-full">{content}</main>
      </div>
    </div>
  )
}
