const TONES = {
  Critical: 'border-red-200 bg-red-50 text-red-700',
  High: 'border-orange-200 bg-orange-50 text-orange-700',
  Medium: 'border-amber-200 bg-amber-50 text-amber-700',
  Low: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  'Not audited': 'border-slate-200 bg-slate-100 text-slate-500',
}

export default function RiskBadge({ severity, score, showScore = true }) {
  const level = severity || 'Not audited'
  const tone = TONES[level] || TONES['Not audited']
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide ${tone}`}
    >
      {level}
      {showScore && score !== undefined && score !== null && level !== 'Not audited' && (
        <span className="font-semibold opacity-70">{Math.round(Number(score))}</span>
      )}
    </span>
  )
}
