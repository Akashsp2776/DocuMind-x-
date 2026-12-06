import { useEffect, useState } from 'react'
import { Loader2, AlertTriangle, ArrowLeft } from 'lucide-react'
import { api } from './api'
import AuditReportView from './AuditReportView.jsx'

export default function DocumentDetail({ documentId, onBack }) {
  const [bundle, setBundle] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    setError('')
    api.documentDetail(documentId)
      .then(setBundle)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [documentId])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin mr-3" /> Loading report…
      </div>
    )
  }
  if (error) {
    return (
      <div className="card p-6 flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-5 h-5" /> {error}
        <button onClick={onBack} className="btn-secondary ml-auto"><ArrowLeft className="w-4 h-4" /> Back</button>
      </div>
    )
  }
  return (
    <div className="space-y-6 animate-fade-up">
      <button onClick={onBack} className="inline-flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-slate-900 transition-colors no-print">
        <ArrowLeft className="w-4 h-4" /> Back to documents
      </button>
      <AuditReportView bundle={bundle} summary={bundle?.document?.summary} detections={bundle?.document?.detections} />
    </div>
  )
}
