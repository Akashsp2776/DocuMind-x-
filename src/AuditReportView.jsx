import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  ScanSearch,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { api, formatDate, formatINR, severityOf } from './api'
import { Bar, EmptyState, ErrorBlock, LoadingBlock, Pill, useToast } from './ui'
import RiskBadge from './RiskBadge'

const SEVERITIES = ['Critical', 'High', 'Medium', 'Low']

export default function AuditReportView({ documentId, onNavigate, permissions = {} }) {
  const { push } = useToast()
  const [data, setData] = useState(null)
  const [missing, setMissing] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [filter, setFilter] = useState('All')

  const load = useCallback(async () => {
    if (!documentId) return
    setLoading(true)
    setError('')
    setMissing(false)
    try {
      const result = await api.auditDetail(documentId)
      setData(result)
    } catch (err) {
      if (err.status === 404) setMissing(true)
      else setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [documentId])

  useEffect(() => {
    load()
  }, [load])

  const runAudit = async () => {
    setBusy('audit')
    try {
      await api.runAudit(documentId)
      push('Audit completed and saved.')
      await load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const download = async () => {
    setBusy('report')
    try {
      await api.downloadReport(documentId, `${data?.document?.document_name || 'audit'}-report.pdf`)
      push('PDF report downloaded.')
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const reconcile = async () => {
    setBusy('recon')
    try {
      await api.runReconciliation(documentId)
      push('Invoice reconciliation saved.')
      await load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  if (loading) return <LoadingBlock label="Loading audit results…" rows={5} />
  if (error) return <ErrorBlock message={error} onRetry={load} />

  if (missing) {
    return (
      <div className="card">
        <EmptyState
          icon={ScanSearch}
          title="This document has not been audited yet"
          description="Run the Gemini + LangGraph pipeline to generate explainable findings, then return here for the full report."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <button onClick={runAudit} disabled={busy === 'audit'} className="btn-primary">
                {busy === 'audit' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                Run AI audit
              </button>
              <button onClick={() => onNavigate('documents')} className="btn-secondary">
                Back to documents
              </button>
            </div>
          }
        />
      </div>
    )
  }

  const audit = data?.audit || {}
  const document = data?.document || {}
  const findings = data?.findings || []
  const reconciliation = data?.reconciliation || {}
  const counts = audit.severity_counts || {}
  const total = SEVERITIES.reduce((sum, level) => sum + (counts[level] || 0), 0) || findings.length
  const visible = filter === 'All' ? findings : findings.filter((f) => f.severity === filter)

  return (
    <>
      <button
        onClick={() => onNavigate('audit-history')}
        className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-slate-800"
      >
        <ArrowLeft className="h-4 w-4" /> Audit history
      </button>

      <section className="card overflow-hidden">
        <div className="bg-navy-900 px-6 py-5 text-white">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-sky-300">
                DocuMind-X audit report
              </p>
              <h1 className="mt-1 truncate text-xl font-bold">{document.document_name}</h1>
              <p className="mt-1 text-xs text-slate-300">
                {document.category} · {document.original_filename} · {document.page_count ?? '—'} pages
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button onClick={download} disabled={busy === 'report'} className="btn-onDark">
                {busy === 'report' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                PDF report
              </button>
              {permissions.can_run_audits && (
                <button onClick={runAudit} disabled={busy === 'audit'} className="btn-onDark">
                  {busy === 'audit' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  Re-run
                </button>
              )}
            </div>
          </div>

          <dl className="mt-5 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
            <div>
              <dt className="text-slate-400">Audited</dt>
              <dd className="mt-0.5 font-semibold text-white">{formatDate(audit.audited_at)}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Audit owner</dt>
              <dd className="mt-0.5 font-semibold text-white">{audit.audited_by_name || '—'}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Engine</dt>
              <dd className="mt-0.5 font-semibold text-white">
                {audit.engine || 'rules'}
                {audit.model ? ` · ${audit.model}` : ''}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Policies applied</dt>
              <dd className="mt-0.5 font-semibold text-white">{audit.policies_retrieved ?? '—'}</dd>
            </div>
          </dl>
        </div>

        <div className="grid gap-5 p-6 lg:grid-cols-3">
          <div className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-slate-50/70 p-5">
            <p className="stat-label">Overall risk score</p>
            <p className="mt-1 text-5xl font-black tracking-tight text-slate-900">{audit.risk_score ?? 0}</p>
            <p className="text-xs font-medium text-slate-400">out of 100</p>
            <div className="mt-3">
              <RiskBadge severity={severityOf(audit.risk_score)} showScore={false} />
            </div>
          </div>

          <div className="lg:col-span-2">
            <p className="stat-label mb-2">Severity distribution</p>
            <div className="space-y-2.5">
              {SEVERITIES.map((level) => (
                <Bar
                  key={level}
                  label={level}
                  value={counts[level] || 0}
                  total={total}
                  color={
                    level === 'Critical'
                      ? 'bg-red-500'
                      : level === 'High'
                        ? 'bg-orange-500'
                        : level === 'Medium'
                          ? 'bg-amber-400'
                          : 'bg-emerald-500'
                  }
                />
              ))}
            </div>
            <p className="mt-3 text-xs text-slate-500">
              <span className="font-semibold text-slate-600">Scoring basis: </span>
              {audit.score_explanation || 'Weighted by policy risk weight and severity of each detected gap.'}
            </p>
          </div>
        </div>
      </section>

      {audit.summary && (
        <section className="card p-5">
          <h2 className="mb-1.5 text-sm font-bold text-slate-900">Executive summary</h2>
          <p className="text-sm leading-relaxed text-slate-600">{audit.summary}</p>
          {(audit.warnings || []).length > 0 && (
            <ul className="mt-3 space-y-1">
              {audit.warnings.map((warning) => (
                <li key={warning} className="flex items-start gap-1.5 text-xs text-amber-700">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {warning}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <section className="card p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-slate-900">
            Findings <span className="font-normal text-slate-400">({findings.length})</span>
          </h2>
          <div className="flex flex-wrap gap-1">
            {['All', ...SEVERITIES].map((level) => (
              <button
                key={level}
                onClick={() => setFilter(level)}
                className={`rounded-full px-2.5 py-1 text-xs font-semibold transition ${
                  filter === level ? 'bg-navy-900 text-white' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
                }`}
              >
                {level}
              </button>
            ))}
          </div>
        </div>

        {visible.length === 0 ? (
          <EmptyState
            icon={ShieldCheck}
            title={findings.length === 0 ? 'No policy violations detected' : 'No findings at this severity'}
            description={
              findings.length === 0
                ? 'The retrieved policies were satisfied by the clauses in this document.'
                : 'Try a different severity filter to see the remaining findings.'
            }
          />
        ) : (
          <ul className="space-y-3">
            {visible.map((finding) => (
              <li key={finding.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <RiskBadge severity={finding.severity} score={finding.risk_score} />
                  <p className="min-w-0 flex-1 text-sm font-bold text-slate-900">{finding.finding_title}</p>
                  {finding.needs_verification ? (
                    <Pill tone="amber">needs manual verification</Pill>
                  ) : (
                    <Pill tone="emerald">evidence matched</Pill>
                  )}
                </div>

                <p className="mt-2 text-sm leading-relaxed text-slate-600">{finding.finding_description}</p>

                <div className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <p className="font-semibold uppercase tracking-wide text-slate-400">Policy reference</p>
                    <p className="mt-0.5 text-slate-700">
                      {finding.policy_id || '—'}
                      {finding.policy_name ? ` · ${finding.policy_name}` : ''}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <p className="font-semibold uppercase tracking-wide text-slate-400">Source page</p>
                    <p className="mt-0.5 text-slate-700">{finding.page_number ? `Page ${finding.page_number}` : 'Not located'}</p>
                  </div>
                </div>

                {finding.evidence_text && (
                  <blockquote className="mt-2.5 border-l-2 border-sky-300 bg-sky-50/50 px-3 py-2 text-xs italic leading-relaxed text-slate-600">
                    “{finding.evidence_text}”
                  </blockquote>
                )}

                {finding.recommendation && (
                  <p className="mt-2.5 text-xs leading-relaxed text-slate-600">
                    <span className="font-semibold text-slate-700">Recommended action: </span>
                    {finding.recommendation}
                  </p>
                )}

                {finding.corrective_clause && (
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                    <span className="font-semibold text-slate-700">Suggested clause: </span>
                    {finding.corrective_clause}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-slate-900">Invoice reconciliation</h2>
          {permissions.can_run_audits && (
            <button onClick={reconcile} disabled={busy === 'recon'} className="btn-secondary">
              {busy === 'recon' ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
              {reconciliation.rows?.length ? 'Re-run reconciliation' : 'Run reconciliation'}
            </button>
          )}
        </div>

        {!reconciliation.rows?.length ? (
          <EmptyState
            icon={CheckCircle2}
            title="No reconciliation stored"
            description="Run the invoice-versus-contract comparison to persist line-item differences."
          />
        ) : (
          <>
            <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Line items', reconciliation.summary?.rows ?? reconciliation.rows.length],
                ['Exceptions', reconciliation.summary?.exceptions ?? 0],
                ['Exposure', formatINR(reconciliation.summary?.exposure ?? 0)],
                ['Net difference', formatINR(reconciliation.summary?.net_difference ?? 0)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl border border-slate-200 p-3">
                  <p className="stat-label">{label}</p>
                  <p className="mt-0.5 text-lg font-bold text-slate-900">{value}</p>
                </div>
              ))}
            </div>
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Line item</th>
                    <th className="text-right">Contract</th>
                    <th className="text-right">Invoiced</th>
                    <th className="text-right">Difference</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {reconciliation.rows.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <p className="font-medium text-slate-800">{row.line_item}</p>
                        {row.explanation && <p className="text-xs text-slate-400">{row.explanation}</p>}
                      </td>
                      <td className="text-right tabular-nums text-slate-600">{formatINR(row.contractual_amount)}</td>
                      <td className="text-right tabular-nums text-slate-600">{formatINR(row.invoiced_amount)}</td>
                      <td
                        className={`text-right font-semibold tabular-nums ${
                          Number(row.difference_amount) > 0 ? 'text-red-600' : 'text-slate-600'
                        }`}
                      >
                        {formatINR(row.difference_amount)}
                      </td>
                      <td>
                        <Pill
                          tone={
                            row.reconciliation_status === 'matched'
                              ? 'emerald'
                              : row.reconciliation_status === 'human_review'
                                ? 'amber'
                                : 'red'
                          }
                        >
                          {String(row.reconciliation_status).replace(/_/g, ' ')}
                        </Pill>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      {(audit.trace || []).length > 0 && (
        <section className="card p-5">
          <h2 className="mb-2 text-sm font-bold text-slate-900">LangGraph execution trace</h2>
          <ol className="space-y-1.5">
            {audit.trace.map((step, index) => (
              <li key={index} className="flex items-start gap-2 text-xs text-slate-500">
                <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-500">
                  {index + 1}
                </span>
                <span>
                  <span className="font-semibold text-slate-700">{step.node || step.name || 'node'}</span>
                  {step.detail || step.summary ? ` — ${step.detail || step.summary}` : ''}
                </span>
              </li>
            ))}
          </ol>
        </section>
      )}

      <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-800">
        <strong>Human verification required.</strong> DocuMind-X findings are AI-assisted and cite the page-level evidence
        used to produce them. Confirm every finding with a qualified reviewer before taking contractual or financial action.
        Sample policies shipped with this build are demonstration content, not verified legal advice.
      </p>
    </>
  )
}
