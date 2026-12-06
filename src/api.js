const BASE = '/api'

export const TOKEN_KEY = 'documind_token'
export const USER_KEY = 'documind_user'
export const PERMS_KEY = 'documind_permissions'

function token() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

function buildQuery(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '' && value !== 'All') {
      search.append(key, value)
    }
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  const tok = token()
  if (tok) headers['Authorization'] = `Bearer ${tok}`
  const res = await fetch(`${BASE}${path}`, { ...options, headers })

  if (res.status === 204) return null

  let data = null
  try {
    data = await res.json()
  } catch {
    data = null
  }

  if (!res.ok) {
    if (res.status === 401 && tok) {
      clearSession()
      window.dispatchEvent(new Event('documind-logout'))
    }
    const detail = data?.detail
    let message
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) message = detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
    else if (detail) message = JSON.stringify(detail)
    else message = `Request failed (${res.status})`
    const error = new Error(message)
    error.status = res.status
    throw error
  }
  return data
}

async function download(path, fallbackName) {
  const tok = token()
  const res = await fetch(`${BASE}${path}`, {
    headers: tok ? { Authorization: `Bearer ${tok}` } : {},
  })
  if (!res.ok) {
    let detail = ''
    try {
      const data = await res.json()
      detail = typeof data?.detail === 'string' ? data.detail : ''
    } catch {
      detail = ''
    }
    throw new Error(detail || `Download failed (${res.status})`)
  }
  const blob = await res.blob()
  const disposition = res.headers.get('content-disposition') || ''
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
  const filename = match ? decodeURIComponent(match[1]) : fallbackName || 'documind-report.pdf'
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 4000)
  return filename
}

export const api = {
  // ---- auth -------------------------------------------------------------
  login: (identifier, password) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ identifier, password }) }),
  register: (payload) => request('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  me: () => request('/auth/me'),
  logout: () => request('/auth/logout', { method: 'POST' }).catch(() => null),
  users: () => request('/auth/users'),
  updateUser: (id, payload) =>
    request(`/auth/users/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  // ---- dashboard / system ----------------------------------------------
  dashboardStats: () => request('/dashboard/stats'),
  auditLogs: () => request('/audit-logs'),
  health: () => request('/health'),
  dbHealth: () => request('/health/database'),
  config: () => request('/config'),

  // ---- documents --------------------------------------------------------
  documents: (params) => request(`/documents${buildQuery(params)}`),
  documentDetail: (id) => request(`/documents/${id}`),
  uploadDocument: (file, meta = {}) => {
    const form = new FormData()
    form.append('file', file)
    if (meta.document_name) form.append('document_name', meta.document_name)
    if (meta.category) form.append('category', meta.category)
    if (meta.document_type) form.append('document_type', meta.document_type)
    return request('/documents/upload', { method: 'POST', body: form })
  },
  deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  downloadDocumentFile: (id, name) => download(`/documents/${id}/file`, name || 'document.pdf'),

  // ---- audits -----------------------------------------------------------
  runAudit: (documentId) => request(`/audits/run/${documentId}`, { method: 'POST' }),
  audits: (params) => request(`/audits${buildQuery(params)}`),
  auditDetail: (id) => request(`/audits/${id}`),
  auditFindings: (id) => request(`/audits/${id}/findings`),

  // ---- policies ---------------------------------------------------------
  policies: (params) => request(`/policies${buildQuery(params)}`),
  createPolicy: (payload) => request('/policies', { method: 'POST', body: JSON.stringify(payload) }),
  updatePolicy: (id, payload) =>
    request(`/policies/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deletePolicy: (id) => request(`/policies/${id}`, { method: 'DELETE' }),

  // ---- reconciliation ---------------------------------------------------
  runReconciliation: (documentId) =>
    request(`/reconciliation/run/${documentId}`, { method: 'POST' }),
  reconciliation: (documentId) => request(`/reconciliation/${documentId}`),

  // ---- reports ----------------------------------------------------------
  downloadReport: (documentId, name) => download(`/reports/${documentId}/download`, name),
}

export function saveSession(result) {
  localStorage.setItem(TOKEN_KEY, result.access_token || result.token || '')
  localStorage.setItem(USER_KEY, JSON.stringify(result.user || null))
  localStorage.setItem(PERMS_KEY, JSON.stringify(result.permissions || {}))
}

export function loadSession() {
  const tok = localStorage.getItem(TOKEN_KEY)
  const rawUser = localStorage.getItem(USER_KEY)
  if (!tok || !rawUser) return null
  try {
    return {
      token: tok,
      user: JSON.parse(rawUser),
      permissions: JSON.parse(localStorage.getItem(PERMS_KEY) || '{}'),
    }
  } catch {
    return null
  }
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  localStorage.removeItem(PERMS_KEY)
}

export function formatINR(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value) || 0)
}

export function formatDate(iso) {
  if (!iso) return '—'
  try {
    return new Date(String(iso).replace(' ', 'T').replace('Z', '+00:00')).toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return String(iso)
  }
}

export function formatDay(iso) {
  if (!iso) return '—'
  try {
    return new Date(String(iso).replace(' ', 'T')).toLocaleDateString('en-IN', {
      day: '2-digit',
      month: 'short',
    })
  } catch {
    return String(iso)
  }
}

export function formatBytes(bytes) {
  const value = Number(bytes) || 0
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(0)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
}

export function severityOf(score) {
  const value = Number(score) || 0
  if (value >= 70) return 'Critical'
  if (value >= 50) return 'High'
  if (value >= 20) return 'Medium'
  return 'Low'
}
