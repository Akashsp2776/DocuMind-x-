import { useCallback, useEffect, useState } from 'react'
import { Download, History, Search, ShieldCheck } from 'lucide-react'
import { api, formatDate, severityOf } from './api'
import { EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'
import RiskBadge from './RiskBadge'

export default function AuditHistory({ onNavigate }) {
  const { push } = useToast()
  const [audits, setAudits] = useState([])
  const [filters, setFilters] = useState({ search: '', severity: 'All', date_from: '', date_to: '' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.audits(filters)
      setAudits(data.audits || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    const timer = setTimeout(load, 220)
    return () => clearTimeout(timer)
  }, [load])

  const download = async (audit) => {
    setDownloading(audit.id)
    try {
      const name = await api.downloadReport(audit.id, `${audit.document_name || 'audit'}-report.pdf`)
      push(`Downloaded ${name}`)
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setDownloading(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Audit History"
        subtitle="Every persisted audit with its risk score, severity mix and downloadable PDF report."
      />

      <div className="card flex flex-wrap items-center gap-2.5 p-4">
        <div className="relative min-w-[12rem] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            className="input pl-9"
            placeholder="Search audited documents…"
            value={filters.search}
            onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value }))}
          />
        </div>
        <select
          className="input w-auto"
          value={filters.severity}
          onChange={(e) => setFilters((f) => ({ ...f, severity: e.target.value }))}
        >
          <option value="All">Any severity</option>
          {['Critical', 'High', 'Medium', 'Low'].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
          From
          <input
            type="date"
            className="input w-auto"
            value={filters.date_from}
            onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value }))}
          />
        </label>
        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
          To
          <input
            type="date"
            className="input w-auto"
            value={filters.date_to}
            onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value }))}
          />
        </label>
      </div>

      {error && <ErrorBlock message={error} onRetry={load} />}
      {loading ? (
        <LoadingBlock label="Loading audit history…" rows={4} />
      ) : audits.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={History}
            title="No audits recorded"
            description="Run an AI audit on a stored document and it will appear here with its findings."
          />
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Audit date</th>
                  <th>Status</th>
                  <th>Risk score</th>
                  <th>Severity mix</th>
                  <th>Findings</th>
                  <th>Engine</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {audits.map((audit) => {
                  const counts = audit.severity_counts || {}
                  return (
                    <tr key={audit.id}>
                      <td>
                        <button
                          onClick={() => onNavigate('audit-detail', { documentId: audit.id })}
                          className="text-left font-medium text-slate-800 hover:text-sky-700"
                        >
                          {audit.document_name}
                          <span className="block text-xs font-normal text-slate-400">{audit.category}</span>
                        </button>
                      </td>
                      <td className="whitespace-nowrap text-slate-500">{formatDate(audit.audit_date)}</td>
                      <td>
                        <Pill tone={audit.processing_status === 'failed' ? 'red' : 'emerald'}>
                          {audit.processing_status}
                        </Pill>
                      </td>
                      <td>
                        <RiskBadge severity={severityOf(audit.overall_risk_score)} score={audit.overall_risk_score} />
                      </td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {['Critical', 'High', 'Medium', 'Low']
                            .filter((level) => counts[level])
                            .map((level) => (
                              <Pill
                                key={level}
                                tone={level === 'Critical' ? 'red' : level === 'High' ? 'amber' : level === 'Medium' ? 'sky' : 'emerald'}
                              >
                                {level[0]}: {counts[level]}
                              </Pill>
                            ))}
                          {Object.values(counts).every((v) => !v) && (
                            <span className="flex items-center gap-1 text-xs text-emerald-600">
                              <ShieldCheck className="h-3.5 w-3.5" /> clean
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="font-semibold text-slate-700">{audit.findings_count ?? 0}</td>
                      <td>
                        <Pill tone={String(audit.engine || '').includes('gemini') ? 'emerald' : 'slate'}>
                          {audit.engine || 'rules'}
                        </Pill>
                      </td>
                      <td>
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => download(audit)}
                            disabled={downloading === audit.id}
                            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-sky-50 hover:text-sky-600"
                            title="Download PDF report"
                          >
                            <Download className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => onNavigate('audit-detail', { documentId: audit.id })}
                            className="text-xs font-semibold text-sky-600 hover:text-sky-700"
                          >
                            Open
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  )
}
