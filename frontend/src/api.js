// Thin fetch wrapper. Session is an httpOnly SameSite=Strict cookie; state-changing
// requests carry the X-Requested-With header required by the server's CSRF check.
const listeners = new Set()
export const onUnauthorized = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : (detail?.message || JSON.stringify(detail)))
    this.status = status; this.detail = detail
  }
}

export async function api(path, { method = 'GET', body, raw = false } = {}) {
  const res = await fetch(path, {
    method, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'recover' },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && !path.startsWith('/api/auth/login')) listeners.forEach((f) => f())
  if (!res.ok) {
    let detail = res.statusText
    try { detail = (await res.json()).detail } catch { /* ignore */ }
    throw new ApiError(res.status, detail)
  }
  if (raw) return res
  return res.json()
}

export const get = (p) => api(p)
export const post = (p, body = {}) => api(p, { method: 'POST', body })
export const put = (p, body = {}) => api(p, { method: 'PUT', body })
export const patch = (p, body = {}) => api(p, { method: 'PATCH', body })

export async function download(path, filename) {
  const res = await api(path, { raw: true })
  const blob = await res.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = filename; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}
