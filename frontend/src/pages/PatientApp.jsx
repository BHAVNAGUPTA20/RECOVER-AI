import { useState } from 'react'
import { AlertTriangle, BookOpen, CalendarDays, Check, ClipboardCheck, Download, HeartPulse, Home, LogOut, Phone, ShieldCheck, Sparkles, Stethoscope, Users } from 'lucide-react'
import { download, get, post, put } from '../api'
import { useAuth } from '../auth'
import { STR } from '../i18n'
import { Badge, Button, Field, Loading, Notice, errText, useLoad, useToast } from '../components/ui'
import { fmtDT, fmtDate } from '../util'

const PAIN_COL = (n) => (n >= 7 ? '#C2502F' : n >= 4 ? '#E0A63B' : '#0E9C91')

export default function PatientApp({ mode = 'patient', patientId, onBack }) {
  const { user, logout } = useAuth()
  const toast = useToast()
  const [lang, setLang] = useState(user.preferred_language === 'hi' ? 'hi' : 'en')
  const [tab, setTab] = useState('today')
  const T = STR[lang]
  const base = mode === 'patient' ? '/api/me' : `/api/caregiver/patients/${patientId}`
  const data = useLoad(() => get(mode === 'patient' ? '/api/me/recovery' : `${base}/recovery`), [patientId])
  const switchLang = async () => {
    const l = lang === 'en' ? 'hi' : 'en'; setLang(l)
    if (mode === 'patient') { try { await put('/api/me/language', { language: l }) } catch { /* non-critical */ } }
  }
  if (data.loading && !data.data) return <Loading />
  if (data.error) return <div className="papp"><div className="papp-inner" style={{ padding: 20 }}><Notice tone="warn">{errText(data.error)}</Notice></div></div>
  const d = data.data
  const isGuardian = mode === 'caregiver' && d.is_guardian
  const scopes = d.scopes || null
  const can = (s) => !scopes || scopes.includes(s)
  const tabs = [['today', T.today, Home], ['checkin', T.checkin, HeartPulse], ['care', T.care, BookOpen], ...((mode === 'patient' || isGuardian) ? [['privacy', T.privacy, ShieldCheck]] : [])]
  return (
    <div className={`papp ${lang === 'hi' ? 'hi' : ''}`} lang={lang}>
      <div className="papp-inner">
        <div className="papp-top">
          <div className="row between">
            <span className="synthetic-pill" style={{ background: 'rgba(255,255,255,.14)', color: '#FDE9B5' }}>Synthetic demo</span>
            <div className="row" style={{ gap: 6 }}>
              <button className="btn sm" onClick={switchLang} style={{ background: 'rgba(255,255,255,.12)', color: '#fff', borderColor: 'transparent' }}>{T.language}</button>
              {onBack ? <button className="btn sm" onClick={onBack} style={{ background: 'rgba(255,255,255,.12)', color: '#fff', borderColor: 'transparent' }}>←</button>
                : <button className="btn sm" aria-label="Sign out" onClick={logout} style={{ background: 'rgba(255,255,255,.12)', color: '#fff', borderColor: 'transparent' }}><LogOut size={14} /></button>}
            </div>
          </div>
          <div style={{ marginTop: 16 }} className="small">{mode === 'caregiver' ? `${user.display_name} · ${isGuardian ? 'Guardian' : 'Caregiver'}` : T.hello}</div>
          <h1>{d.patient.label}</h1>
          {d.encounter && <p>{d.encounter.procedure} · {T.pod} {d.encounter.pod}</p>}
        </div>
        <div className="papp-body">
          {d.pending_team_review && (
            <div className="review-banner" role="alert">
              <div className="row"><AlertTriangle size={20} /><h3>{T.pending_review}</h3></div>
              <div className="small mt-s">{T.pending_review_sub}</div>
              <Contacts contacts={d.contacts} T={T} />
            </div>
          )}
          {tab === 'today' && <Today d={d} T={T} lang={lang} can={can} go={setTab} />}
          {tab === 'checkin' && <CheckIn d={d} T={T} lang={lang} base={base} mode={mode} reload={data.reload} toast={toast} />}
          {tab === 'care' && <Care d={d} T={T} lang={lang} can={can} />}
          {tab === 'privacy' && <Privacy T={T} lang={lang} mode={mode} base={base} toast={toast} reload={data.reload} />}
        </div>
      </div>
      <nav className="ptab"><div className="ptab-inner">{tabs.map(([id, label, I]) => <button key={id} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}><I size={20} />{label}</button>)}</div></nav>
    </div>
  )
}

