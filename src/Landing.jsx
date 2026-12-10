import { useState } from 'react'
import { FileSearch, ShieldCheck, ScanLine, Scale, ArrowRight, Menu, X, CheckCircle2, IndianRupee, FileText, BrainCircuit } from 'lucide-react'

const FEATURES = [
  {
    icon: ScanLine,
    title: 'Multi-Modal Vision Ingestion',
    desc: 'Reads scanned and digital PDFs at 150 DPI — detecting stamps, signatures and handwritten margin notes that human reviewers miss in legacy archives.',
  },
  {
    icon: BrainCircuit,
    title: 'LangGraph Audit Workflow',
    desc: 'A structured AI pipeline — ingest_vision_node → retrieve_policy_node → verify_and_score_node — audits every clause against your BFSI playbook.',
  },
  {
    icon: Scale,
    title: 'Compliance Policy Engine',
    desc: 'Cross-checks contracts against RBI data-localization mandates, liability-cap floors, auto-renewal notice rules and approved rate cards.',
  },
  {
    icon: IndianRupee,
    title: 'Invoice Leakage Reconciliation',
    desc: 'Reconciles every billed line item against the MSA rate card, surfacing overbilling, duplicate charges and excess hours in rupee terms.',
  },
]

const STEPS = [
  { title: 'Upload', desc: 'Drop in a legacy contract or vendor invoice PDF.' },
  { title: 'AI Audit', desc: 'The LangGraph pipeline ingests, matches and verifies.' },
  { title: 'Report', desc: 'Get findings, risk scores, redlines and leakage totals.' },
]

