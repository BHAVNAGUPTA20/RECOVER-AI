import { createContext, useCallback, useContext, useState } from 'react'
import { AlertTriangle, Info, X } from 'lucide-react'

export const Card = ({ title, icon: Icon, actions, children, pad = true, className = '', ...rest }) => (
  <section className={`card ${className}`} {...rest}>
    {title && <div className="card-head"><h3>{Icon && <Icon size={16} color="var(--teal-600)" />}{title}</h3><div className="row">{actions}</div></div>}
    <div className={pad ? 'card-body' : ''}>{children}</div>
  </section>
)

export const Stat = ({ label, value, sub, icon: Icon, tone = '', ...rest }) => (
  <div className={`card stat ${tone}`} {...rest}>
    <div className="label">{Icon && <Icon size={14} />}{label}</div>
    <div className="value">{value ?? '—'}</div>
    {sub && <div className="sub">{sub}</div>}
  </div>
)

export const Badge = ({ tone = '', children, ...rest }) => <span className={`badge ${tone}`} {...rest}>{children}</span>

export const Button = ({ variant = '', size = '', icon: Icon, children, busy, ...rest }) => (
  <button className={`btn ${variant} ${size}`} disabled={busy || rest.disabled} {...rest}>
    {busy ? <span className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} /> : Icon && <Icon size={15} />}{children}
  </button>
)

export const PageHead = ({ kicker, title, sub, children }) => (
  <div className="page-head">
    <div>{kicker && <div className="kicker">{kicker}</div>}<h1>{title}</h1>{sub && <p>{sub}</p>}</div>
    <div className="row wrap">{children}</div>
  </div>
)

export const Tabs = ({ tabs, value, onChange }) => (
  <div className="tabs" role="tablist">
    {tabs.map((t) => (
      <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? 'on' : ''} onClick={() => onChange(t.id)}>
        {t.icon && <t.icon size={15} />}{t.label}{t.count ? <Badge tone="coral">{t.count}</Badge> : null}
      </button>
    ))}
  </div>
)

export const Seg = ({ options, value, onChange, ...rest }) => (
  <div className="seg" {...rest}>
    {options.map((o) => {
      const val = typeof o === 'object' ? o.value : o
      const label = typeof o === 'object' ? o.label : o
      return <button type="button" key={String(val)} className={value === val ? 'on' : ''} onClick={() => onChange(value === val ? null : val)}>{label}</button>
    })}
  </div>
)

export function Drawer({ title, sub, onClose, children, footer, width }) {
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="drawer" style={width ? { width } : undefined} role="dialog" aria-label={title}>
        <div className="dh"><div><h2>{title}</h2>{sub && <div className="muted small">{sub}</div>}</div><button className="btn ghost" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
        <div className="db">{children}</div>
        {footer && <div className="df">{footer}</div>}
      </div>
    </div>
  )
}

export function Modal({ title, onClose, children, footer }) {
  return (
    <div className="overlay center" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={title}>
        <div className="mh"><h2>{title}</h2><button className="btn ghost" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
        <div className="mb">{children}</div>
        {footer && <div className="mf">{footer}</div>}
      </div>
    </div>
  )
}

export const Notice = ({ tone = 'info', children, icon }) => {
  const I = icon || (tone === 'danger' || tone === 'warn' ? AlertTriangle : Info)
  return <div className={`notice ${tone}`}><I size={17} style={{ flex: 'none', marginTop: 1 }} /><div>{children}</div></div>
}

export const Empty = ({ children }) => <div className="empty">{children}</div>
export const Loading = () => <div className="row" style={{ padding: 40, justifyContent: 'center' }}><div className="spinner" /></div>

export const Field = ({ label, children, hint }) => <label className="field">{label}{children}{hint && <span className="muted tiny" style={{ fontWeight: 400 }}>{hint}</span>}</label>

const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((msg, tone = '') => {
    const id = Math.random()
    setItems((x) => [...x, { id, msg, tone }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 4500)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">{items.map((t) => <div key={t.id} className={`toast ${t.tone}`}>{t.msg}</div>)}</div>
    </ToastCtx.Provider>
  )
}

export const errText = (e) => {
  const d = e?.detail
  if (!d) return e?.message || 'Something went wrong'
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join('; ')
  return [d.message, d.incomplete && `Incomplete: ${d.incomplete.join(', ')}`, d.open_prompts && `Open prompts: ${d.open_prompts.join('; ')}`, d.errors && d.errors.join('; ')].filter(Boolean).join(' — ')
}

export const Bar = ({ pct }) => <div className="bar"><div style={{ width: `${Math.max(0, Math.min(100, pct || 0))}%` }} /></div>

export function useAsync(fn, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true })
  const run = useCallback(async () => {
    set((s) => ({ ...s, loading: true }))
    try { set({ data: await fn(), error: null, loading: false }) } catch (e) { set({ data: null, error: e, loading: false }) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return [state, run]
}

import { useEffect } from 'react'
export function useLoad(fn, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    set((s) => ({ ...s, loading: true }))
    fn().then((data) => alive && set({ data, error: null, loading: false }))
      .catch((error) => alive && set({ data: null, error, loading: false }))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { ...state, reload: () => setTick((t) => t + 1) }
}