function Journey({ stages, lang }) {
  const icons = { SURGERY: Stethoscope, PACU: HeartPulse, WARD: ClipboardCheck, DISCHARGE: Check, HOME: Home, FOLLOWUP: CalendarDays }
  return (
    <div className="journey">{stages.map((s) => {
      const I = icons[s.code]
      return <div key={s.code} className={`jstep ${s.status}`}><div className="jdot">{s.status === 'done' ? <Check size={15} /> : <I size={14} />}</div><div className="jl">{lang === 'hi' ? s.label_hi : s.label}</div></div>
    })}</div>
  )
}

function Today({ d, T, lang, can, go }) {
  if (!d.encounter) return <div className="pcard2">No active recovery episode.</div>
  const doneToday = d.checklist?.find((c) => c.code === 'checkin')?.done
  return (
    <>
      <div className="pcard2"><h3>{T.journey}</h3><div className="mt-s"><Journey stages={d.stages} lang={lang} /></div></div>
      {d.encounter.care_setting === 'HOME' || d.bedside_mode ? (
        <div className="pcard2">
          <div className="row between"><h3>{T.checklist}</h3>{doneToday && <Badge tone="teal">{T.done_today}</Badge>}</div>
          {can('recovery_checklist') && d.checklist?.map((c) => (
            <div key={c.code} className="yn"><span>{lang === 'hi' ? c.label_hi : c.label}</span>{c.done ? <Check color="var(--teal-600)" /> : <span className="tiny muted">—</span>}</div>
          ))}
          {d.checkin_enabled && !doneToday && <Button variant="primary" size="lg" className="block mt" onClick={() => go('checkin')}>{T.start_checkin}</Button>}
          {d.checkin_requires_consent && <Notice tone="warn">{T.checkin_needs_consent}</Notice>}
        </div>
      ) : <div className="pcard2"><Notice>{T.inpatient}</Notice></div>}
      {can('recovery_checklist') && d.milestones && (
        <div className="pcard2"><h3>{T.milestones}</h3>
          {d.milestones.map((m) => <div key={m.code} className="yn"><span>{lang === 'hi' ? m.label_hi : m.label}</span>
            <Badge tone={m.status === 'achieved' ? 'teal' : 'outline'}>{m.status === 'achieved' ? '✓' : `${T.pod} ${m.expected_by_pod}`}</Badge></div>)}
        </div>
      )}
      <div className="pcard2"><h3>{T.contacts}</h3><Contacts contacts={d.contacts} T={T} /><div className="tiny muted mt-s">{T.not_safe_note}</div></div>
    </>
  )
}

function Contacts({ contacts, T }) {
  return (
    <div>
      {contacts.map((c) => <div key={c.label} className={`contact-card ${c.emergency ? 'em' : ''}`}><div><div style={{ fontWeight: 600 }}>{c.label}</div><div className="tiny muted">{c.hours}</div></div><a href={`tel:${c.phone.split(' ')[0]}`}><Phone size={14} /> {c.phone}</a></div>)}
      <div className="small mt-s" style={{ fontWeight: 600 }}>{T.emergency}</div>
    </div>
  )
}

function Choice({ options, value, onChange }) {
  return <div className="big-choice">{options.map((o, i) => <button key={i} type="button" className={value === i ? 'on' : ''} onClick={() => onChange(i)}>{value === i ? <Check size={16} /> : <span style={{ width: 16 }} />}{o}</button>)}</div>
}