export default function Landing({ onSignIn, onRegister }) {
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="min-h-screen bg-slate-950">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-slate-950/80 backdrop-blur border-b border-white/10">
        <div className="max-w-7xl mx-auto px-5 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-sky-500 flex items-center justify-center">
              <FileSearch className="w-5 h-5 text-slate-950" />
            </div>
            <span className="text-lg font-bold text-white tracking-tight">DocuMind-X</span>
          </div>
          <nav className="hidden md:flex items-center gap-2">
            <button onClick={onSignIn} className="px-4 py-2 text-sm font-semibold text-slate-200 hover:text-white transition-colors">
              Sign In
            </button>
            <button onClick={onRegister} className="px-4 py-2 text-sm font-semibold text-slate-950 bg-sky-500 rounded-xl hover:bg-sky-400 transition-colors">
              Register
            </button>
          </nav>
          <button className="md:hidden text-slate-300" onClick={() => setMenuOpen(!menuOpen)}>
            {menuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>
        {menuOpen && (
          <div className="md:hidden px-5 pb-4 flex flex-col gap-2 border-t border-white/10 pt-3">
            <button onClick={() => { setMenuOpen(false); onSignIn() }} className="w-full py-2.5 text-sm font-semibold text-slate-100 border border-white/20 rounded-xl">Sign In</button>
            <button onClick={() => { setMenuOpen(false); onRegister() }} className="w-full py-2.5 text-sm font-semibold text-slate-950 bg-sky-500 rounded-xl">Register</button>
          </div>
        )}
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute -top-40 -right-40 w-[500px] h-[500px] rounded-full bg-sky-500/10 blur-3xl" />
        <div className="absolute top-40 -left-40 w-[400px] h-[400px] rounded-full bg-cyan-500/10 blur-3xl" />
        <div className="max-w-7xl mx-auto px-5 py-24 md:py-32 relative">
          <div className="max-w-3xl">
            <span className="inline-flex items-center gap-2 text-xs font-semibold text-sky-300 bg-sky-500/10 border border-sky-500/20 rounded-full px-3 py-1 mb-6">
              <ShieldCheck className="w-3.5 h-3.5" /> BFSI + AI Track · Visionet Talent Quest Techthon 2026
            </span>
            <h1 className="text-4xl md:text-6xl font-bold text-white leading-[1.1] tracking-tight">
              Audit legacy contracts with the precision of{' '}
              <span className="text-sky-400">multi-modal AI</span>
            </h1>
            <p className="mt-6 text-lg text-slate-400 leading-relaxed max-w-2xl">
              DocuMind-X reads scanned BFSI documents the way a compliance officer does —
              stamps, signatures, margin notes and all — then cross-checks every clause and
              invoice line against your regulatory playbook in seconds.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <button onClick={onRegister} className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-sky-500 text-slate-950 font-semibold hover:bg-sky-400 hover:shadow-lg hover:shadow-sky-500/25 transition-all">
                Get Started <ArrowRight className="w-4 h-4" />
              </button>
              <button onClick={onSignIn} className="inline-flex items-center gap-2 px-6 py-3 rounded-xl border border-white/20 text-white font-semibold hover:bg-white/5 transition-colors">
                Sign In
              </button>
            </div>
            <div className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-400">
              {['No installation — browser based', 'PDF in, audit report out', 'Full audit trail persisted'].map((t) => (
                <span key={t} className="inline-flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-sky-400" /> {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="max-w-7xl mx-auto px-5 py-16 border-t border-white/10">
        <h2 className="text-2xl md:text-3xl font-bold text-white tracking-tight">Built for BFSI compliance workflows</h2>
        <p className="mt-2 text-slate-400 max-w-2xl">Every capability is wired end to end — from document upload to persisted findings and printable audit reports.</p>
        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="rounded-2xl border border-white/10 bg-white/[0.03] p-6 hover:border-sky-500/30 hover:bg-white/[0.05] transition-all">
              <div className="w-11 h-11 rounded-xl bg-sky-500/15 text-sky-400 flex items-center justify-center mb-4">
                <Icon className="w-5 h-5" />
              </div>
              <h3 className="font-semibold text-white">{title}</h3>
              <p className="mt-2 text-sm text-slate-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="max-w-7xl mx-auto px-5 py-16 border-t border-white/10">
        <h2 className="text-2xl md:text-3xl font-bold text-white tracking-tight">From PDF to audit report in three steps</h2>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <div key={s.title} className="relative rounded-2xl border border-white/10 bg-white/[0.03] p-6">
              <span className="absolute -top-3 left-6 w-8 h-8 rounded-lg bg-sky-500 text-slate-950 font-bold text-sm flex items-center justify-center">{i + 1}</span>
              <div className="pt-4">
                <h3 className="font-semibold text-white flex items-center gap-2">
                  {s.title === 'Upload' && <FileText className="w-4 h-4 text-sky-400" />}
                  {s.title === 'AI Audit' && <BrainCircuit className="w-4 h-4 text-sky-400" />}
                  {s.title === 'Report' && <ShieldCheck className="w-4 h-4 text-sky-400" />}
                  {s.title}
                </h3>
                <p className="mt-2 text-sm text-slate-400 leading-relaxed">{s.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="max-w-7xl mx-auto px-5 pb-24">
        <div className="rounded-3xl bg-gradient-to-br from-sky-500/15 via-slate-900 to-slate-950 border border-sky-500/20 p-10 md:p-14 text-center">
          <h2 className="text-2xl md:text-4xl font-bold text-white tracking-tight">Ready to see the audit engine in action?</h2>
          <p className="mt-3 text-slate-400 max-w-xl mx-auto">Create an account or sign in with a demo officer profile to explore the full platform.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <button onClick={onRegister} className="px-6 py-3 rounded-xl bg-sky-500 text-slate-950 font-semibold hover:bg-sky-400 transition-colors">Create Account</button>
            <button onClick={onSignIn} className="px-6 py-3 rounded-xl border border-white/20 text-white font-semibold hover:bg-white/5 transition-colors">Sign In</button>
          </div>
        </div>
      </section>

      <footer className="border-t border-white/10 py-8">
        <p className="text-center text-xs text-slate-500">DocuMind-X · Multi-Modal Intelligent Document &amp; Legacy Contract Auditor · Visionet Talent Quest Techthon 2026</p>
      </footer>
    </div>
  )
}
