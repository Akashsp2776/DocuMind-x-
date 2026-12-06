import { useState } from 'react'
import { ArrowRight, FileSearch, Loader2, Lock, ShieldCheck, Sparkles } from 'lucide-react'
import { api, saveSession } from './api'

const ROLES = ['Auditor', 'Viewer']

const DEMO = [
  ['Admin', 'admin@documind-x.demo'],
  ['Auditor', 'auditor@documind-x.demo'],
  ['Viewer', 'viewer@documind-x.demo'],
]

export default function AuthScreen({ onLogin }) {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({
    identifier: '',
    password: '',
    full_name: '',
    employee_id: '',
    email: '',
    bank_name: '',
    role: 'Auditor',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const result =
        mode === 'login'
          ? await api.login(form.identifier.trim(), form.password)
          : await api.register({
              full_name: form.full_name.trim(),
              email: (form.email || form.identifier).trim(),
              password: form.password,
              employee_id: form.employee_id.trim() || null,
              bank_name: form.bank_name.trim() || null,
              role: form.role,
            })
      saveSession(result)
      onLogin(result)
    } catch (err) {
      setError(err.message || 'Unable to sign in.')
    } finally {
      setLoading(false)
    }
  }

  const useDemo = (email) => {
    setMode('login')
    setError('')
    setForm((f) => ({ ...f, identifier: email, password: 'DocuMind@2026' }))
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-navy-900 p-10 text-white lg:flex">
        <div
          className="pointer-events-none absolute inset-0 opacity-40"
          style={{
            background:
              'radial-gradient(60rem 30rem at 15% 0%, rgba(14,165,233,0.30), transparent 60%), radial-gradient(40rem 24rem at 90% 90%, rgba(37,99,235,0.25), transparent 60%)',
          }}
        />
        <div className="relative">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-sky-500/20 ring-1 ring-sky-400/40">
              <FileSearch className="h-5 w-5 text-sky-300" />
            </span>
            <div>
              <p className="text-lg font-bold tracking-tight">DocuMind-X</p>
              <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">BFSI Compliance Intelligence</p>
            </div>
          </div>

          <h1 className="mt-14 max-w-md text-3xl font-bold leading-tight tracking-tight">
            Multi-modal audit of legacy contracts, policies and invoices.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-300">
            PyMuPDF extracts every clause, a LangGraph workflow retrieves the matching compliance policy, and Gemini
            verifies each finding with page-level evidence before anything is stored in SQLite.
          </p>

          <ul className="mt-8 space-y-3 text-sm text-slate-200">
            {[
              'Explainable findings with page references and evidence text',
              'Deterministic Decimal invoice reconciliation',
              'Downloadable PDF audit reports',
              'Role-based access for Admin, Auditor and Viewer',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="relative rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-400">Demo accounts</p>
          <div className="mt-2 grid gap-1.5">
            {DEMO.map(([role, email]) => (
              <button
                key={email}
                type="button"
                onClick={() => useDemo(email)}
                className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-xs text-slate-200 transition hover:bg-white/10"
              >
                <span className="font-semibold text-white">{role}</span>
                <span className="truncate text-slate-400">{email}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-sky-400" />
              </button>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-slate-400">
            Shared demo password: <span className="font-mono text-slate-300">DocuMind@2026</span>
          </p>
        </div>
      </aside>

      <main className="flex items-center justify-center bg-slate-100 p-6">
        <div className="w-full max-w-md">
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-900">
              <FileSearch className="h-5 w-5 text-sky-300" />
            </span>
            <div>
              <p className="font-bold tracking-tight text-slate-900">DocuMind-X</p>
              <p className="text-[10px] uppercase tracking-[0.18em] text-slate-500">BFSI Compliance Intelligence</p>
            </div>
          </div>

          <div className="card animate-fade-up p-6">
            <div className="mb-5 flex rounded-xl bg-slate-100 p-1">
              {['login', 'register'].map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => {
                    setMode(option)
                    setError('')
                  }}
                  className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold capitalize transition ${
                    mode === option ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  {option === 'login' ? 'Sign in' : 'Register'}
                </button>
              ))}
            </div>

            <form onSubmit={submit} className="space-y-3.5">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="label">Full name</label>
                    <input required className="input" value={form.full_name} onChange={set('full_name')} placeholder="Ananya Rao" />
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="label">Work email</label>
                      <input
                        required
                        type="email"
                        className="input"
                        value={form.email}
                        onChange={set('email')}
                        placeholder="ananya@bank.in"
                      />
                    </div>
                    <div>
                      <label className="label">Employee ID</label>
                      <input className="input" value={form.employee_id} onChange={set('employee_id')} placeholder="EMP-1042" />
                    </div>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="label">Institution</label>
                      <input className="input" value={form.bank_name} onChange={set('bank_name')} placeholder="Karnataka Finserve" />
                    </div>
                    <div>
                      <label className="label">Requested role</label>
                      <select className="input" value={form.role} onChange={set('role')}>
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                </>
              )}

              {mode === 'login' && (
                <div>
                  <label className="label">Email or employee ID</label>
                  <input
                    required
                    className="input"
                    value={form.identifier}
                    onChange={set('identifier')}
                    placeholder="auditor@documind-x.demo"
                    autoComplete="username"
                  />
                </div>
              )}

              <div>
                <label className="label">Password</label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    required
                    type="password"
                    className="input pl-9"
                    value={form.password}
                    onChange={set('password')}
                    placeholder="••••••••"
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  />
                </div>
                {mode === 'register' && (
                  <p className="mt-1 text-[11px] text-slate-400">
                    Minimum 8 characters. Admin accounts are provisioned by an existing administrator only.
                  </p>
                )}
              </div>

              {error && (
                <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">{error}</p>
              )}

              <button type="submit" disabled={loading} className="btn-primary w-full">
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {mode === 'login' ? 'Sign in to DocuMind-X' : 'Create account'}
              </button>
            </form>

            <div className="mt-5 rounded-xl bg-slate-50 p-3 lg:hidden">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Demo sign-in</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {DEMO.map(([role, email]) => (
                  <button
                    key={email}
                    type="button"
                    onClick={() => useDemo(email)}
                    className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600"
                  >
                    {role}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <p className="mt-4 text-center text-[11px] leading-relaxed text-slate-400">
            Demonstration project for Visionet Talent Quest Techthon 2026 · BFSI + AI track. Findings support human
            review and are not legal advice.
          </p>
        </div>
      </main>
    </div>
  )
}
