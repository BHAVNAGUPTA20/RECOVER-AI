import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowRightLeft, BookUser, Brain, ClipboardCheck, ClipboardList, ClipboardPlus, FileJson, FileText,
  HeartPulse, LogOut as Exit, Megaphone, Network, PenLine, ShieldAlert, Sparkles, Stethoscope, Table2 } from 'lucide-react'
import { ApiError, get, patch, post, put } from '../api'
import { useAuth } from '../auth'
import { Badge, Button, Card, Drawer, Empty, Field, Loading, Modal, Notice, PageHead, Seg, Tabs, errText, useLoad, useToast } from './ui'
import { DueBadge, FlagCard, Milestones, TrendCharts } from './Intelligence'
import QuickAssessment from './QuickAssessment'
import { INTAKE, MOBILITY, PONV, ago, fmtDT, v } from '../util'

export default function PatientRecordPage() {
  const { eid } = useParams()
  const rec = useLoad(() => get(`/api/encounters/${eid}/record`), [eid])
  if (rec.loading && !rec.data) return <Loading />
  if (rec.error) return <AccessDenied error={rec.error} />
  return <PatientRecord record={rec.data} reload={rec.reload} />
}

function AccessDenied({ error }) {
  const bg = error instanceof ApiError && error.status === 403 && error.detail?.break_glass_available
  return (
    <div style={{ maxWidth: 680 }}>
      <PageHead kicker="Access control" title={bg ? 'Not in your care relationship' : 'Record not available'} />
      <Notice tone="warn">{errText(error)}</Notice>
      {bg && <div className="mt"><EmergencyAccess /></div>}
    </div>
  )
}

export function EmergencyAccess() {
  const toast = useToast()
  const nav = useNavigate()
  const [mrn, setMrn] = useState('')
  const [found, setFound] = useState(null)
  const [just, setJust] = useState('')
  async function search() {
    try { const r = await get(`/api/patients/search?mrn=${encodeURIComponent(mrn)}`); setFound(r); if (!r.found) toast('No patient with that hospital ID', 'error') } catch (e) { toast(errText(e), 'error') }
  }
  async function grant() {
    try {
      const g = await post(`/api/patients/${found.patient_id}/break-glass`, { justification: just })
      toast(g.notice)
      const r = await get(`/api/patients/${found.patient_id}/current-encounter`)
      nav(`/patients/${r.encounter_id}`)
    } catch (e) { toast(errText(e), 'error') }
  }
  return (
    <Card title="Emergency (break-glass) access" icon={ShieldAlert}>
      <div className="small muted">For patients outside your care team or ward, only when clinically necessary. Access is time-limited, logged with your justification and reviewed by the privacy desk.</div>
      <div className="row mt-s"><input className="input" placeholder="Exact hospital ID e.g. RA-1018" value={mrn} onChange={(e) => setMrn(e.target.value)} /><Button onClick={search} disabled={mrn.length < 3}>Find</Button></div>
      {found?.found && <div className="mt-s">
        <Field label="Clinical justification (min. 20 characters)"><textarea className="input" value={just} onChange={(e) => setJust(e.target.value)} /></Field>
        <Button variant="coral" className="mt-s" disabled={just.length < 20} onClick={grant}>Request emergency access</Button>
      </div>}
    </Card>
  )
}

export function PatientRecord({ record, reload }) {
  const { user } = useAuth()
  const P = record.permissions
  const [sp] = useSearchParams()
  const [tab, setTab] = useState(sp.get('tab') || 'overview')
  const [drawer, setDrawer] = useState(null)
  const e = record.engine
  const prompts = e.flags.filter((f) => f.kind === 'review_prompt')
  const gaps = e.flags.filter((f) => f.kind === 'data_gap')
  const info = e.flags.filter((f) => f.kind === 'information')
  const openTasks = record.tasks.filter((t) => ['open', 'acknowledged'].includes(t.status))
  const last = record.observations.filter((o) => o.status === 'final').slice(-1)[0]
  const tabs = [
    { id: 'overview', label: 'Recovery intelligence', icon: Brain, count: prompts.length },
    { id: 'obs', label: 'Observations', icon: Table2 },
    { id: 'review', label: 'Review & notes', icon: Stethoscope },
    { id: 'handover', label: 'Handover & transfer', icon: ArrowRightLeft },
    { id: 'tasks', label: 'Tasks', icon: ClipboardList, count: openTasks.length },
    { id: 'plan', label: 'Plan & discharge', icon: ClipboardCheck },
    { id: 'passport', label: 'Recovery Passport', icon: BookUser },
    { id: 'interop', label: 'FHIR / ABDM', icon: Network },
  ]
  return (
    <div>
      <div className="hero mb">
        <div className="row between top wrap">
          <div>
            <div className="kicker">{record.encounter.specialty} · {record.pathway.name}</div>
            <h1>{record.patient.label} <span style={{ fontWeight: 500, fontSize: 18, color: '#B9D3DB' }}>· {record.patient.age} y · {record.patient.sex}</span></h1>
            <p>{record.encounter.procedure} · {record.encounter.anaesthesia_type || 'Anaesthesia not recorded'}{record.encounter.asa_class ? ` · ASA ${record.encounter.asa_class}` : ''}</p>
            <div className="row wrap mt-s">
              <Badge tone="navy">{record.patient.mrn}</Badge><Badge tone="teal">{record.encounter.setting_label}{record.encounter.ward ? ` · ${record.encounter.ward}` : ''}</Badge>
              <Badge tone="blue">POD {e.pod}</Badge>{record.patient.paediatric && <Badge tone="violet">Paediatric pathway</Badge>}
              <Badge tone="amber">{record.patient.data_origin} data</Badge>{record.patient.scenario && <Badge tone="outline" style={{ color: '#DCE7EC' }}>{record.patient.scenario}</Badge>}
            </div>
          </div>
          <div className="col" style={{ alignItems: 'flex-end', gap: 8 }}>
            <div className="row wrap">
              {P['observation.create'] && record.encounter.status === 'active' && <Button variant="primary" icon={ClipboardPlus} onClick={() => setDrawer('assess')}>Quick assessment</Button>}
              {(P['escalate.to_resident'] || P['escalate.to_consultant']) && <Button icon={Megaphone} onClick={() => setDrawer('escalate')}>Escalate</Button>}
            </div>
            <div className="small" style={{ color: '#C9DCE3' }}>Consultant: {record.encounter.consultant || '—'} · Resident: {record.encounter.resident || '—'} · Nurse: {record.encounter.primary_nurse || '—'}</div>
          </div>
        </div>
      </div>
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'overview' && <Overview record={record} prompts={prompts} gaps={gaps} info={info} last={last} reload={reload} />}
      {tab === 'obs' && <Observations record={record} reload={reload} />}
      {tab === 'review' && <Review record={record} reload={reload} />}
      {tab === 'handover' && <Handover record={record} reload={reload} />}
      {tab === 'tasks' && <TaskList tasks={record.tasks} reload={reload} />}
      {tab === 'plan' && <Plan record={record} reload={reload} />}
      {tab === 'passport' && <Passport events={record.passport} />}
      {tab === 'interop' && <Interop record={record} reload={reload} />}
      {drawer === 'assess' && <QuickAssessment record={record} onClose={() => { setDrawer(null); reload() }} onSaved={() => {}} />}
      {drawer === 'escalate' && <Escalate record={record} user={user} onClose={() => setDrawer(null)} onDone={reload} />}
    </div>
  )
}

