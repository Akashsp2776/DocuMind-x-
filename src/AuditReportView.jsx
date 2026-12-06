import { Printer, IndianRupee } from 'lucide-react'
import RiskBadge from './RiskBadge.jsx'
import { formatINR } from './api'

export default function AuditReportView({ bundle, summary, detections, leakage, documentId }) {
  const doc = bundle?.document || {}
  const findings = bundle?.findings || []
  const reconciliations = bundle?.reconciliations || []
  const score = doc.overall_risk_score ?? (findings.length ? findings.reduce((a, f) => a + (f.risk_score || 0), 0) : 0)

  return (
    <div className="space-y-6">
      <div className="card p-6 print-full">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900">{doc.document_name || doc.original_filename || 'Audit Report'}</h2>
            <p className="text-sm text-slate-500 mt-0.5 capitalize">
              {doc.document_type || 'contract'} mode{doc.created_at ? ` · audited ${new Date(doc.created_at.replace('Z', '+00:00')).toLocaleString('en-IN')}` : ''}
            </p>
          </div>
          <div className="flex items-center gap-4">
            <div className="text-right">
              <p className="stat-label">Risk Score</p>
              <p className={`text-3xl font-bold ${score >= 50 ? 'text-red-600' : score >= 20 ? 'text-amber-600' : 'text-emerald-600'}`}>
                {Math.round(score)}<span className="text-base text-slate-400">/100</span>
              </p>
            </div>
            <button onClick={() => window.print()} className="btn-secondary no-print">
              <Printer className="w-4 h-4" /> Print / PDF
            </button>
          </div>
        </div>

        {summary && (
          <div className="mt-5 rounded-xl bg-slate-50 border border-slate-200 p-4">
            <p className="stat-label mb-1">AI Document Summary</p>
            <p className="text-sm text-slate-700 leading-relaxed">{summary}</p>
          </div>
        )}

        {detections?.length > 0 && (
          <div className="mt-4">
            <p className="stat-label mb-2">Visual Detections (stamps / signatures / margin notes)</p>
            <ul className="space-y-1.5">
              {detections.map((d, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-slate-700">
                  <span className="w-1.5 h-1.5 rounded-full bg-sky-500 mt-1.5 shrink-0" />{d}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {leakage > 0 && (
        <div className="card p-6 border-emerald-200 bg-emerald-50/50 print-full">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center">
              <IndianRupee className="w-5 h-5" />
            </div>
            <div>
              <p className="stat-label">Billing Leakage Detected</p>
              <p className="text-2xl font-bold text-emerald-700">{formatINR(leakage)}</p>
            </div>
          </div>
        </div>
      )}

      <div className="card overflow-hidden print-full">
        <div className="px-6 py-4 border-b border-slate-100">
          <h2 className="font-semibold text-slate-900">Findings ({findings.length})</h2>
        </div>
        {findings.length ? (
          <div className="divide-y divide-slate-100">
            {findings.map((f, i) => (
              <div key={f.id || i} className="px-6 py-5">
                <div className="flex flex-wrap items-center gap-3 mb-2">
                  <RiskBadge level={f.severity} />
                  <span className="text-sm font-semibold text-slate-800">{f.finding_title}</span>
                  {f.page_number ? <span className="text-xs text-slate-500">Page {f.page_number}</span> : null}
                  {f.policy_id ? <span className="text-xs font-mono text-slate-400">{f.policy_id}</span> : null}
                </div>
                <p className="text-sm text-slate-600 leading-relaxed">{f.finding_description}</p>
                {f.recommendation && (
                  <div className="mt-2.5 rounded-lg bg-sky-50 border border-sky-100 px-3.5 py-2.5">
                    <p className="text-xs font-semibold text-sky-700 mb-0.5">Recommended redline</p>
                    <p className="text-sm text-sky-800">{f.recommendation}</p>
                  </div>
                )}
                {f.evidence_text && (
                  <p className="mt-2 text-xs text-slate-400 italic">Evidence: {f.evidence_text}</p>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="px-6 py-10 text-center text-sm text-slate-500">No findings recorded for this document.</p>
        )}
      </div>

      {reconciliations?.length > 0 && (
        <div className="card overflow-hidden print-full">
          <div className="px-6 py-4 border-b border-slate-100">
            <h2 className="font-semibold text-slate-900">Invoice Reconciliation</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-slate-100">
                  <th className="px-6 py-3 font-semibold">Line Item</th>
                  <th className="px-6 py-3 font-semibold">Contract Ref</th>
                  <th className="px-6 py-3 font-semibold text-right">Invoiced</th>
                  <th className="px-6 py-3 font-semibold text-right">Difference</th>
                  <th className="px-6 py-3 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reconciliations.map((r) => (
                  <tr key={r.id}>
                    <td className="px-6 py-3 text-slate-800">{r.line_item}</td>
                    <td className="px-6 py-3 text-slate-500">{r.contract_reference || '—'}</td>
                    <td className="px-6 py-3 text-right">{formatINR(r.invoiced_amount)}</td>
                    <td className="px-6 py-3 text-right font-semibold text-red-600">{formatINR(r.difference_amount)}</td>
                    <td className="px-6 py-3">
                      <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-red-50 text-red-700">{r.reconciliation_status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
