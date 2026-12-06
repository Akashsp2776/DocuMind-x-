import { useCallback, useRef, useState } from 'react'
import { UploadCloud, Loader2, FileText, ScanLine, CheckCircle2, ArrowRight } from 'lucide-react'
import { api } from './api'
import RiskBadge from './RiskBadge.jsx'
import AuditReportView from './AuditReportView.jsx'

export default function NewAudit({ onCompleted }) {
  const [file, setFile] = useState(null)
  const [mode, setMode] = useState('contract')
  const [stage, setStage] = useState('idle') // idle | uploading | analyzing | done | error
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const inputRef = useRef(null)

  const onDrop = useCallback((e) => {
    e.preventDefault()
    const f = e.dataTransfer.files?.[0]
    if (f && f.name.toLowerCase().endsWith('.pdf')) {
      setFile(f)
      setError('')
    } else {
      setError('Please drop a PDF file')
    }
  }, [])

  async function runAudit() {
    if (!file) return
    setError('')
    setStage('analyzing')
    try {
      const data = await api.analyze(file, mode)
      setResult(data)
      setStage('done')
      onCompleted?.()
    } catch (e) {
      setError(e.message || 'Audit failed')
      setStage('error')
    }
  }

  function reset() {
    setFile(null)
    setResult(null)
    setStage('idle')
    setError('')
  }

  if (stage === 'done' && result) {
    return (
      <div className="space-y-6 animate-fade-up">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <CheckCircle2 className="w-6 h-6 text-emerald-600" /> Audit Complete
          </h1>
          <button onClick={reset} className="btn-primary">Run Another Audit</button>
        </div>
        <AuditReportView bundle={{ document: { document_name: file.name, document_type: mode }, findings: result.findings, reconciliations: null }}
          summary={result.document_summary} detections={result.visual_detections}
          leakage={result.leakage_amount_inr} documentId={result.document_id} />
      </div>
    )
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">New Document Audit</h1>
        <p className="text-sm text-slate-500 mt-0.5">Upload a legacy contract or vendor invoice PDF for multi-modal AI compliance analysis</p>
      </div>

      <div className="card p-6">
        <h2 className="font-semibold text-slate-900 mb-3">Audit Mode</h2>
        <div className="grid sm:grid-cols-2 gap-3">
          {[['contract', 'Contract Risk Audit', 'Clause-level compliance vs BFSI playbook'], ['invoice', 'Invoice Reconciliation', 'Line items vs approved MSA rate card']].map(([value, title, desc]) => (
            <button key={value} type="button" onClick={() => setMode(value)}
              className={`text-left rounded-xl border-2 p-4 transition-all ${mode === value ? 'border-sky-500 bg-sky-50/60 shadow-sm' : 'border-slate-200 hover:border-slate-300'}`}>
              <p className={`font-semibold text-sm ${mode === value ? 'text-sky-700' : 'text-slate-800'}`}>{title}</p>
              <p className="text-xs text-slate-500 mt-1">{desc}</p>
            </button>
          ))}
        </div>
      </div>

      <div className="card p-6">
        <h2 className="font-semibold text-slate-900 mb-3">Document</h2>
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
          className="border-2 border-dashed border-slate-300 rounded-2xl p-10 text-center cursor-pointer transition-all hover:border-sky-400 hover:bg-sky-50/40"
        >
          <input ref={inputRef} type="file" accept="application/pdf" className="hidden"
            onChange={(e) => { setFile(e.target.files?.[0] || null); setError('') }} />
          {file ? (
            <div className="flex items-center justify-center gap-3 text-slate-800">
              <FileText className="w-8 h-8 text-sky-600" />
              <div className="text-left">
                <p className="font-semibold text-sm">{file.name}</p>
                <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(0)} KB</p>
              </div>
            </div>
          ) : (
            <>
              <UploadCloud className="w-10 h-10 text-slate-400 mx-auto mb-3" />
              <p className="text-sm font-medium text-slate-700">Drag &amp; drop a PDF here, or click to browse</p>
              <p className="text-xs text-slate-500 mt-1">Scanned or digital PDFs, up to a few MB</p>
            </>
          )}
        </div>

        {error && (
          <div className="mt-4 rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">{error}</div>
        )}

        <div className="mt-5 flex justify-end">
          <button onClick={runAudit} disabled={!file || stage === 'analyzing'} className="btn-primary px-6">
            {stage === 'analyzing' ? (
              <><Loader2 className="w-4 h-4 animate-spin" /> Analyzing…</>
            ) : (
              <>Run Audit <ArrowRight className="w-4 h-4" /></>
            )}
          </button>
        </div>
      </div>

      {stage === 'analyzing' && (
        <div className="card p-6 relative overflow-hidden">
          <ScanLine className="absolute top-0 left-0 w-full text-sky-400/40 animate-scan" />
          <div className="flex items-center gap-3 text-slate-700">
            <Loader2 className="w-5 h-5 animate-spin text-sky-600" />
            <div>
              <p className="font-semibold text-sm">LangGraph workflow running</p>
              <p className="text-xs text-slate-500">ingest_vision_node → retrieve_policy_node → verify_and_score_node (Gemini)</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