function Overview({ record, prompts, gaps, info, last, reload }) {
  const e = record.engine
  const toast = useToast()
  const recordMs = async (code) => {
    try { await post(`/api/encounters/${record.encounter.id}/milestones`, { code, status: 'achieved' }); toast('Milestone recorded'); reload() } catch (err) { toast(errText(err), 'error') }
  }
  return (
    <div className="grid g-side">
      <div className="col">
        <div className="grid g4">
          <div className="card stat"><div className="label">Next assessment</div><div style={{ marginTop: 6 }}><DueBadge next={e.next_due_at} overdue={e.overdue_minutes} /></div><div className="sub">Care-plan interval {e.interval_min ? `${e.interval_min} min` : '—'}</div></div>
          <div className={`card stat ${prompts.length ? 'alert' : ''}`}><div className="label">Review prompts</div><div className="value">{prompts.length}</div><div className="sub">{e.priority_reason}</div></div>
          <div className="card stat"><div className="label">Data gaps</div><div className="value">{gaps.length}</div><div className="sub">Missing data is never treated as normal</div></div>
          <div className="card stat"><div className="label">Milestones</div><div className="value">{e.counts.milestones_achieved}/{e.counts.milestones_total}</div><div className="sub">{e.counts.milestones_behind} behind template</div></div>
        </div>
        {e.notices.map((n, i) => <Notice key={i} tone={n.startsWith('Paediatric') ? 'warn' : 'info'}>{n}</Notice>)}
        <Card title="What needs attention — and why" icon={AlertTriangle} actions={<span className="tiny muted">Engine run {fmtDT(e.generated_at)} · {e.rulesets_applied.join(', ') || 'no physiological rule set'}</span>}>
          {prompts.length + gaps.length + info.length === 0 ? (
            <Notice tone="ok">No configured review prompt is present in the recorded data. This does not establish that the patient is safe, and it does not approve discharge.</Notice>
          ) : <div className="col">{[...prompts, ...gaps, ...info].map((f) => <FlagCard key={f.id} f={f} />)}</div>}
          <div className="disclaimer">{e.disclaimer}</div>
        </Card>
        <Card title="Recovery trajectory" icon={Activity}><TrendCharts observations={record.observations} paediatric={record.patient.paediatric} /></Card>
      </div>
      <div className="col">
        <Card title="Latest recorded assessment" icon={HeartPulse}>
          {!last ? <Empty>No assessment recorded</Empty> : (
            <>
              <div className="tiny muted">{fmtDT(last.recorded_at)} · {ago(last.recorded_at)} · {last.source}{last.recorded_by_name ? ` (${last.recorded_by_name})` : ''}</div>
              <div className="kv">
                {[['HR', v(last.hr, ' bpm')], ['BP', last.sbp ? `${v(last.sbp)}/${v(last.dbp)}` : '—'], ['SpO₂', v(last.spo2, '%')], ['RR', v(last.rr, '/min')], ['Temp', v(last.temp, ' °C')],
                  ['Pain', last.pain_score != null ? `${last.pain_score}/10 ${last.pain_tool || ''}` : '—'], ['Mobility', last.mobility_level != null ? MOBILITY[last.mobility_level] : '—'],
                  ['Oral intake', last.oral_intake != null ? INTAKE[last.oral_intake] : '—'], ['PONV', last.ponv != null ? PONV[last.ponv] : '—'], ['Wound', last.wound_status || '—']].map(([k, val]) =>
                  <div key={k}><div className="k">{k}</div><div className="v" style={{ color: val === '—' ? 'var(--faint)' : undefined }}>{val}</div></div>)}
              </div>
              {last.notes && <div className="why">{last.notes}</div>}
            </>
          )}
        </Card>
        <Card title={`Recovery milestones · POD ${e.pod}`} icon={ClipboardCheck}><Milestones items={e.milestones} onRecord={record.permissions['milestone.record'] && record.encounter.status === 'active' ? recordMs : null} /></Card>
        <Card title="Context" icon={FileText}>
          <div className="small"><b>Pre-operative:</b> {record.encounter.preop_context || '—'}</div>
          <div className="small mt-s"><b>Intra-operative:</b> {record.encounter.intraop_summary || '—'}</div>
          <div className="small mt-s"><b>Escalation route:</b> {record.pathway.escalation_route}</div>
          <div className="small mt-s"><b>Pathway governance:</b> v{record.pathway.version} · {record.pathway.governance_status}{record.pathway.demo_only ? ' · demo only' : ''}</div>
          {record.encounter.care_plan_notes && <div className="small mt-s"><b>Consultant care plan:</b> {record.encounter.care_plan_notes}{record.encounter.obs_interval_override_min ? ` (observations every ${record.encounter.obs_interval_override_min} min)` : ''} — {record.encounter.care_plan_approved_by}</div>}
        </Card>
      </div>
    </div>
  )
}

