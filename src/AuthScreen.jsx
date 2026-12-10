import { useState } from 'react'
import { FileSearch, Loader2, ShieldCheck, ArrowLeft } from 'lucide-react'
import { api, saveSession } from './api'

export default function AuthScreen({ onLogin, initialMode = 'login', onBack }) {
  const [mode, setMode] = useState(initialMode)
  const [form, setForm] = useState({
    identifier: '', password: '',
    full_name: '', employee_id: '', email: '', bank_name: '', role: 'Auditor',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  async function submit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      let result
      if (mode === 'login') {
        result = await api.login(form.identifier, form.password)
      } else {
        const res = await fetch('/api/auth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(form),
        })
        const data = await res.json()
        if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Registration failed')
        result = data
      }
      saveSession(result.token, result.user)
      onLogin(result.user)
    } catch (err) {
      setError(err.message || 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-stretch bg-slate-950">
      <div className="hidden lg:flex flex-col justify-between w-[45%] bg-gradient-to-br from-slate-900 via-slate-950 to-sky-950 p-12 relative overflow-hidden">
        <div className="absolute -top-32 -right-32 w-96 h-96 rounded-full bg-sky-500/10 blur-3xl" />
        <div className="absolute bottom-0 -left-24 w-80 h-80 rounded-full bg-cyan-500/10 blur-3xl" />
        <div className="flex items-center gap-3 relative">
          <div className="w-11 h-11 rounded-xl bg-sky-500 flex items-center justify-center">
            <FileSearch className="w-6 h-6 text-slate-950" />
          </div>
          <span className="text-xl font-bold text-white tracking-tight">DocuMind-X</span>
        </div>
        <div className="relative">
          <h1 className="text-3xl font-bold text-white leading-tight mb-4">
            Multi-Modal Intelligent Document &amp; Legacy Contract Auditor
          </h1>
          <p className="text-slate-400 leading-relaxed mb-8">
            AI-powered BFSI compliance auditing — upload scanned legacy contracts and vendor
            invoices, and get policy findings, risk scores and billing-leakage reconciliation in seconds.
          </p>
          <div className="space-y-3">
            {['Multi-modal vision: stamps, signatures, margin notes', 'LangGraph workflow: ingest → policy → verify', 'Billing-leakage reconciliation against MSA rate card'].map((t) => (
              <div key={t} className="flex items-center gap-3 text-sm text-slate-300">
                <ShieldCheck className="w-4 h-4 text-sky-400 shrink-0" />
                {t}
              </div>
            ))}
          </div>
        </div>
        <p className="text-xs text-slate-500 relative">Visionet Talent Quest Techthon 2026 · BFSI + AI Track</p>
      </div>

      <div className="flex-1 flex items-center justify-center p-6 bg-slate-100">
        <div className="w-full max-w-md animate-fade-up">
          <div className="lg:hidden flex items-center gap-3 mb-8 justify-center">
            <div className="w-10 h-10 rounded-xl bg-sky-600 flex items-center justify-center">
              <FileSearch className="w-5 h-5 text-white" />
            </div>
            <span className="text-lg font-bold text-slate-900">DocuMind-X</span>
          </div>
          {onBack && (
            <button onClick={onBack} className="mb-4 inline-flex items-center gap-2 text-sm font-medium text-slate-500 hover:text-slate-800 transition-colors">
              <ArrowLeft className="w-4 h-4" /> Back to website
            </button>
          )}
          <div className="card p-8">
            <div className="flex gap-1 p-1 bg-slate-100 rounded-xl mb-6">
              {['login', 'register'].map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => { setMode(m); setError('') }}
                  className={`flex-1 py-2 text-sm font-semibold rounded-lg transition-all ${
                    mode === m ? 'bg-white shadow text-slate-900' : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  {m === 'login' ? 'Sign In' : 'Register'}
                </button>
              ))}
            </div>

            <form onSubmit={submit} className="space-y-4">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Full Name</label>
                    <input required className="input-field" value={form.full_name} onChange={set('full_name')} placeholder="Neha J M" />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1.5">Employee ID</label>
                      <input required className="input-field" value={form.employee_id} onChange={set('employee_id')} placeholder="KFB-CMP-104" />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1.5">Role</label>
                      <select className="input-field" value={form.role} onChange={set('role')}>
                        <option>Auditor</option>
                        <option>Viewer</option>
                        <option>Admin</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Bank / Institution</label>
                    <input required className="input-field" value={form.bank_name} onChange={set('bank_name')} placeholder="Karnataka FinServe Bank Ltd." />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">Corporate Email</label>
                    <input required type="email" className="input-field" value={form.email} onChange={set('email')} placeholder="you@bank.in" />
                  </div>
                </>
              )}
              {mode === 'login' && (
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1.5">Corporate Email or Employee ID</label>
                  <input required className="input-field" value={form.identifier} onChange={set('identifier')} placeholder="compliance@karnatakafinserve.in" />
                </div>
              )}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Password</label>
                <input required type="password" className="input-field" value={form.password} onChange={set('password')} placeholder="••••••••" />
              </div>

              {error && (
                <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">{error}</div>
              )}

              <button type="submit" disabled={loading} className="btn-primary w-full">
                {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                {mode === 'login' ? 'Sign In' : 'Create Account'}
              </button>
            </form>

            {mode === 'login' && (
              <p className="mt-4 text-xs text-center text-slate-500">
                Demo: compliance@karnatakafinserve.in · BankAudit@2026
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
