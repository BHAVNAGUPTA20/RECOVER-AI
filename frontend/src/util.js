// Server timestamps are naive UTC ISO strings.
export const toDate = (s) => (s ? new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : s + 'Z') : null)
export const fmtTime = (s) => { const d = toDate(s); return d ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—' }
export const fmtDate = (s) => { const d = toDate(s); return d ? d.toLocaleDateString([], { day: '2-digit', month: 'short' }) : '—' }
export const fmtDT = (s) => { const d = toDate(s); return d ? `${d.toLocaleDateString([], { day: '2-digit', month: 'short' })} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : '—' }
export function ago(s) {
  const d = toDate(s); if (!d) return '—'
  const m = Math.round((Date.now() - d.getTime()) / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  if (m < 60 * 36) return `${Math.round(m / 60)} h ago`
  return `${Math.round(m / 1440)} d ago`
}
export function until(s) {
  const d = toDate(s); if (!d) return null
  const m = Math.round((d.getTime() - Date.now()) / 60000)
  return m
}
export const MOBILITY = ['In bed', 'Sitting out', 'Walking with help', 'Independent']
export const INTAKE = ['Nil / not tolerating', 'Sips only', 'Reduced', 'Adequate']
export const PONV = ['None', 'Nausea', 'Vomited once', 'Persistent vomiting']
export const SLEEP = ['Poor', 'Fair', 'Good', 'Very good']
export const SETTING = { PACU: 'PACU', WARD: 'Ward', HOME: 'Home recovery', CLOSED: 'Follow-up complete' }
export const ROLE_HOME = {
  nurse: '/nurse', resident: '/resident', consultant: '/consultant', patient: '/patient', caregiver: '/caregiver',
  hospital_admin: '/admin', quality_officer: '/quality', system_admin: '/sysadmin',
}
export const TIER_LABEL = {
  1: 'Home report awaiting review', 2: 'Review prompt', 3: 'Assessment overdue', 4: 'Functional delay',
  5: 'Documentation gap', 6: 'No configured prompt',
}
export const v = (x, unit = '') => (x === null || x === undefined ? '—' : `${Number.isInteger(x) ? x : Math.round(x * 10) / 10}${unit}`)