function Observations({ record, reload }) {
  const [amend, setAmend] = useState(null)
  const cols = [['hr', 'HR'], ['sbp', 'SBP'], ['dbp', 'DBP'], ['spo2', 'SpO₂'], ['rr', 'RR'], ['temp', 'T'], ['pain_score', 'Pain'], ['ponv', 'PONV'], ['mobility_level', 'Mob'], ['oral_intake', 'Intake'], ['wound_status', 'Wound']]
  const rows = [...record.observations].reverse()
  return (
    <Card pad={false} title="All observations (amended versions retained)" icon={Table2}>
      <div style={{ overflowX: 'auto' }}>
        <table className="t">
          <thead><tr><th>Recorded</th><th>Source</th>{cols.map(([, l]) => <th key={l}>{l}</th>)}<th>Status</th><th /></tr></thead>
          <tbody>{rows.map((o) => (
            <tr key={o.id} style={o.status !== 'final' ? { opacity: .55 } : undefined}>
              <td>{fmtDT(o.recorded_at)}</td><td><Badge tone={o.source === 'patient' || o.source === 'caregiver' ? 'violet' : ''}>{o.source}</Badge></td>
              {cols.map(([k]) => <td key={k} style={{ color: o[k] == null ? 'var(--faint)' : undefined }}>{o[k] == null ? '—' : String(o[k])}</td>)}
              <td>{o.status}{o.amendment_reason && <div className="tiny muted">Reason: {o.amendment_reason}</div>}</td>
              <td>{o.status === 'final' && !['patient', 'caregiver'].includes(o.source) && record.permissions['observation.create'] && <button className="btn sm" onClick={() => setAmend(o)}>Amend</button>}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {amend && <AmendModal o={amend} onClose={() => setAmend(null)} onDone={reload} />}
    </Card>
  )
}

function AmendModal({ o, onClose, onDone }) {
  const toast = useToast()
  const [vals, setVals] = useState({ hr: o.hr ?? '', sbp: o.sbp ?? '', spo2: o.spo2 ?? '', rr: o.rr ?? '', temp: o.temp ?? '' })
  const [reason, setReason] = useState('')
  async function save() {
    try {
      const body = { reason }
      for (const [k, val] of Object.entries(vals)) body[k] = val === '' ? null : Number(val)
      await post(`/api/observations/${o.id}/amend`, body); toast('Amendment recorded; original retained'); onClose(); onDone()
    } catch (e) { toast(errText(e), 'error') }
  }
  return (
    <Modal title="Amend observation" onClose={onClose} footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" onClick={save} disabled={reason.length < 5}>Save amendment</Button></>}>
      <Notice>The original entry is kept and marked as amended. The change and reason are audited.</Notice>
      <div className="grid g3 mt">{Object.keys(vals).map((k) => <Field key={k} label={k.toUpperCase()}><input className="input" value={vals[k]} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} /></Field>)}</div>
      <Field label="Reason for amendment"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. transcription error" /></Field>
    </Modal>
  )
}

function Review({ record, reload }) {
  const { user } = useAuth()
  const toast = useToast()
  const P = record.permissions
  const canWrite = P['note.nursing'] || P['note.resident_review'] || P['note.consultant_review']
  const [summary, setSummary] = useState(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState({ assessment: '', plan: '' })
  const [concerns, setConcerns] = useState([])
  const prompts = record.engine.flags.filter((f) => f.kind === 'review_prompt')
  const loadSummary = async () => { setBusy(true); try { setSummary(await get(`/api/encounters/${record.encounter.id}/summary`)) } catch (e) { toast(errText(e), 'error') } finally { setBusy(false) } }
  const noteLabel = { nurse: 'Nursing note', resident: 'Resident clinical review', consultant: 'Consultant review & sign-off' }[user.role]
  async function save(sign) {
    try {
      const out = await post(`/api/encounters/${record.encounter.id}/notes`, { ...note, concerns_reviewed: concerns, sign, ai_synthesis_viewed: !!summary })
      toast(sign ? `Signed${out.tasks_closed ? ` · ${out.tasks_closed} review task(s) closed` : ''}` : 'Draft saved'); setNote({ assessment: '', plan: '' }); setConcerns([]); reload()
    } catch (e) { toast(errText(e), 'error') }
  }
  return (
    <div className="grid g-side">
      <div className="col">
        <Card title="Clinical summary" icon={Sparkles} actions={<Button size="sm" icon={Brain} busy={busy} onClick={loadSummary}>{summary ? 'Refresh' : 'Generate'}</Button>}>
          {!summary ? <div className="muted small">Generates a concise summary. Recorded facts and synthesis are shown separately; the synthesis never diagnoses or recommends treatment.</div> : (
            <>
              <span className="facts-label recorded">Recorded facts (documented data)</span>
              <table className="t mt-s"><tbody>{summary.facts.map((f, i) => (
                <tr key={i}><td style={{ width: 120 }} className="tiny muted">{f.at ? fmtDT(f.at) : '—'}<br />{f.source}</td><td className="small">{f.text}</td></tr>))}</tbody></table>
              <div className="mt"><span className="facts-label ai">{summary.provider === 'deterministic' ? 'Rule-based synthesis' : 'AI-generated synthesis'}</span></div>
              <div className="why" style={{ background: 'var(--violet-100)' }}>{summary.text}</div>
              <div className="tiny muted mt-s">{summary.label}{summary.safety_filter ? ` · ${summary.safety_filter}` : ''}. Verify against recorded facts before relying on it.</div>
            </>
          )}
        </Card>
        {canWrite && record.encounter.status === 'active' && (
          <Card title={noteLabel} icon={PenLine}>
            {prompts.length > 0 && <>
              <div className="small" style={{ fontWeight: 600 }}>Concerns reviewed in this note</div>
              <div className="row wrap mt-s">{prompts.map((f) => <label key={f.id} className={`check ${concerns.includes(f.title) ? 'on good' : ''}`}><input type="checkbox" checked={concerns.includes(f.title)} onChange={(e) => setConcerns((c) => e.target.checked ? [...c, f.title] : c.filter((x) => x !== f.title))} />{f.title}</label>)}</div>
            </>}
            <Field label="Assessment"><textarea className="input" value={note.assessment} onChange={(e) => setNote({ ...note, assessment: e.target.value })} placeholder="Your clinical assessment (your judgement, not the engine's)" /></Field>
            <div className="mt-s"><Field label="Plan"><textarea className="input" value={note.plan} onChange={(e) => setNote({ ...note, plan: e.target.value })} placeholder="Plan / actions" /></Field></div>
            <div className="row mt"><Button onClick={() => save(false)} disabled={note.assessment.length < 3}>Save draft</Button><Button variant="primary" icon={PenLine} onClick={() => save(true)} disabled={note.assessment.length < 3}>Sign {user.role === 'consultant' ? 'review' : 'note'}</Button></div>
            <div className="tiny muted mt-s">Signing a resident or consultant review closes the review tasks it addresses. Resident reviews are routed to the consultant for oversight.</div>
          </Card>
        )}
      </div>
      <Card title="Notes" icon={FileText}>
        {record.notes.length === 0 ? <Empty>No notes yet</Empty> : record.notes.map((n) => (
          <div key={n.id} className="list-item" style={{ padding: '10px 0' }}>
            <div className="grow">
              <div className="row between"><b className="small">{n.type.replace('_', ' ')}</b><Badge tone={n.status === 'signed' ? 'teal' : 'amber'}>{n.status}</Badge></div>
              <div className="tiny muted">{n.author} ({n.author_role}) · {fmtDT(n.signed_at || n.created_at)}</div>
              {n.concerns_reviewed?.length > 0 && <div className="tiny mt-s">Reviewed: {n.concerns_reviewed.join('; ')}</div>}
              <div className="small mt-s">{n.assessment}</div>{n.plan && <div className="small muted">Plan: {n.plan}</div>}
              {n.countersigned_by && <div className="tiny" style={{ color: 'var(--teal-700)' }}>Countersigned by {n.countersigned_by}</div>}
              <div className="row mt-s">
                {n.status === 'draft' && n.author_id === user.id && <Button size="sm" onClick={async () => { await post(`/api/notes/${n.id}/sign`); reload() }}>Sign</Button>}
                {P['note.countersign'] && n.type === 'resident_review' && n.status === 'signed' && !n.countersigned_by && <Button size="sm" variant="primary" onClick={async () => { await post(`/api/notes/${n.id}/countersign`); toast('Countersigned'); reload() }}>Countersign</Button>}
              </div>
            </div>
          </div>))}
      </Card>
    </div>
  )
}

function Handover({ record, reload }) {
  const toast = useToast()
  const [draft, setDraft] = useState(null)
  const [type, setType] = useState(record.encounter.care_setting === 'PACU' ? 'PACU_TO_WARD' : 'SHIFT')
  const [wards, setWards] = useState([])
  const [ward, setWard] = useState('')
  useEffect(() => { get('/api/wards').then((w) => setWards(w.filter((x) => x.care_setting === 'WARD'))) }, [])
  const gen = async () => { try { setDraft(await post(`/api/encounters/${record.encounter.id}/handovers/draft?handover_type=${type}`)) } catch (e) { toast(errText(e), 'error') } }
  async function save(sign) {
    try { await post(`/api/encounters/${record.encounter.id}/handovers`, { handover_type: type, situation: draft.situation, background: draft.background, assessment: draft.assessment, recommendation: draft.recommendation, sign }); toast(sign ? 'Handover signed' : 'Draft saved'); setDraft(null); reload() } catch (e) { toast(errText(e), 'error') }
  }
  const signedPacu = record.handovers.find((h) => h.type === 'PACU_TO_WARD' && h.status === 'signed')
  async function transfer() {
    try { const out = await post(`/api/encounters/${record.encounter.id}/transfer`, { to_setting: 'WARD', ward_id: ward, handover_id: signedPacu.id }); toast(`Transferred to ${out.ward}`); reload() } catch (e) { toast(errText(e), 'error') }
  }
  return (
    <div className="grid g-side">
      <div className="col">
        {record.permissions['handover.write'] && record.encounter.status === 'active' && (
          <Card title="Structured SBAR handover" icon={ArrowRightLeft} actions={<><Seg options={[{ value: 'PACU_TO_WARD', label: 'PACU → ward' }, { value: 'SHIFT', label: 'Shift' }, { value: 'CLINICIAN', label: 'Clinician' }]} value={type} onChange={(x) => x && setType(x)} /><Button size="sm" variant="primary" onClick={gen}>Generate draft</Button></>}>
            {!draft ? <div className="muted small">The draft is assembled only from documented facts. Review and edit every section, then sign.</div> : (
              <div className="col">
                <Notice tone="warn">Generated from recorded documentation only. You must review, correct and add clinical judgement before signing.</Notice>
                {['situation', 'background', 'assessment', 'recommendation'].map((k) => (
                  <Field key={k} label={`${k[0].toUpperCase()} — ${k}`}><textarea className="input" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} style={{ minHeight: k === 'assessment' ? 120 : 70 }} /></Field>
                ))}
                <details><summary className="small">Source facts ({draft.source_facts.length})</summary>{draft.source_facts.map((f, i) => <div key={i} className="tiny muted">{f.at ? fmtDT(f.at) : ''} [{f.source}] {f.text}</div>)}</details>
                <div className="row"><Button onClick={() => save(false)}>Save draft</Button><Button variant="primary" icon={PenLine} onClick={() => save(true)}>Sign handover</Button></div>
              </div>
            )}
          </Card>
        )}
        {record.encounter.care_setting === 'PACU' && record.permissions['encounter.transfer'] && (
          <Card title="Transfer PACU → ward" icon={Exit}>
            {!signedPacu ? <Notice tone="warn">A signed PACU-to-ward SBAR handover is required before transfer. Local PACU discharge criteria apply.</Notice> : (
              <div className="row wrap">
                <select className="input" style={{ maxWidth: 280 }} value={ward} onChange={(e) => setWard(e.target.value)} aria-label="Destination ward"><option value="">Choose destination ward…</option>{wards.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select>
                <Button variant="primary" disabled={!ward} onClick={transfer}>Transfer with signed handover</Button>
              </div>
            )}
          </Card>
        )}
      </div>
      <Card title="Handovers" icon={FileText}>
        {record.handovers.length === 0 ? <Empty>No handovers</Empty> : record.handovers.map((h) => (
          <div key={h.id} className="list-item" style={{ padding: '10px 0' }}><div className="grow">
            <div className="row between"><b className="small">{h.type.replaceAll('_', ' ')}</b><Badge tone={h.status === 'signed' ? 'teal' : 'amber'}>{h.status}</Badge></div>
            <div className="tiny muted">{h.author} · {fmtDT(h.signed_at || h.created_at)}{h.received_by ? ` · received by ${h.received_by}` : ''}</div>
            <div className="small mt-s"><b>S</b> {h.situation}</div><div className="small"><b>B</b> {h.background}</div><div className="small"><b>A</b> {h.assessment}</div><div className="small"><b>R</b> {h.recommendation}</div>
            {h.status === 'signed' && !h.received_by && <Button size="sm" onClick={async () => { try { await post(`/api/handovers/${h.id}/receive`); reload() } catch (e) { toast(errText(e), 'error') } }}>Acknowledge receipt</Button>}
          </div></div>))}
      </Card>
    </div>
  )
}

export function TaskList({ tasks, reload, showPatient = false, onOpen }) {
  const toast = useToast()
  const [completing, setCompleting] = useState(null)
  const [note, setNote] = useState('')
  const open = tasks.filter((t) => ['open', 'acknowledged'].includes(t.status))
  const done = tasks.filter((t) => !['open', 'acknowledged'].includes(t.status)).slice(0, 15)
  const row = (t) => (
    <div key={t.id} className="list-item">
      <div className="grow">
        <div className="row wrap" style={{ gap: 6 }}>
          {t.priority === 'urgent_review' && <Badge tone="coral">Urgent routing</Badge>}<Badge tone="outline">{t.category.replaceAll('_', ' ')}</Badge><Badge tone="blue">→ {t.target_role}</Badge>
          {showPatient && <button className="btn ghost sm" onClick={() => onOpen?.(t)}>{t.patient_mrn} · {t.patient_label}</button>}
        </div>
        <div style={{ fontWeight: 600, marginTop: 4 }}>{t.title}</div>
        {t.detail && <div className="small muted" style={{ whiteSpace: 'pre-line' }}>{t.detail}</div>}
        <div className="tiny muted">Created {ago(t.created_at)} by {t.created_by}{t.assigned_name ? ` · assigned ${t.assigned_name}` : ''}{t.completion_note ? ` · ${t.completion_note}` : ''}</div>
        {['open', 'acknowledged'].includes(t.status) && <div className="row mt-s">
          {t.status === 'open' && <Button size="sm" onClick={async () => { try { await post(`/api/tasks/${t.id}/acknowledge`); reload() } catch (e) { toast(errText(e), 'error') } }}>Acknowledge</Button>}
          <Button size="sm" variant="primary" onClick={() => { setCompleting(t); setNote('') }}>Complete</Button>
          {t.status === 'acknowledged' && <Badge tone="teal">acknowledged</Badge>}
        </div>}
      </div>
    </div>
  )
  return (
    <Card pad={false} title={`Open tasks (${open.length})`} icon={ClipboardList}>
      {open.length === 0 ? <Empty>No open tasks</Empty> : open.map(row)}
      {done.length > 0 && <><div className="card-head" style={{ borderTop: '1px solid var(--line-2)' }}><h3 className="muted">Recently completed</h3></div><div style={{ opacity: .7 }}>{done.map(row)}</div></>}
      {completing && <Modal title="Complete task" onClose={() => setCompleting(null)} footer={<><Button onClick={() => setCompleting(null)}>Cancel</Button><Button variant="primary" onClick={async () => { try { await post(`/api/tasks/${completing.id}/complete`, { note }); toast('Task completed'); setCompleting(null); reload() } catch (e) { toast(errText(e), 'error') } }}>Complete</Button></>}>
        <div className="small" style={{ fontWeight: 600 }}>{completing.title}</div>
        <Field label="Outcome / documentation (required for review tasks)"><textarea className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </Modal>}
    </Card>
  )
}

function Plan({ record, reload }) {
  const toast = useToast()
  const P = record.permissions
  const list = record.pathway.discharge_checklist || []
  const d = record.discharge
  const [check, setCheck] = useState(d?.checklist || {})
  const [inst, setInst] = useState({ en: d?.instructions_en || '', hi: d?.instructions_hi || '' })
  const [approve, setApprove] = useState({ approval_note: '', acknowledge_open_concerns: '' })
  const [cp, setCp] = useState({ obs_interval_override_min: record.encounter.obs_interval_override_min || '', care_plan_notes: record.encounter.care_plan_notes || '' })
  const [inv, setInv] = useState('')
  const [out, setOut] = useState({ outcome_type: 'complication', description: '' })
  const openPrompts = record.engine.flags.filter((f) => f.kind === 'review_prompt')
  const act = async (fn, msg) => { try { await fn(); toast(msg); reload() } catch (e) { toast(errText(e), 'error') } }
  const inpatient = ['PACU', 'WARD'].includes(record.encounter.care_setting) && record.encounter.status === 'active'
  return (
    <div className="grid g2">
      <Card title="Discharge" icon={ClipboardCheck} actions={d && <Badge tone={d.status === 'approved' ? 'teal' : 'amber'}>{d.status.replaceAll('_', ' ')}</Badge>}>
        <Notice>Discharge is an independent decision by the responsible clinician. RECOVER AI never approves or recommends discharge.</Notice>
        {d?.status === 'approved' ? (
          <div className="mt small">Approved by <b>{d.approved_by}</b> on {fmtDT(d.approved_at)}.<div className="why">{d.approval_note}</div>{d.open_concerns_acknowledged && <div className="why">Open concerns considered: {d.open_concerns_acknowledged}</div>}</div>
        ) : inpatient && (P['discharge.prepare'] || P['discharge.approve']) ? (
          <>
            <div className="form-section">Pathway discharge checklist</div>
            {list.map((c) => <label key={c.code} className={`check ${check[c.code] ? 'on good' : ''}`} style={{ display: 'flex', marginBottom: 6 }}><input type="checkbox" checked={!!check[c.code]} onChange={(e) => setCheck({ ...check, [c.code]: e.target.checked })} />{c.label}</label>)}
            <div className="form-section">Patient instructions</div>
            <Field label="English"><textarea className="input" value={inst.en} onChange={(e) => setInst({ ...inst, en: e.target.value })} /></Field>
            <div className="mt-s"><Field label="हिन्दी (Hindi)"><textarea className="input hi" value={inst.hi} onChange={(e) => setInst({ ...inst, hi: e.target.value })} /></Field></div>
            <div className="row mt">
              <Button onClick={() => act(() => put(`/api/encounters/${record.encounter.id}/discharge`, { checklist: check, instructions_en: inst.en, instructions_hi: inst.hi, ready_for_approval: false }), 'Checklist saved')}>Save</Button>
              <Button variant="primary" onClick={() => act(() => put(`/api/encounters/${record.encounter.id}/discharge`, { checklist: check, instructions_en: inst.en, instructions_hi: inst.hi, ready_for_approval: true }), 'Marked ready for consultant decision')}>Mark ready for consultant decision</Button>
            </div>
            {P['discharge.approve'] && d?.status === 'ready_for_approval' && (
              <div className="mt-l">
                <div className="form-section">Consultant discharge decision</div>
                {openPrompts.length > 0 && <Notice tone="warn">Open review prompts: {openPrompts.map((f) => f.title).join('; ')}. Document how these were considered.</Notice>}
                <Field label="Decision note"><textarea className="input" value={approve.approval_note} onChange={(e) => setApprove({ ...approve, approval_note: e.target.value })} /></Field>
                <div className="mt-s"><Field label="Open concerns considered (if any)"><textarea className="input" value={approve.acknowledge_open_concerns} onChange={(e) => setApprove({ ...approve, acknowledge_open_concerns: e.target.value })} /></Field></div>
                <Button variant="navy" className="mt" onClick={() => act(() => post(`/api/encounters/${record.encounter.id}/discharge/approve`, approve), 'Discharge approved — home recovery started')}>Approve discharge (clinician decision)</Button>
              </div>
            )}
          </>
        ) : <Empty>{record.encounter.care_setting === 'HOME' ? 'Patient is at home.' : 'Your role cannot prepare discharge.'}</Empty>}
      </Card>
      <div className="col">
        <Card title="Consultant care plan" icon={ShieldAlert}>
          {P['careplan.edit'] ? (
            <>
              <Field label="Observation interval override (minutes)" hint="Leave empty to follow the pathway template."><input className="input" value={cp.obs_interval_override_min} onChange={(e) => setCp({ ...cp, obs_interval_override_min: e.target.value })} /></Field>
              <div className="mt-s"><Field label="Care plan notes"><textarea className="input" value={cp.care_plan_notes} onChange={(e) => setCp({ ...cp, care_plan_notes: e.target.value })} /></Field></div>
              <Button className="mt" onClick={() => act(() => put(`/api/encounters/${record.encounter.id}/careplan`, { obs_interval_override_min: cp.obs_interval_override_min ? Number(cp.obs_interval_override_min) : null, care_plan_notes: cp.care_plan_notes }), 'Care plan updated')}>Save care plan</Button>
            </>
          ) : <div className="small">{record.encounter.care_plan_notes || 'No consultant care-plan changes.'}<div className="tiny muted mt-s">Care-plan orders can only be changed by a consultant.</div></div>}
        </Card>
        <Card title="Investigations" icon={Activity}>
          {record.investigations.length === 0 && <div className="muted small">None tracked.</div>}
          {record.investigations.map((i) => (
            <div key={i.id} className="row between" style={{ padding: '6px 0', borderBottom: '1px dashed var(--line-2)' }}>
              <div><b className="small">{i.name}</b><div className="tiny muted">{i.status} · requested {fmtDT(i.requested_at)} by {i.requested_by}{i.result_summary ? ` · ${i.result_summary}` : ''}</div></div>
              {P['investigation.manage'] && i.status !== 'reviewed' && <Button size="sm" onClick={() => act(() => patch(`/api/investigations/${i.id}`, { status: i.status === 'requested' ? 'resulted' : 'reviewed', result_summary: i.status === 'requested' ? 'Result received (synthetic)' : null }), 'Updated')}>{i.status === 'requested' ? 'Mark resulted' : 'Mark reviewed'}</Button>}
            </div>))}
          {P['investigation.manage'] && <div className="row mt"><input className="input" placeholder="Track investigation e.g. Full blood count" value={inv} onChange={(e) => setInv(e.target.value)} /><Button onClick={() => act(() => post(`/api/encounters/${record.encounter.id}/investigations`, { name: inv }).then(() => setInv('')), 'Tracking')} disabled={inv.length < 2}>Add</Button></div>}
        </Card>
        <Card title="Outcomes (quality registry)" icon={FileText}>
          {record.outcomes.map((o, i) => <div key={i} className="small">• <b>{o.type.replace('_', ' ')}</b> — {o.description} <span className="muted tiny">({o.recorded_by})</span></div>)}
          {P['outcome.record'] && <div className="row wrap mt"><select className="input" style={{ maxWidth: 200 }} value={out.outcome_type} onChange={(e) => setOut({ ...out, outcome_type: e.target.value })}>{['complication', 'unplanned_icu', 'readmission', 'reoperation'].map((x) => <option key={x}>{x}</option>)}</select><input className="input grow" placeholder="Description" value={out.description} onChange={(e) => setOut({ ...out, description: e.target.value })} /><Button onClick={() => act(() => post(`/api/encounters/${record.encounter.id}/outcomes`, out), 'Outcome recorded')} disabled={out.description.length < 3}>Record</Button></div>}
        </Card>
      </div>
    </div>
  )
}

export function Passport({ events }) {
  return (
    <Card title="Recovery Passport — the complete journey" icon={BookUser}>
      {events.length === 0 ? <Empty>No events</Empty> : (
        <div className="timeline">{events.map((e) => (
          <div key={e.id || e.at + e.title} className={`tl-item ${e.type}`}>
            <div className="when">{fmtDT(e.at)} · {e.phase}{e.actor_role ? ` · ${e.actor_role}` : ''}{e.actor ? ` (${e.actor})` : ''}</div>
            <div className="what">{e.title}</div>{e.detail && <div className="small muted">{e.detail}</div>}
          </div>))}</div>
      )}
    </Card>
  )
}

function Interop({ record, reload }) {
  const toast = useToast()
  const P = record.permissions
  const [bundle, setBundle] = useState(null)
  const [abdm, setAbdm] = useState(null)
  const [addr, setAddr] = useState('demo.patient@sbx')
  const [txn, setTxn] = useState(null)
  const [otp, setOtp] = useState('')
  const [transfer, setTransfer] = useState(null)
  const pid = record.patient.id
  const loadAbdm = () => get(`/api/integrations/abdm/patients/${pid}/consent-requests`).then(setAbdm).catch((e) => toast(errText(e), 'error'))
  useEffect(() => { if (P['abdm.request']) loadAbdm() }, [pid]) // eslint-disable-line
  const act = async (fn, msg) => { try { const r = await fn(); if (msg) toast(msg); return r } catch (e) { toast(errText(e), 'error') } }
  if (!P['fhir.export'] && !P['abdm.request']) return <Notice>FHIR export and ABDM actions are available to residents and consultants.</Notice>
  return (
    <div className="grid g2">
      <Card title="FHIR R4 export (synthetic exchange)" icon={FileJson} actions={<><Button size="sm" onClick={() => act(() => get(`/api/integrations/fhir/encounters/${record.encounter.id}?profile=generic`).then(setBundle))}>Generic bundle</Button><Button size="sm" variant="primary" onClick={() => act(() => get(`/api/integrations/fhir/encounters/${record.encounter.id}?profile=abdm`).then(setBundle))}>ABDM discharge summary</Button></>}>
        {!bundle ? <div className="muted small">Builds HL7 FHIR resources (Patient, Encounter, Procedure, Observation with LOINC codes, CarePlan, CareTeam, DocumentReference, Provenance). The ABDM option applies NRCeS profile URLs and a DischargeSummaryRecord composition.</div> : (
          <>
            <div className="row wrap small"><Badge tone="teal">Bundle.type = {bundle.type}</Badge><Badge>{bundle.entry.length} entries</Badge>{[...new Set(bundle.entry.map((e) => e.resource.resourceType))].map((t) => <Badge key={t} tone="outline">{t}</Badge>)}</div>
            <pre className="json mt-s">{JSON.stringify(bundle, null, 2).slice(0, 12000)}</pre>
          </>
        )}
      </Card>
      {P['abdm.request'] && abdm && (
        <Card title="ABDM — DEMO MODE (mock HIE-CM)" icon={Network} actions={<Badge tone="amber">Mock · no ABDM system contacted</Badge>}>
          <div className="small"><b>ABHA:</b> {abdm.abha_address ? `${abdm.abha_address} (${abdm.abha_number_masked}, linked via ${abdm.abha_link_mode})` : 'not linked — ABHA is optional and never required for care'}</div>
          {!abdm.abha_address && (
            <div className="mt-s">
              {!txn ? <div className="row"><input className="input" value={addr} onChange={(e) => setAddr(e.target.value)} /><Button onClick={() => act(() => post(`/api/integrations/abdm/patients/${pid}/abha/request-otp`, { abha_address: addr }).then(setTxn))}>Verify ABHA</Button></div>
                : <div className="row"><span className="small muted">{txn.message}</span><input className="input" style={{ width: 120 }} value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="OTP" /><Button variant="primary" onClick={() => act(() => post(`/api/integrations/abdm/patients/${pid}/abha/verify`, { txn_id: txn.txn_id, otp }), 'ABHA linked (mock)').then(() => { setTxn(null); loadAbdm(); reload() })}>Link</Button></div>}
            </div>)}
          <div className="divider" />
          <div className="small"><b>Care contexts (HIP):</b> {abdm.care_contexts.length ? abdm.care_contexts.map((c) => `${c.reference} — ${c.display}`).join('; ') : 'none linked'}</div>
          <div className="row wrap mt-s">
            <Button size="sm" disabled={!abdm.abha_address} onClick={() => act(() => post(`/api/integrations/abdm/encounters/${record.encounter.id}/link-care-context`), 'Care context linked (mock)').then(loadAbdm)}>Link this episode</Button>
            <Button size="sm" disabled={!abdm.abha_address} onClick={() => act(() => post(`/api/integrations/abdm/patients/${pid}/consent-requests`, {}), 'Consent request raised; patient decides in their app').then(loadAbdm)}>Raise HIU consent request</Button>
          </div>
          <div className="form-section">Consent requests & artefacts</div>
          {abdm.requests.length === 0 ? <div className="muted small">None</div> : abdm.requests.map((r) => (
            <div key={r.id} className="row between" style={{ padding: '6px 0', borderBottom: '1px dashed var(--line-2)' }}>
              <div className="small"><b>{r.requester}</b> · {r.purpose} · <Badge tone={r.status === 'GRANTED' ? 'teal' : r.status === 'REQUESTED' ? 'amber' : 'coral'}>{r.status}</Badge>{r.artefact_id && <div className="tiny mono">{r.artefact_id}</div>}</div>
              <Button size="sm" onClick={() => act(() => post(`/api/integrations/abdm/consent-requests/${r.id}/transfer`)).then((x) => x && setTransfer(x))}>HIP data transfer</Button>
            </div>))}
          {transfer && <Notice tone="ok">Transferred {transfer.bundles.length} FHIR document bundle(s) under artefact {transfer.consent_artefact}. {transfer.encryption}.</Notice>}
        </Card>
      )}
    </div>
  )
}

function Escalate({ record, user, onClose, onDone }) {
  const toast = useToast()
  const to = user.role === 'nurse' ? 'resident' : 'consultant'
  const [reason, setReason] = useState('')
  const [urgent, setUrgent] = useState(true)
  return (
    <Modal title={`Escalate to ${to}`} onClose={onClose} footer={<><Button onClick={onClose}>Cancel</Button><Button variant="coral" disabled={reason.length < 5} onClick={async () => { try { await post(`/api/encounters/${record.encounter.id}/escalate`, { to_role: to, reason, urgent }); toast(`Escalated to ${to}`); onClose(); onDone() } catch (e) { toast(errText(e), 'error') } }}>Escalate</Button></>}>
      <Notice>Escalation creates a routed review task and a signed escalation record. Follow your local escalation policy, including direct verbal escalation where required.</Notice>
      <Field label="Reason (documented)"><textarea className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="What you are concerned about and what you have observed" /></Field>
      <label className="check mt-s"><input type="checkbox" checked={urgent} onChange={(e) => setUrgent(e.target.checked)} />Urgent routing</label>
    </Modal>
  )
}
