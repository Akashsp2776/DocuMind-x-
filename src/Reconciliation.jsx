import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Loader2, Receipt, RefreshCw, Scale } from 'lucide-react'
import { api, formatDate, formatINR } from './api'
import { EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'

const STATUS_TONE = {
  matched: 'emerald',
  potential_unauthorized_charge: 'red',
  overbilled: 'red',
  duplicate_billing: 'red',
  missing_from_invoice: 'amber',
  human_review: 'amber',
}

export default function Reconciliation({ permissions = {}, onNavigate }) {
  const { push } = useToast()
  const [documents, setDocuments] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [recon, setRecon] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadingRows, setLoadingRows] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const loadDocuments = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.documents({ limit: 200 })
      const list = data.documents || []
      setDocuments(list)
      const preferred =
        list.find((doc) => doc.document_type === 'invoice' && doc.reconciliation_exceptions > 0) ||
        list.find((doc) => doc.document_type === 'invoice') ||
        list[0]
      setSelectedId((current) => current || String(preferred?.id || ''))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  const loadRecon = useCallback(async (documentId) => {
    if (!documentId) return
    setLoadingRows(true)
    try {
      const data = await api.reconciliation(documentId)
      setRecon(data.reconciliation || null)
    } catch (err) {
      if (err.status !== 404) push(err.message, 'error')
      setRecon(null)
    } finally {
      setLoadingRows(false)
    }
  }, [push])

  useEffect(() => {
    loadRecon(selectedId)
  }, [selectedId, loadRecon])

  const run = async () => {
    if (!selectedId) return
    setBusy(true)
    try {
      await api.runReconciliation(selectedId)
      push('Reconciliation completed and stored.')
      await loadRecon(selectedId)
      await loadDocuments()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <LoadingBlock label="Loading documents…" rows={3} />
  if (error) return <ErrorBlock message={error} onRetry={loadDocuments} />

  const selected = documents.find((doc) => String(doc.id) === String(selectedId))
  const rows = recon?.rows || []
  const summary = recon?.summary || {}

  return (
    <>
      <PageHeader
        title="Invoice Reconciliation"
        subtitle="Deterministic Decimal comparison of invoice line items against contractual pricing — never delegated to the AI model."
      />

      <div className="card flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-[16rem] flex-1">
          <label className="label">Document</label>
          <select className="input" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
            {documents.length === 0 && <option value="">No documents available</option>}
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.document_name} · {doc.document_type}
              </option>
            ))}
          </select>
        </div>
        {permissions.can_run_audits && (
          <button onClick={run} disabled={busy || !selectedId} className="btn-primary">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            {rows.length ? 'Re-run reconciliation' : 'Run reconciliation'}
          </button>
        )}
      </div>

      {loadingRows ? (
        <LoadingBlock label="Loading reconciliation…" rows={3} />
      ) : !recon || rows.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={Scale}
            title="No reconciliation stored for this document"
            description="Run the comparison to extract contract pricing and invoice line items, then persist each difference."
            action={
              permissions.can_run_audits ? (
                <button onClick={run} disabled={busy} className="btn-primary">
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Receipt className="h-4 w-4" />}
                  Run reconciliation
                </button>
              ) : null
            }
          />
        </div>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ['Line items compared', summary.rows ?? rows.length],
              ['Exceptions', summary.exceptions ?? 0],
              ['Exposure', formatINR(summary.exposure ?? 0)],
              ['Net difference', formatINR(summary.net_difference ?? 0)],
            ].map(([label, value]) => (
              <div key={label} className="card p-4">
                <p className="stat-label">{label}</p>
                <p className="mt-1 text-2xl font-bold tracking-tight text-slate-900">{value}</p>
              </div>
            ))}
          </div>

          <div className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
              <h2 className="text-sm font-bold text-slate-900">Line-item comparison</h2>
              <span className="text-xs text-slate-400">
                {selected?.document_name} · generated {formatDate(recon.generated_at)}
              </span>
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
                    <th>Explanation</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td className="font-medium text-slate-800">{row.line_item}</td>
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
                        <Pill tone={STATUS_TONE[row.reconciliation_status] || 'slate'}>
                          {String(row.reconciliation_status).replace(/_/g, ' ')}
                        </Pill>
                      </td>
                      <td className="max-w-[22rem] text-xs leading-relaxed text-slate-500">{row.explanation || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <p className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-800">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            Amounts are computed with Python Decimal and stored in SQLite. Items that cannot be matched reliably are
            marked <strong className="mx-1">human review</strong> rather than guessed.
          </p>
        </>
      )}

      <div className="flex justify-end">
        <button onClick={() => onNavigate('documents')} className="btn-secondary">
          Open document library
        </button>
      </div>
    </>
  )
}
