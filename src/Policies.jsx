import { useEffect, useState } from 'react'
import { Loader2, AlertTriangle, ShieldCheck, Scale, RefreshCcw, ReceiptText } from 'lucide-react'
import { api } from './api'

const ICONS = {
  'Data Residency': ShieldCheck,
  Liability: Scale,
  'Term & Renewal': RefreshCcw,
  Billing: ReceiptText,
}

export default function Policies() {
  const [policies, setPolicies] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.policies().then((p) => setPolicies(p.policies || [])).catch((e) => setError(e.message))
  }, [])

  if (error) {
    return (
      <div className="card p-6 flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-5 h-5" /> {error}
      </div>
    )
  }
  if (!policies) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin mr-3" /> Loading policies…
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Compliance Policy Playbook</h1>
        <p className="text-sm text-slate-500 mt-0.5">Active policies the AI audits every document against</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {policies.map((p) => {
          const Icon = ICONS[p.category] || ShieldCheck
          return (
            <div key={p.id} className="card p-6 animate-fade-up">
              <div className="flex items-start gap-4">
                <div className="w-11 h-11 rounded-xl bg-sky-50 text-sky-600 flex items-center justify-center shrink-0">
                  <Icon className="w-5 h-5" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-mono font-semibold text-sky-700 bg-sky-50 border border-sky-100 rounded px-1.5 py-0.5">{p.policy_code}</span>
                    <span className="text-xs text-slate-400 uppercase tracking-wide">{p.category}</span>
                  </div>
                  <h3 className="font-semibold text-slate-900 mt-1.5">{p.policy_name}</h3>
                  <p className="text-sm text-slate-600 leading-relaxed mt-1.5">{p.policy_description}</p>
                  {p.required_clause && (
                    <p className="text-xs text-slate-500 mt-2"><span className="font-semibold">Required clause:</span> {p.required_clause}</p>
                  )}
                </div>
                <div className="text-right shrink-0">
                  <p className="stat-label">Weight</p>
                  <p className="text-lg font-bold text-slate-800">{Math.round(p.risk_weight)}</p>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
