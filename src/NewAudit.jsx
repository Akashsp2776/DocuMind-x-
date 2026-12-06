import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  ScanSearch,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { api, formatDate, severityOf } from './api'
import { EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'
import RiskBadge from './RiskBadge'

const STAGES = [
  { key: 'upload', label: 'Document ingestion', detail: 'PDF text, tables and page images extracted with PyMuPDF' },
  { key: 'retrieve', label: 'Policy retrieval', detail: 'Applicable compliance policies matched from SQLite' },
  { key: 'verify', label: 'AI verification', detail: 'Gemini reviews clauses against retrieved policy context' },
  { key: 'score', label: 'Risk scoring', detail: 'Explainable 0–100 score with severity per finding' },
  { key: 'persist', label: 'Persistence', detail: 'Findings, evidence and recommendations saved to SQLite' },
]

export default function NewAudit({ permissions = {}, onNavigate }) {
  const { push } = useToast()
  const [documents, setDocuments] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)
  const [stage, setStage] = useState(-1)
  const [result, setResult] = useState(null)
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const fileInput = useRef(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.documents({ limit: 200 })
      setDocuments(data.documents || [])
      setSelectedId((current) => current || String(data.documents?.[0]?.id || ''))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const selected = documents.find((d) => String(d.id) === String(selectedId))

  const upload = async () => {
    if (!file) return
    setUploading(true)
    try {
      const data = await api.uploadDocument(file, { document_name: file.name.replace(/\.pdf$/i, '') })
      push('Document uploaded and stored.')
      setFile(null)
      await load()
      if (data.document?.id) setSelectedId(String(data.document.id))
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setUploading(false)
    }
  }

  const run = async () => {
    if (!selectedId) {
      push('Select a document to audit.', 'error')
      return
    }
    setRunning(true)
    setResult(null)
    setStage(0)
    const ticker = setInterval(() => setStage((s) => (s < STAGES.length - 1 ? s + 1 : s)), 1400)
    try {
      const data = await api.runAudit(selectedId)
      setResult(data)
      setStage(STAGES.length)
      push(`Audit complete · risk score ${data.audit?.risk_score ?? 0}/100`)
      await load()
    } catch (err) {
      push(err.message, 'error')
      setStage(-1)
    } finally {
      clearInterval(ticker)
      setRunning(false)
    }
  }

  if (loading) return <LoadingBlock label="Loading documents…" />
  if (error) return <ErrorBlock message={error} onRetry={load} />

  return (
    <>
      <PageHeader
        title="New AI Audit"
        subtitle="Run the Gemini + LangGraph pipeline over a stored contract or invoice and persist explainable findings."
      />

      <div className="grid gap-5 lg:grid-cols-5">
        <section className="card space-y-4 p-5 lg:col-span-3">
          <div>
            <span className="label">Select a stored document</span>
            {documents.length === 0 ? (
              <p className="text-sm text-slate-500">No documents yet — upload one below.</p>
            ) : (
              <select className="input" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.document_name} · {doc.document_type} · {doc.has_audit ? 'audited' : 'not audited'}
                  </option>
                ))}
              </select>
            )}
          </div>

          {selected && (
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <FileText className="h-4 w-4 text-slate-500" />
                <p className="text-sm font-semibold text-slate-800">{selected.document_name}</p>
                <Pill>{selected.category}</Pill>
                {selected.has_audit && (
                  <RiskBadge severity={severityOf(selected.overall_risk_score)} score={selected.overall_risk_score} />
                )}
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-500 sm:grid-cols-4">
                <div>
                  <dt className="uppercase tracking-wide">Pages</dt>
                  <dd className="font-semibold text-slate-700">{selected.page_count ?? '—'}</dd>
                </div>
                <div>
                  <dt className="uppercase tracking-wide">Uploaded</dt>
                  <dd className="font-semibold text-slate-700">{formatDate(selected.created_at)}</dd>
                </div>
                <div>
                  <dt className="uppercase tracking-wide">Last audit</dt>
                  <dd className="font-semibold text-slate-700">{formatDate(selected.audited_at)}</dd>
                </div>
                <div>
                  <dt className="uppercase tracking-wide">Findings</dt>
                  <dd className="font-semibold text-slate-700">{selected.findings_count ?? 0}</dd>
                </div>
              </dl>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button onClick={run} disabled={running || !selectedId} className="btn-primary">
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              {running ? 'Auditing…' : selected?.has_audit ? 'Re-run audit' : 'Run AI audit'}
            </button>
            {selected?.has_audit && (
              <button
                onClick={() => onNavigate('audit-detail', { documentId: selected.id })}
                className="btn-secondary"
              >
                Open saved results
              </button>
            )}
          </div>

          {!permissions.can_upload_documents === false && (
            <div
              onDragOver={(e) => {
                e.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragging(false)
                const dropped = e.dataTransfer.files?.[0]
                if (dropped) setFile(dropped)
              }}
              onClick={() => fileInput.current?.click()}
              className={`cursor-pointer rounded-xl border-2 border-dashed px-5 py-6 text-center transition ${
                dragging ? 'border-sky-400 bg-sky-50' : 'border-slate-300 hover:border-sky-300'
              }`}
            >
              <input
                ref={fileInput}
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              <Upload className="mx-auto mb-1.5 h-5 w-5 text-slate-400" />
              <p className="text-sm font-medium text-slate-700">
                {file ? file.name : 'Drop a new PDF here to upload it first'}
              </p>
              {file && (
                <div className="mt-2 flex items-center justify-center gap-2">
                  <button onClick={upload} disabled={uploading} className="btn-primary">
                    {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                    Upload
                  </button>
                  <button onClick={() => setFile(null)} className="btn-secondary">
                    <X className="h-4 w-4" /> Clear
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        <section className="card p-5 lg:col-span-2">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Pipeline</h2>
          <ol className="space-y-3">
            {STAGES.map((item, index) => {
              const done = stage > index || stage === STAGES.length
              const active = stage === index && running
              return (
                <li key={item.key} className="flex gap-3">
                  <div
                    className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                      done
                        ? 'bg-emerald-100 text-emerald-700'
                        : active
                          ? 'bg-sky-100 text-sky-700'
                          : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    {done ? <CheckCircle2 className="h-3.5 w-3.5" /> : active ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : index + 1}
                  </div>
                  <div className="min-w-0">
                    <p className={`text-sm font-semibold ${done || active ? 'text-slate-800' : 'text-slate-500'}`}>
                      {item.label}
                    </p>
                    <p className="text-xs leading-relaxed text-slate-500">{item.detail}</p>
                  </div>
                </li>
              )
            })}
          </ol>

          {!running && stage < 0 && (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3">
              <p className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                <AlertTriangle className="h-3.5 w-3.5" /> Human verification
              </p>
              <p className="mt-1 text-xs leading-relaxed text-amber-800/80">
                Findings cite page-level evidence and policy codes. Confirm them before any contractual action.
              </p>
            </div>
          )}
        </section>
      </div>

      {result && (
        <section className="card animate-fade-up p-5">
          <div className="flex flex-wrap items-center gap-3">
            <RiskBadge severity={severityOf(result.audit?.risk_score)} score={result.audit?.risk_score} />
            <p className="text-sm font-bold text-slate-900">
              {result.audit?.findings_count ?? 0} findings · risk {result.audit?.risk_score ?? 0}/100
            </p>
            <Pill tone={String(result.audit?.engine || '').includes('gemini') ? 'emerald' : 'slate'}>
              {result.audit?.engine || 'rules'}
            </Pill>
            <button
              onClick={() => onNavigate('audit-detail', { documentId: result.document?.id })}
              className="btn-secondary ml-auto"
            >
              Open full report
            </button>
          </div>
          {result.audit?.summary && (
            <p className="mt-3 text-sm leading-relaxed text-slate-600">{result.audit.summary}</p>
          )}
          {result.audit?.score_explanation && (
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              <span className="font-semibold text-slate-600">Scoring basis: </span>
              {result.audit.score_explanation}
            </p>
          )}
          {(result.findings || []).length === 0 ? (
            <EmptyState icon={CheckCircle2} title="No policy violations detected" />
          ) : (
            <ul className="mt-4 divide-y divide-slate-100">
              {result.findings.slice(0, 6).map((finding) => (
                <li key={finding.id} className="flex items-start gap-3 py-2.5">
                  <RiskBadge severity={finding.severity} showScore={false} />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-800">{finding.finding_title}</p>
                    <p className="truncate text-xs text-slate-500">
                      {finding.policy_code || finding.policy_id} · page {finding.page_number ?? '—'}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  )
}
