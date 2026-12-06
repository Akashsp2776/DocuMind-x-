import { useCallback, useEffect, useMemo, useState } from 'react'
import { Loader2, Pencil, Plus, Search, ShieldCheck, Trash2, X } from 'lucide-react'
import { api, formatDate } from './api'
import { ConfirmDialog, EmptyState, ErrorBlock, LoadingBlock, PageHeader, Pill, useToast } from './ui'

const BLANK = {
  policy_code: '',
  policy_name: '',
  category: 'Data Confidentiality',
  policy_description: '',
  required_clause: '',
  risk_weight: 5,
  is_active: true,
  keywords: '',
}

export default function Policies({ permissions = {} }) {
  const { push } = useToast()
  const [policies, setPolicies] = useState([])
  const [categories, setCategories] = useState([])
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All')
  const [activeOnly, setActiveOnly] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(BLANK)
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState(null)

  const canManage = Boolean(permissions.can_manage_policies)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.policies({ search, category: category === 'All' ? '' : category, active: activeOnly ? 'true' : '' })
      setPolicies(data.policies || [])
      setCategories(data.categories || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [search, category, activeOnly])

  useEffect(() => {
    const timer = setTimeout(load, 220)
    return () => clearTimeout(timer)
  }, [load])

  const openCreate = () => {
    setEditing('new')
    setForm(BLANK)
  }

  const openEdit = (policy) => {
    setEditing(policy.id)
    setForm({
      policy_code: policy.policy_code,
      policy_name: policy.policy_name,
      category: policy.category,
      policy_description: policy.policy_description,
      required_clause: policy.required_clause || '',
      risk_weight: policy.risk_weight ?? 5,
      is_active: Boolean(policy.is_active),
      keywords: policy.keywords || '',
    })
  }

  const save = async () => {
    if (!form.policy_name.trim() || !form.policy_description.trim()) {
      push('Policy name and description are required.', 'error')
      return
    }
    setSaving(true)
    try {
      if (editing === 'new') {
        await api.createPolicy(form)
        push('Policy created.')
      } else {
        await api.updatePolicy(editing, form)
        push('Policy updated.')
      }
      setEditing(null)
      await load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  const toggleActive = async (policy) => {
    try {
      await api.updatePolicy(policy.id, { is_active: !policy.is_active })
      push(`${policy.policy_code} ${policy.is_active ? 'deactivated' : 'activated'}.`)
      await load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  const confirmDelete = async () => {
    try {
      const result = await api.deletePolicy(pendingDelete.id)
      push(result.deactivated ? 'Policy deactivated (in use by existing findings).' : 'Policy deleted.')
      setPendingDelete(null)
      await load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  const activeCount = useMemo(() => policies.filter((p) => p.is_active).length, [policies])

  return (
    <>
      <PageHeader
        title="Compliance Policies"
        subtitle="The policy library retrieved during every audit. Sample policies are demonstration content, not legal advice."
        actions={
          canManage && (
            <button onClick={openCreate} className="btn-primary">
              <Plus className="h-4 w-4" /> New policy
            </button>
          )
        }
      />

      <div className="card flex flex-wrap items-center gap-2.5 p-4">
        <div className="relative min-w-[12rem] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            className="input pl-9"
            placeholder="Search code, name or clause…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input w-auto" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="All">All categories</option>
          {categories.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
          <input
            type="checkbox"
            checked={activeOnly}
            onChange={(e) => setActiveOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-sky-600"
          />
          Active only
        </label>
        <span className="ml-auto text-xs text-slate-400">
          {activeCount} active · {policies.length} shown
        </span>
      </div>

      {error && <ErrorBlock message={error} onRetry={load} />}
      {loading ? (
        <LoadingBlock label="Loading policy library…" rows={4} />
      ) : policies.length === 0 ? (
        <div className="card">
          <EmptyState icon={ShieldCheck} title="No policies found" description="Adjust the filters or create a policy." />
        </div>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {policies.map((policy) => (
            <article key={policy.id} className={`card p-4 ${policy.is_active ? '' : 'opacity-70'}`}>
              <div className="flex flex-wrap items-center gap-2">
                <Pill tone="sky">{policy.policy_code}</Pill>
                <Pill tone={policy.is_active ? 'emerald' : 'slate'}>{policy.is_active ? 'active' : 'inactive'}</Pill>
                {policy.is_sample ? <Pill tone="amber">sample</Pill> : null}
                <span className="ml-auto text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  weight {policy.risk_weight}
                </span>
              </div>
              <h3 className="mt-2 text-sm font-bold text-slate-900">{policy.policy_name}</h3>
              <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">{policy.category}</p>
              <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-slate-600">{policy.policy_description}</p>
              {policy.required_clause && (
                <p className="mt-2 rounded-lg bg-slate-50 p-2 text-xs leading-relaxed text-slate-600">
                  <span className="font-semibold text-slate-700">Required clause: </span>
                  {policy.required_clause}
                </p>
              )}
              <div className="mt-3 flex items-center justify-between gap-2">
                <span className="text-[11px] text-slate-400">updated {formatDate(policy.updated_at || policy.created_at)}</span>
                {canManage && (
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => toggleActive(policy)}
                      className="rounded-lg px-2 py-1 text-[11px] font-semibold text-slate-500 transition hover:bg-slate-100"
                    >
                      {policy.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                    <button
                      onClick={() => openEdit(policy)}
                      className="rounded-lg p-1.5 text-slate-400 transition hover:bg-sky-50 hover:text-sky-600"
                      title="Edit policy"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => setPendingDelete(policy)}
                      className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-red-600"
                      title="Delete policy"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {editing !== null && (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-navy-900/50 p-4 backdrop-blur-sm">
          <div className="card animate-fade-up my-8 w-full max-w-2xl p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                {editing === 'new' ? 'Create compliance policy' : 'Edit compliance policy'}
              </h2>
              <button onClick={() => setEditing(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label">Policy code</label>
                <input
                  className="input"
                  value={form.policy_code}
                  placeholder="auto-generated when blank"
                  onChange={(e) => setForm((f) => ({ ...f, policy_code: e.target.value }))}
                />
              </div>
              <div>
                <label className="label">Category</label>
                <input
                  className="input"
                  value={form.category}
                  onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="label">Policy name</label>
                <input
                  className="input"
                  value={form.policy_name}
                  onChange={(e) => setForm((f) => ({ ...f, policy_name: e.target.value }))}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="label">Description</label>
                <textarea
                  className="input min-h-[80px]"
                  value={form.policy_description}
                  onChange={(e) => setForm((f) => ({ ...f, policy_description: e.target.value }))}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="label">Required clause</label>
                <textarea
                  className="input min-h-[70px]"
                  value={form.required_clause}
                  onChange={(e) => setForm((f) => ({ ...f, required_clause: e.target.value }))}
                />
              </div>
              <div>
                <label className="label">Risk weight (1–10)</label>
                <input
                  type="number"
                  min="1"
                  max="10"
                  step="0.5"
                  className="input"
                  value={form.risk_weight}
                  onChange={(e) => setForm((f) => ({ ...f, risk_weight: Number(e.target.value) }))}
                />
              </div>
              <div>
                <label className="label">Retrieval keywords</label>
                <input
                  className="input"
                  value={form.keywords}
                  placeholder="comma,separated,keywords"
                  onChange={(e) => setForm((f) => ({ ...f, keywords: e.target.value }))}
                />
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                <input
                  type="checkbox"
                  checked={form.is_active}
                  onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))}
                  className="h-4 w-4 rounded border-slate-300 text-sky-600"
                />
                Active for audits
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button onClick={() => setEditing(null)} className="btn-secondary">
                Cancel
              </button>
              <button onClick={save} disabled={saving} className="btn-primary">
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing === 'new' ? 'Create policy' : 'Save changes'}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Delete policy"
        message={`Delete ${pendingDelete?.policy_code} — ${pendingDelete?.policy_name}? Policies already cited by findings are deactivated instead of removed.`}
        onCancel={() => setPendingDelete(null)}
        onConfirm={confirmDelete}
      />
    </>
  )
}
