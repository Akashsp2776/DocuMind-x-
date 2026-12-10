const BASE = '/api'

function token() {
  return localStorage.getItem('documind_token') || ''
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  const tok = token()
  if (tok) headers['Authorization'] = `Bearer ${tok}`
  let res
  try {
    res = await fetch(`${BASE}${path}`, { ...options, headers })
  } catch {
    throw new Error('The audit service is not available yet. Please wait a moment and try again.')
  }
  let data = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    if (res.status === 401 && tok) {
      localStorage.removeItem('documind_token')
      localStorage.removeItem('documind_user')
      window.dispatchEvent(new Event('documind-logout'))
    }
    const message = data?.detail || `Request failed (${res.status})`
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }
  return data
}

export const api = {
  login: (identifier, password) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ identifier, password }) }),
  me: () => request('/auth/me'),
  dashboardStats: () => request('/dashboard/stats'),
  documents: () => request('/documents'),
  documentDetail: (id) => request(`/documents/${id}`),
  policies: () => request('/policies'),
  auditLogs: () => request('/audit-logs'),
  register: (form) =>
    request('/auth/register', { method: 'POST', body: JSON.stringify(form) }),
  analyze: (file, mode) => {
    const form = new FormData()
    form.append('file', file)
    form.append('mode', mode)
    return request('/analyze', { method: 'POST', body: form })
  },
}

export function saveSession(token, user) {
  localStorage.setItem('documind_token', token)
  localStorage.setItem('documind_user', JSON.stringify(user))
}

export function loadSession() {
  const token = localStorage.getItem('documind_token')
  const rawUser = localStorage.getItem('documind_user')
  if (!token || !rawUser) return null
  try {
    return { token, user: JSON.parse(rawUser) }
  } catch {
    return null
  }
}

export function clearSession() {
  localStorage.removeItem('documind_token')
  localStorage.removeItem('documind_user')
}

export function formatINR(value) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value || 0)
}

export function formatDate(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso.replace('Z', '+00:00')).toLocaleString('en-IN', {
      day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    })
  } catch {
    return iso
  }
}
