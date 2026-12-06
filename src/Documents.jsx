import { useCallback, useEffect, useRef, useState } from 'react'
import {
  FileStack,
  FileText,
  Filter,
  Loader2,
  ScanSearch,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { api, formatBytes, formatDate, severityOf } from './api'
import { ConfirmDialog, EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'
import RiskBadge from './RiskBadge'

const STATUS_TONES = {
  audited: 'emerald',
  processing: 'sky',
  uploaded: 'slate',
  failed: 'red',
}

export default function Documents({ permissions = {}, onNavigate }) {
  const { push } = useToast()
  const [documents, setDocuments] = useState([])
  const [config, setConfig] = useState(null)
  const [filters, setFilters] = useState({ search: '', category: 'All', document_type: 'All', status: 'All' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [showUpload, setShowUpload] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [form, setForm] = useState({ document_name: '', category: '', document_type: 'contract' })
  const [file, setFile] = useState(null)
  const fileInput = useRef(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.documents(filters)
      setDocuments(data.documents || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    api.config().then(setConfig).catch(() => null)
  }, [])

  useEffect(() => {
    const timer = setTimeout(load, 220)
    return () => clearTimeout(timer)
  }, [load])

  const pickFile = (selected) => {
    if (!selected) return
    if (!selected.name.toLowerCase().endsWith('.pdf')) {
      push('Only PDF documents are supported.', 'error')
      return
    }
    setFile(selected)
    setForm((f) => ({ ...f, document_name: f.document_name || selected.name.replace(/\.pdf$/i, '') }))
  }

  const submitUpload = async (event) => {
    event.preventDefault()
    if (!file) {
      push('Choose a PDF file first.', 'error')
      return
    }
    setUploading(true)
    try {
      const result = await api.uploadDocument(file, {
        document_name: form.document_name || file.name,
        category: form.category || undefined,
        document_type: form.document_type,
      })
      push(`“${result.document?.document_name || file.name}” uploaded.`)
      setFile(null)
      setForm({ document_name: '', category: '', document_type: 'contract' })
      setShowUpload(false)
      await load()
      if (result.document?.id) onNavigate?.('audit-detail', { documentId: result.document.id })
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setUploading(false)
    }
  }

  const remove = async () => {
    if (!pending) return
    setDeleting(true)
    try {
      await api.deleteDocument(pending.id)
      push(`“${pending.document_name}” deleted.`, 'info')
      setPending(null)
      await load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setDeleting(false)
    }
  }

  const categories = config?.categories || ['Contracts', 'Invoices', 'Agreements', 'Other financial documents']
  const types = config?.document_types || ['contract', 'invoice', 'agreement', 'other']

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle="Uploaded contracts and invoices stored with the audit results that reference them."
        actions={
          permissions.can_upload_documents !== false && (
            <button onClick={() => setShowUpload((v) => !v)} className="btn-primary">
              {showUpload ? <X className="h-4 w-4" /> : <Upload className="h-4 w-4" />}
              {showUpload ? 'Close' : 'Upload PDF'}
            </button>
          )
        }
      />

      {showUpload && (
        <form onSubmit={submitUpload} className="card animate-fade-up space-y-4 p-5">
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              pickFile(e.dataTransfer.files?.[0])
            }}
            onClick={() => fileInput.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-9 text-center transition ${
              dragging ? 'border-sky-400 bg-sky-50' : 'border-slate-300 bg-slate-50/60 hover:border-sky-300'
            }`}
          >
            <input
              ref={fileInput}
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
            <FileText className={`mb-2 h-7 w-7 ${file ? 'text-sky-500' : 'text-slate-400'}`} />
            <p className="text-sm font-semibold text-slate-700">
              {file ? file.name : 'Drop a PDF here or click to browse'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              PDF only · up to {config?.max_upload_mb || 20} MB · stored in the backend document store
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              <span className="label">Document name</span>
              <input
                className="input"
                value={form.document_name}
                onChange={(e) => setForm((f) => ({ ...f, document_name: e.target.value }))}
                placeholder="MSA – Acme Bank"
              />
            </label>
            <label className="block">
              <span className="label">Category</span>
              <select
                className="input"
                value={form.category}
                onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
              >
                <option value="">Auto-detect</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">Document type</span>
              <select
                className="input"
                value={form.document_type}
                onChange={(e) => setForm((f) => ({ ...f, document_type: e.target.value }))}
              >
                {types.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" className="btn-secondary" onClick={() => setShowUpload(false)} disabled={uploading}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={uploading || !file}>
              {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
              {uploading ? 'Uploading…' : 'Upload document'}
            </button>
          </div>
        </form>
      )}

      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[12rem] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search by document name…"
              value={filters.search}
              onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value }))}
            />
          </div>
          <select
            className="input w-auto"
            value={filters.category}
            onChange={(e) => setFilters((f) => ({ ...f, category: e.target.value }))}
          >
            <option value="All">All categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            className="input w-auto"
            value={filters.document_type}
            onChange={(e) => setFilters((f) => ({ ...f, document_type: e.target.value }))}
          >
            <option value="All">All types</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <select
            className="input w-auto"
            value={filters.status}
            onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}
          >
            <option value="All">Any status</option>
            {['uploaded', 'processing', 'audited', 'failed'].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <span className="ml-auto flex items-center gap-1.5 text-xs font-semibold text-slate-500">
            <Filter className="h-3.5 w-3.5" /> {documents.length} shown
          </span>
        </div>
      </div>

      {error && <ErrorBlock message={error} onRetry={load} />}
      {loading ? (
        <LoadingBlock label="Loading documents…" rows={4} />
      ) : documents.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={FileStack}
            title="No documents match"
            description="Adjust the filters, or upload a PDF contract or invoice to begin auditing."
          />
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Category</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Risk</th>
                  <th>Findings</th>
                  <th>Uploaded</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr key={doc.id}>
                    <td>
                      <button
                        onClick={() => onNavigate?.('audit-detail', { documentId: doc.id })}
                        className="text-left font-medium text-slate-800 hover:text-sky-700"
                      >
                        {doc.document_name}
                        <span className="block text-xs font-normal text-slate-400">
                          {doc.original_filename} · {formatBytes(doc.file_size)}
                        </span>
                      </button>
                    </td>
                    <td className="text-slate-500">{doc.category}</td>
                    <td className="capitalize text-slate-500">{doc.document_type}</td>
                    <td>
                      <Pill tone={STATUS_TONES[doc.processing_status] || 'slate'}>{doc.processing_status}</Pill>
                    </td>
                    <td>
                      <RiskBadge
                        severity={doc.has_audit ? severityOf(doc.overall_risk_score) : 'Not audited'}
                        score={doc.overall_risk_score}
                      />
                    </td>
                    <td className="text-slate-600">{doc.findings_count ?? 0}</td>
                    <td className="whitespace-nowrap text-slate-500">{formatDate(doc.created_at)}</td>
                    <td>
                      <div className="flex items-center justify-end gap-1.5">
                        {permissions.can_run_audits && (
                          <button
                            onClick={() => onNavigate?.('audit', { documentId: doc.id })}
                            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-sky-50 hover:text-sky-600"
                            title="Run AI audit"
                          >
                            <ScanSearch className="h-4 w-4" />
                          </button>
                        )}
                        {permissions.can_delete_documents && (
                          <button
                            onClick={() => setPending(doc)}
                            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-red-600"
                            title="Delete document"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pending)}
        title="Delete this document?"
        message={`“${pending?.document_name || ''}” and its stored file, audit findings and reconciliation rows will be permanently removed. This cannot be undone.`}
        busy={deleting}
        onCancel={() => setPending(null)}
        onConfirm={remove}
      />
    </>
  )
}
