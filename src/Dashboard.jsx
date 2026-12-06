import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  BadgeCheck,
  ClipboardList,
  FileStack,
  FileWarning,
  Gauge,
  Receipt,
  RefreshCw,
  ScanSearch,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import { api, formatDate, formatINR, severityOf } from './api'
import { ActivityChart, Bar, EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, StatCard } from './ui'
import RiskBadge from './RiskBadge'

const SEVERITY_COLORS = {
  Critical: 'bg-red-500',
  High: 'bg-orange-500',
  Medium: 'bg-amber-400',
  Low: 'bg-emerald-500',
}

export default function Dashboard({ permissions = {}, onNavigate }) {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)

  const load = useCallback(async (soft = false) => {
    if (soft) setRefreshing(true)
    else setLoading(true)
    setError('')
    try {
      setStats(await api.dashboardStats())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) return <LoadingBlock label="Loading compliance dashboard…" rows={4} />
  if (error) return <ErrorBlock message={error} onRetry={() => load()} />

  const totals = stats?.totals || {}
  const severity = stats?.severity || { Critical: 0, High: 0, Medium: 0, Low: 0 }
  const recon = stats?.reconciliation || {}
  const findingsTotal = totals.findings || 0

  const quickActions = (
    <>
      <button onClick={() => load(true)} className="btn-secondary" disabled={refreshing}>
        <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} /> Refresh
      </button>
      {permissions.can_run_audits && (
        <button onClick={() => onNavigate('audit')} className="btn-primary">
          <ScanSearch className="h-4 w-4" /> Run AI audit
        </button>
      )}
    </>
  )

  return (
    <>
      <PageHeader
        title="Compliance Dashboard"
        subtitle={`Live figures from the DocuMind-X database · updated ${formatDate(stats?.generated_at)}`}
        actions={quickActions}
      />

      {!stats?.has_data && (
        <div className="card flex flex-wrap items-center gap-3 border-sky-200 bg-sky-50/70 p-4">
          <Upload className="h-5 w-5 text-sky-600" />
          <p className="flex-1 text-sm text-sky-900">
            No documents yet. Upload a contract or invoice to generate real audit findings — or run{' '}
            <code className="rounded bg-white px-1.5 py-0.5 text-xs">python seed_demo.py</code> for sample data.
          </p>
          {permissions.can_upload_documents && (
            <button onClick={() => onNavigate('documents')} className="btn-primary">
              Upload document
            </button>
          )}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={FileStack}
          label="Total documents"
          value={totals.documents ?? 0}
          sub={`${totals.invoices ?? 0} invoices · ${(totals.documents ?? 0) - (totals.invoices ?? 0)} contracts`}
          accent="bg-sky-50 text-sky-600"
        />
        <StatCard
          icon={BadgeCheck}
          label="Documents audited"
          value={totals.audited ?? 0}
          sub={`${totals.pending ?? 0} pending · ${totals.failed ?? 0} failed`}
          accent="bg-emerald-50 text-emerald-600"
        />
        <StatCard
          icon={AlertTriangle}
          label="Critical + high findings"
          value={(severity.Critical || 0) + (severity.High || 0)}
          sub={`${findingsTotal} findings in total`}
          accent="bg-red-50 text-red-600"
        />
        <StatCard
          icon={Receipt}
          label="Invoice exposure"
          value={formatINR(recon.exposure ?? 0)}
          sub={`${recon.exceptions ?? 0} exceptions across ${recon.documents ?? 0} invoices`}
          accent="bg-amber-50 text-amber-600"
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Audit activity</h2>
              <p className="text-xs text-slate-500">Uploads and audits over the last 14 days</p>
            </div>
            <Gauge className="h-4 w-4 text-slate-400" />
          </div>
          <ActivityChart activity={stats?.activity || []} />
        </section>

        <section className="card p-5">
          <h2 className="mb-4 text-sm font-bold text-slate-900">Risk distribution</h2>
          {findingsTotal === 0 ? (
            <EmptyState icon={ShieldCheck} title="No findings yet" description="Run an audit to populate risk levels." />
          ) : (
            <div className="space-y-3.5">
              {['Critical', 'High', 'Medium', 'Low'].map((level) => (
                <Bar
                  key={level}
                  label={level}
                  value={severity[level] || 0}
                  total={findingsTotal}
                  color={SEVERITY_COLORS[level]}
                />
              ))}
            </div>
          )}
          <div className="mt-5 rounded-xl bg-slate-50 p-3.5">
            <p className="stat-label">Average document risk</p>
            <div className="mt-1 flex items-end gap-2">
              <span className="text-2xl font-bold text-slate-900">{totals.average_risk ?? 0}</span>
              <span className="mb-1 text-xs text-slate-500">/ 100</span>
              <span className="mb-1 ml-auto">
                <RiskBadge severity={severityOf(totals.average_risk)} />
              </span>
            </div>
          </div>
        </section>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <section className="card p-5">
          <h2 className="mb-4 text-sm font-bold text-slate-900">Findings by policy category</h2>
          {(stats?.findings_by_category || []).length === 0 ? (
            <EmptyState icon={ClipboardList} title="Nothing flagged yet" />
          ) : (
            <div className="space-y-3.5">
              {stats.findings_by_category.slice(0, 6).map((row) => (
                <Bar
                  key={row.category}
                  label={row.category}
                  value={row.count}
                  total={Math.max(1, ...stats.findings_by_category.map((r) => r.count))}
                  color="bg-sky-500"
                />
              ))}
            </div>
          )}
        </section>

        <section className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Recent documents</h2>
            <button onClick={() => onNavigate('documents')} className="text-xs font-semibold text-sky-600 hover:text-sky-700">
              View all
            </button>
          </div>
          {(stats?.recent_documents || []).length === 0 ? (
            <EmptyState icon={FileStack} title="No documents uploaded" />
          ) : (
            <ul className="divide-y divide-slate-100">
              {stats.recent_documents.map((doc) => (
                <li key={doc.id}>
                  <button
                    onClick={() => onNavigate('audit-detail', { documentId: doc.id })}
                    className="group flex w-full items-center gap-3 py-2.5 text-left"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-800 group-hover:text-sky-700">
                        {doc.document_name}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {doc.category} · {formatDate(doc.created_at)}
                      </p>
                    </div>
                    <RiskBadge severity={severityOf(doc.overall_risk_score)} score={doc.overall_risk_score} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Critical alerts</h2>
            <AlertTriangle className="h-4 w-4 text-red-500" />
          </div>
          {(stats?.critical_alerts || []).length === 0 ? (
            <EmptyState icon={ShieldCheck} title="No critical alerts" description="High-risk findings appear here." />
          ) : (
            <ul className="space-y-2.5">
              {stats.critical_alerts.map((alert) => (
                <li key={alert.id}>
                  <button
                    onClick={() => onNavigate('audit-detail', { documentId: alert.document_id })}
                    className="w-full rounded-xl border border-slate-200 p-3 text-left transition hover:border-red-200 hover:bg-red-50/40"
                  >
                    <div className="mb-1 flex items-center gap-2">
                      <RiskBadge severity={alert.severity} />
                      <span className="truncate text-[11px] font-semibold text-slate-500">{alert.policy_code}</span>
                    </div>
                    <p className="line-clamp-2 text-sm font-medium text-slate-800">{alert.finding_title}</p>
                    <p className="mt-1 truncate text-xs text-slate-500">
                      {alert.document_name} · page {alert.page_number ?? '—'}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Invoice reconciliation summary</h2>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-50 p-3.5">
              <p className="stat-label">Reconciled invoices</p>
              <p className="mt-1 text-xl font-bold text-slate-900">{recon.documents ?? 0}</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3.5">
              <p className="stat-label">Line items checked</p>
              <p className="mt-1 text-xl font-bold text-slate-900">{recon.rows ?? 0}</p>
            </div>
            <div className="rounded-xl bg-amber-50 p-3.5">
              <p className="stat-label">Exceptions</p>
              <p className="mt-1 text-xl font-bold text-amber-700">{recon.exceptions ?? 0}</p>
            </div>
            <div className="rounded-xl bg-red-50 p-3.5">
              <p className="stat-label">Net difference</p>
              <p className="mt-1 text-xl font-bold text-red-700">{formatINR(recon.net_difference ?? 0)}</p>
            </div>
          </div>
          <button
            onClick={() => onNavigate('reconciliation')}
            className="mt-4 flex items-center gap-1.5 text-xs font-semibold text-sky-600 hover:text-sky-700"
          >
            Open reconciliation <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </section>

        <section className="card p-5">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Platform status</h2>
          <dl className="space-y-2.5 text-sm">
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Active policies</dt>
              <dd className="font-semibold text-slate-900">
                {stats?.policies?.active ?? 0} / {stats?.policies?.total ?? 0}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Active users</dt>
              <dd className="font-semibold text-slate-900">
                {stats?.users?.active ?? 0} / {stats?.users?.total ?? 0}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Audit engines used</dt>
              <dd className="flex flex-wrap justify-end gap-1.5">
                {(stats?.engine_usage || []).length === 0 ? (
                  <span className="text-slate-400">—</span>
                ) : (
                  stats.engine_usage.map((row) => (
                    <Pill key={row.engine} tone={row.engine.includes('gemini') ? 'emerald' : 'slate'}>
                      {row.engine} · {row.count}
                    </Pill>
                  ))
                )}
              </dd>
            </div>
          </dl>
          <div className="mt-4 rounded-xl border border-slate-200 p-3">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-600">
              <FileWarning className="h-3.5 w-3.5 text-amber-500" /> Human verification required
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              AI findings highlight possible compliance issues with page-level evidence. A qualified reviewer must
              confirm every finding before contractual or regulatory action.
            </p>
          </div>
        </section>
      </div>

      {(stats?.recent_audits || []).length > 0 && (
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <h2 className="text-sm font-bold text-slate-900">Recent audits</h2>
            <button onClick={() => onNavigate('history')} className="text-xs font-semibold text-sky-600 hover:text-sky-700">
              Audit history
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Category</th>
                  <th>Risk</th>
                  <th>Audited</th>
                  <th>Engine</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {stats.recent_audits.map((audit) => (
                  <tr key={audit.id}>
                    <td className="font-medium text-slate-800">{audit.document_name}</td>
                    <td className="text-slate-500">{audit.category}</td>
                    <td>
                      <RiskBadge severity={severityOf(audit.overall_risk_score)} score={audit.overall_risk_score} />
                    </td>
                    <td className="text-slate-500">{formatDate(audit.audited_at)}</td>
                    <td>
                      <Pill tone={String(audit.engine || '').includes('gemini') ? 'emerald' : 'slate'}>
                        {audit.engine || 'rules'}
                      </Pill>
                    </td>
                    <td className="text-right">
                      <button
                        onClick={() => onNavigate('audit-detail', { documentId: audit.id })}
                        className="text-xs font-semibold text-sky-600 hover:text-sky-700"
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  )
}
