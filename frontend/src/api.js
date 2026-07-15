// Thin fetch wrapper around the Plate backend. Every helper returns parsed
// JSON (or null for 204) and throws a rich Error on non-2xx so callers can
// surface per-field validation messages and 409/422 details.

const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })

  const contentType = res.headers.get('content-type') || ''
  const body = contentType.includes('application/json') ? await res.json() : null

  if (!res.ok) {
    const message =
      (body && (body.detail || body.error)) || `Request failed (${res.status})`
    const error = new Error(message)
    error.status = res.status
    error.body = body // field-keyed errors for 400, {detail} for 409/422/503
    throw error
  }
  return body
}

function buildQuery(params) {
  const q = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') q.set(key, String(value))
  })
  const qs = q.toString()
  return qs ? `?${qs}` : ''
}

export function listMeals({ date, tag, search, page } = {}) {
  return request(`/api/meals/${buildQuery({ date, tag, search, page })}`)
}

export function getSummary(date) {
  return request(`/api/meals/summary/${buildQuery({ date })}`)
}

export function getTrends(days = 7) {
  return request(`/api/meals/trends/${buildQuery({ days })}`)
}

export function createMeal(payload) {
  return request('/api/meals/', { method: 'POST', body: JSON.stringify(payload) })
}

export function deleteMeal(id) {
  return request(`/api/meals/${id}/`, { method: 'DELETE' })
}

export function quickAdd(text) {
  return request('/api/meals/quick-add/', {
    method: 'POST',
    body: JSON.stringify({ text }),
  })
}