function CheckIn({ d, T, lang, base, mode, reload, toast }) {
  const tool = d.pain_tools?.[0] || 'NRS'
  const [f, setF] = useState({ pain_tool: mode === 'caregiver' && d.patient.paediatric ? 'FACES' : 'NRS', wound_status: 'clean' })
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState(null)
  const set = (k, val) => setF((x) => ({ ...x, [k]: val }))
  if (!d.checkin_enabled) return <div className="pcard2"><Notice tone={d.checkin_requires_consent ? 'warn' : 'info'}>{d.checkin_requires_consent ? T.checkin_needs_consent : T.inpatient}</Notice></div>
  if (res) {
    return (
      <div className={res.routed_for_review ? 'review-banner' : 'pcard2'}>
        <h3>{res.routed_for_review ? T.pending_review : '✓'}</h3>
        <p className="small">{res.message}</p>
        {res.symptoms_for_review?.length > 0 && <div className="small">• {res.symptoms_for_review.join(' • ')}</div>}
        <Contacts contacts={res.contacts} T={T} />
        <Button className="block mt" onClick={() => { setRes(null); reload() }}>OK</Button>
      </div>
    )
  }
  async function submit() {
    setBusy(true)
    try {
      const body = { ...f, temp: f.temp ? Number(f.temp) : null }
      setRes(await post(`${base}/checkin?lang=${lang}`, body))
    } catch (e) { toast(errText(e), 'error') } finally { setBusy(false) }
  }
  return (
    <>
      {d.bedside_mode && <Notice>Parent / guardian report from the bedside. Nurses continue to record clinical observations.</Notice>}
      <div className="pcard2">
        <h3>{T.pain}</h3><div className="tiny muted">{T.pain_hint}{f.pain_tool !== 'NRS' ? ` · ${f.pain_tool}` : ''}</div>
        <div className="pain-scale mt-s">{[...Array(11).keys()].map((n) => <button key={n} type="button" aria-label={`pain ${n}`} className={f.pain_score === n ? 'on' : ''} style={f.pain_score === n ? { background: PAIN_COL(n) } : undefined} onClick={() => set('pain_score', n)}>{n}</button>)}</div>
      </div>
      <div className="pcard2"><h3>{T.nausea}</h3><div className="mt-s"><Choice options={T.ponv} value={f.ponv} onChange={(x) => set('ponv', x)} /></div></div>
      <div className="pcard2"><h3>{T.intake}</h3><div className="mt-s"><Choice options={T.intake_opts} value={f.oral_intake} onChange={(x) => set('oral_intake', x)} /></div></div>
      <div className="pcard2"><h3>{T.mobility}</h3><div className="mt-s"><Choice options={T.mob_opts} value={f.mobility_level} onChange={(x) => set('mobility_level', x)} /></div></div>
      <div className="pcard2"><h3>{T.sleep}</h3><div className="mt-s"><Choice options={T.sleep_opts} value={f.sleep_quality} onChange={(x) => set('sleep_quality', x)} /></div></div>
      <div className="pcard2"><h3>{T.wound}</h3><div className="big-choice mt-s">{Object.entries(T.wound_opts).map(([k, l]) => <button key={k} type="button" className={f.wound_status === k ? 'on' : ''} onClick={() => set('wound_status', k)}>{f.wound_status === k ? <Check size={16} /> : <span style={{ width: 16 }} />}{l}</button>)}</div></div>
      <div className="pcard2"><h3>{T.symptoms}</h3>
        {Object.entries(T.sym).map(([k, l]) => (
          <div key={k} className="yn"><span>{l}</span><div className="seg"><button type="button" className={f[k] === true ? 'on' : ''} onClick={() => set(k, true)}>{T.yes}</button><button type="button" className={f[k] === false ? 'on' : ''} onClick={() => set(k, false)}>{T.no}</button></div></div>
        ))}
        <div className="mt"><Field label={T.temp}><input className="input" inputMode="decimal" value={f.temp || ''} onChange={(e) => set('temp', e.target.value)} /></Field></div>
        <div className="mt-s"><Field label={T.notes}><textarea className="input" value={f.notes || ''} onChange={(e) => set('notes', e.target.value)} /></Field></div>
      </div>
      <Button variant="primary" size="lg" className="block" busy={busy} onClick={submit} data-testid="submit-checkin">{T.submit}</Button>
      <div className="tiny muted" style={{ textAlign: 'center' }}>{T.not_safe_note}</div>
    </>
  )
}

