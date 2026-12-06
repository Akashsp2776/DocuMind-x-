import { Loader2, FileWarning, FileText, AlertTriangle, IndianRupee, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, formatINR, formatDate } from './api'
import RiskBadge from './RiskBadge.jsx'

function StatCard({ icon: Icon, label, value, accent, sub }) {
  return (
    <div className="card p-5 flex items-start gap-4 animate-fade-up">
      <div className={`w-11 h-11 rounded-xl flex items-center justify-center shrink-0 ${accent}`}>
        <Icon className="w-5 h-5" />
      </div>
      <div className="min-w-0">
        <p className="stat-label">{label}</p>
        <p className="text-2xl font-bold text-slate-900 mt-0.5 truncate">{value}</p>
        {sub && <p className="text-xs text-slate-500 mt-0.5">{sub}</p>}
      </div>
    </div>
  )
}

export default function Dashboard({ onOpenDocument, onNewAudit }) {
  const [stats, setStats] = useState(null)
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function load() {
    setLoading(true)
    setError('')
    Promise.all([api.dashboardStats(), api.auditLogs()])
      .then(([s, l]) => { setStats(s); setLogs(Array.isArray(l) ? l : []) })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin mr-3" /> Loading dashboard…
      </div>
    )
  }
  if (error) {
    return (
      <div className="card p-6 flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-5 h-5" /> {error}
        <button onClick={load} className="btn-secondary ml-auto"><RefreshCw className="w-4 h-4" /> Retry</button>
      </div>
    )
  }

  const sev = stats?.findings_by_severity || { HIGH: 0, MEDIUM: 0, LOW: 0 }
  const sevTotal = sev.HIGH + sev.MEDIUM + sev.LOW || 1

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Compliance Dashboard</h1>
          <p className="text-sm text-slate-500 mt-0.5">Live view of documents audited, findings and billing leakage</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="btn-secondary"><RefreshCw className="w-4 h-4" /> Refresh</button>
          <button onClick={onNewAudit} className="btn-primary">New Audit</button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={FileText} label="Documents Audited" value={stats?.total_documents ?? 0}
          accent="bg-sky-50 text-sky-600" />
        <StatCard icon={FileWarning} label="Total Findings" value={stats?.total_findings ?? 0}
          accent="bg-amber-50 text-amber-600" />
        <StatCard icon={AlertTriangle} label="High-Risk Findings" value={stats?.high_risk_findings ?? 0}
          accent="bg-red-50 text-red-600" />
        <StatCard icon={IndianRupee} label="Billing Leakage Detected" value={formatINR(stats?.total_leakage_inr)}
          accent="bg-emerald-50 text-emerald-600" />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="card p-6 lg:col-span-2">
          <h2 className="font-semibold text-slate-900 mb-4">Findings by Severity</h2>
          <div className="space-y-4">
            {[['HIGH', sev.HIGH, 'bg-red-500'], ['MEDIUM', sev.MEDIUM, 'bg-amber-500'], ['LOW', sev.LOW, 'bg-emerald-500']].map(([label, count, color]) => (
              <div key={label}>
                <div className="flex justify-between text-sm mb-1.5">
                  <span className="font-medium text-slate-600">{label}</span>
                  <span className="font-bold text-slate-900">{count}</span>
                </div>
                <div className="h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div className={`h-full rounded-full ${color} transition-all duration-700`} style={{ width: `${(count / sevTotal) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card lg:col-span-3 overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
            <h2 className="font-semibold text-slate-900">Recent Documents</h2>
          </div>
          {stats?.recent_documents?.length ? (
            <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
              {stats.recent_documents.map((d) => (
                <button key={d.id} onClick={() => onOpenDocument(d.id)}
                  className="w-full px-6 py-3.5 flex items-center gap-4 hover:bg-slate-50 transition-colors text-left">
                  <FileText className="w-5 h-5 text-slate-400 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-800 truncate">{d.document_name}</p>
                    <p className="text-xs text-slate-500">{d.document_type} · {formatDate(d.created_at)}</p>
                  </div>
                  <RiskBadge level={d.overall_risk_score >= 50 ? 'HIGH' : d.overall_risk_score >= 20 ? 'MEDIUM' : 'LOW'} />
                </button>
              ))}
            </div>
          ) : (
            <div className="px-6 py-12 text-center text-sm text-slate-500">
              No documents audited yet. Run your first audit to populate the dashboard.
            </div>
          )}
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100">
          <h2 className="font-semibold text-slate-900">Audit Activity Log</h2>
        </div>
        {logs.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-slate-100">
                  <th className="px-6 py-3 font-semibold">Document</th>
                  <th className="px-6 py-3 font-semibold">Officer</th>
                  <th className="px-6 py-3 font-semibold">Mode</th>
                  <th className="px-6 py-3 font-semibold text-right">Findings</th>
                  <th className="px-6 py-3 font-semibold text-right">High Risk</th>
                  <th className="px-6 py-3 font-semibold text-right">Leakage</th>
                  <th className="px-6 py-3 font-semibold">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.slice(0, 12).map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-6 py-3 font-medium text-slate-800 max-w-48 truncate">{l.file_name}</td>
                    <td className="px-6 py-3 text-slate-600">{l.user_name}</td>
                    <td className="px-6 py-3">
                      <span className={`px-2 py-0.5 rounded-md text-xs font-semibold ${l.mode === 'invoice' ? 'bg-emerald-50 text-emerald-700' : 'bg-sky-50 text-sky-700'}`}>
                        {l.mode}
                      </span>
                    </td>
                    <td className="px-6 py-3 text-right text-slate-700">{l.findings_count}</td>
                    <td className={`px-6 py-3 text-right font-semibold ${l.high_risk_count > 0 ? 'text-red-600' : 'text-slate-400'}`}>{l.high_risk_count}</td>
                    <td className="px-6 py-3 text-right text-slate-700">{formatINR(l.leakage_inr)}</td>
                    <td className="px-6 py-3 text-slate-500 whitespace-nowrap">{formatDate(l.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="px-6 py-10 text-center text-sm text-slate-500">No audit activity recorded yet.</p>
        )}
      </div>
    </div>
  )
}
