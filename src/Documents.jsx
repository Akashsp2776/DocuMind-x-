import { useEffect, useState } from 'react'
import { Loader2, FileText, AlertTriangle, FileSearch } from 'lucide-react'
import { api, formatINR, formatDate } from './api'
import RiskBadge from './RiskBadge.jsx'

export default function Documents({ onOpenDocument, onNewAudit }) {
  const [docs, setDocs] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.documents().then((d) => setDocs(d.documents || [])).catch((e) => setError(e.message))
  }, [])

  if (error) {
    return (
      <div className="card p-6 flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-5 h-5" /> {error}
      </div>
    )
  }
  if (!docs) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin mr-3" /> Loading documents…
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Documents</h1>
          <p className="text-sm text-slate-500 mt-0.5">All documents processed through the DocuMind-X pipeline</p>
        </div>
        <button onClick={onNewAudit} className="btn-primary">New Audit</button>
      </div>

      <div className="card overflow-hidden">
        {docs.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-slate-100">
                  <th className="px-6 py-3 font-semibold">Document</th>
                  <th className="px-6 py-3 font-semibold">Type</th>
                  <th className="px-6 py-3 font-semibold">Status</th>
                  <th className="px-6 py-3 font-semibold text-right">Risk Score</th>
                  <th className="px-6 py-3 font-semibold">Uploaded</th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50 transition-colors cursor-pointer" onClick={() => onOpenDocument(d.id)}>
                    <td className="px-6 py-3.5">
                      <div className="flex items-center gap-3">
                        <FileText className="w-5 h-5 text-slate-400 shrink-0" />
                        <div>
                          <p className="font-medium text-slate-800">{d.document_name}</p>
                          <p className="text-xs text-slate-500">{d.original_filename}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-3.5 capitalize text-slate-600">{d.document_type}</td>
                    <td className="px-6 py-3.5">
                      <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-emerald-50 text-emerald-700">{d.processing_status}</span>
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <RiskBadge level={d.overall_risk_score >= 50 ? 'HIGH' : d.overall_risk_score >= 20 ? 'MEDIUM' : 'LOW'} />
                      <span className="ml-2 text-slate-600">{Math.round(d.overall_risk_score)}</span>
                    </td>
                    <td className="px-6 py-3.5 text-slate-500 whitespace-nowrap">{formatDate(d.created_at)}</td>
                    <td className="px-6 py-3.5 text-right text-sky-600 font-medium text-xs">View</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="px-6 py-16 text-center">
            <FileSearch className="w-10 h-10 text-slate-300 mx-auto mb-3" />
            <p className="text-sm text-slate-500">No documents yet — run your first audit.</p>
          </div>
        )}
      </div>
    </div>
  )
}