function Care({ d, T, lang, can }) {
  return (
    <>
      {can('discharge_instructions') && <div className="pcard2"><h3>{T.instructions}</h3>
        {d.discharge_instructions ? <p className="small" style={{ whiteSpace: 'pre-line' }}>{(lang === 'hi' ? d.discharge_instructions.hi : d.discharge_instructions.en) || d.discharge_instructions.en}</p> : <div className="muted small mt-s">{T.no_instructions}</div>}
      </div>}
      {can('appointments') && <div className="pcard2"><h3>{T.appointments}</h3>
        {(d.appointments || []).length === 0 ? <div className="muted small">—</div> : d.appointments.map((a, i) => <div key={i} className="yn"><div><b>{a.kind}</b><div className="tiny muted">{a.location}</div></div><Badge tone={a.status === 'completed' ? 'teal' : 'blue'}>{fmtDT(a.at)}</Badge></div>)}
      </div>}
      <div className="pcard2"><h3><Sparkles size={15} /> {T.learn}</h3>{d.education[lang].map((e) => <div key={e.title} className="mt"><b>{e.title}</b><div className="small">{e.body}</div></div>)}<div className="tiny muted mt">Illustrative education content — requires local clinical review.</div></div>
      {can('recovery_checklist') && d.journey && <div className="pcard2"><h3>{T.journey}</h3><div className="timeline mt-s">{d.journey.map((e, i) => <div key={i} className={`tl-item ${e.type}`}><div className="when">{fmtDT(e.at)}</div><div className="what small">{e.title}</div></div>)}</div></div>}
    </>
  )
}

function Privacy({ T, lang, mode, base, toast }) {
  const consents = useLoad(() => get(`${base}/consents`), [base])
  const caregivers = useLoad(() => (mode === 'patient' ? get('/api/me/caregivers') : Promise.resolve(null)), [mode])
  const rights = useLoad(() => (mode === 'patient' ? get('/api/me/rights-requests') : Promise.resolve([])), [mode])
  const abdm = useLoad(() => (mode === 'patient' ? get('/api/me/abdm/consent-requests') : Promise.resolve([])), [mode])
  const [rq, setRq] = useState({ request_type: 'access', details: '' })
  const [cg, setCg] = useState({ caregiver_username: '', relationship_label: '', scopes: ['recovery_checklist', 'appointments'] })
  const act = async (fn, msg, after) => { try { const r = await fn(); toast(msg + (r?.effects?.length ? ` — ${r.effects.join('; ')}` : '')); after?.() } catch (e) { toast(errText(e), 'error') } }
  if (consents.loading && !consents.data) return <Loading />
  const c = consents.data
  return (
    <>
      <div className="pcard2"><h3>{T.consents}</h3><div className="tiny muted">Privacy notice v{c.notice_version} · {mode === 'caregiver' ? 'acting as verified guardian' : 'you can change these at any time'}</div>
        {c.purposes.map((p) => {
          const active = c.history.find((h) => h.purpose_code === p.code && h.status === 'active')
          return (
            <div key={p.code} className="yn" style={{ alignItems: 'flex-start' }}>
              <div className="grow"><b className="small">{lang === 'hi' ? p.name_hi : p.name}</b><div className="tiny muted">{lang === 'hi' ? p.description_hi : p.description}</div>
                <div className="tiny muted">Data: {p.data_categories.join(', ')} · Basis: {p.lawful_basis.replaceAll('_', ' ')}</div>
                {active && <div className="tiny" style={{ color: 'var(--teal-700)' }}>{T.active} since {fmtDate(active.given_at)} ({active.given_by_relationship})</div>}</div>
              {p.requires_consent ? (active ? <Button size="sm" onClick={() => act(() => post(`${base}/consents/${active.id}/withdraw`, {}), 'Consent withdrawn', consents.reload)}>{T.withdraw}</Button>
                : <Button size="sm" variant="primary" onClick={() => act(() => post(`${base}/consents`, { purpose_code: p.code, notice_version: c.notice_version }), 'Consent recorded', consents.reload)}>{T.give}</Button>) : <Badge tone="outline">Info</Badge>}
            </div>)
        })}
      </div>
      {mode === 'patient' && caregivers.data && <div className="pcard2"><h3><Users size={15} /> {T.caregivers}</h3>
        {caregivers.data.links.map((l) => <div key={l.id} className="yn"><div><b className="small">{l.caregiver}</b> <span className="tiny muted">({l.relationship})</span><div className="tiny muted">{l.scopes.join(', ')}{l.revoked_at ? ' · revoked' : ''}</div></div>
          {!l.revoked_at && !l.is_guardian && <Button size="sm" onClick={() => act(() => post(`/api/me/caregivers/${l.id}/revoke`), 'Access revoked', caregivers.reload)}>{T.revoke}</Button>}</div>)}
        <div className="divider" />
        <Field label="Caregiver username"><input className="input" value={cg.caregiver_username} onChange={(e) => setCg({ ...cg, caregiver_username: e.target.value })} placeholder="e.g. caregiver.priya" /></Field>
        <div className="mt-s"><Field label="Relationship"><input className="input" value={cg.relationship_label} onChange={(e) => setCg({ ...cg, relationship_label: e.target.value })} /></Field></div>
        <div className="row wrap mt-s">{Object.entries(caregivers.data.available_scopes).map(([k, l]) => <label key={k} className={`check ${cg.scopes.includes(k) ? 'on good' : ''}`}><input type="checkbox" checked={cg.scopes.includes(k)} onChange={(e) => setCg({ ...cg, scopes: e.target.checked ? [...cg.scopes, k] : cg.scopes.filter((x) => x !== k) })} /><span className="tiny">{l}</span></label>)}</div>
        <Button className="block mt" onClick={() => act(() => post('/api/me/caregivers', cg), 'Access granted', caregivers.reload)}>{T.grant}</Button>
      </div>}
      {mode === 'patient' && <div className="pcard2"><h3>{T.abdm}</h3><div className="tiny muted">DEMO MODE — simulated ABDM consent manager. In live ABDM you decide in your PHR / consent-manager app.</div>
        {(abdm.data || []).length === 0 ? <div className="muted small mt-s">—</div> : abdm.data.map((r) => (
          <div key={r.id} className="yn"><div><b className="small">{r.requester}</b><div className="tiny muted">{r.purpose} · {r.hi_types.join(', ')} · {fmtDate(r.date_from)}–{fmtDate(r.date_to)}</div><Badge tone={r.status === 'GRANTED' ? 'teal' : r.status === 'REQUESTED' ? 'amber' : 'coral'}>{r.status}</Badge></div>
            <div className="col" style={{ gap: 4 }}>{r.status === 'REQUESTED' && <><Button size="sm" variant="primary" onClick={() => act(() => post(`/api/me/abdm/consent-requests/${r.id}/decide`, { decision: 'GRANTED' }), 'Consent granted', abdm.reload)}>{T.approve}</Button><Button size="sm" onClick={() => act(() => post(`/api/me/abdm/consent-requests/${r.id}/decide`, { decision: 'DENIED' }), 'Denied', abdm.reload)}>{T.deny}</Button></>}
              {r.status === 'GRANTED' && <Button size="sm" onClick={() => act(() => post(`/api/me/abdm/consent-requests/${r.id}/decide`, { decision: 'REVOKED' }), 'Revoked', abdm.reload)}>{T.revoke}</Button>}</div></div>))}
      </div>}
      {mode === 'patient' && <div className="pcard2"><h3>{T.rights}</h3>
        <Button className="block" icon={Download} onClick={() => download('/api/me/data-export', 'my-recover-data.json').then(() => toast('Downloaded'))}>{T.export}</Button>
        <div className="mt"><select className="input" value={rq.request_type} onChange={(e) => setRq({ ...rq, request_type: e.target.value })}>{['access', 'correction', 'erasure', 'grievance', 'nomination'].map((x) => <option key={x}>{x}</option>)}</select></div>
        <div className="mt-s"><textarea className="input" value={rq.details} onChange={(e) => setRq({ ...rq, details: e.target.value })} placeholder="Describe your request" /></div>
        <Button className="block mt-s" variant="primary" disabled={rq.details.length < 5} onClick={() => act(() => post('/api/me/rights-requests', rq), 'Request submitted', () => { setRq({ ...rq, details: '' }); rights.reload() })}>{T.request}</Button>
        {(rights.data || []).map((r) => <div key={r.id} className="yn"><div className="small"><b>{r.type}</b> · {r.status}<div className="tiny muted">{r.response || r.details}</div></div><span className="tiny muted">{fmtDate(r.created_at)}</span></div>)}
      </div>}
    </>
  )
}
