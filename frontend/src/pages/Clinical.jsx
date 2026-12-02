import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowRightLeft, ClipboardCheck, ClipboardList, FileClock, Home, PenLine, Search, Stethoscope, Users } from 'lucide-react'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { Badge, Button, Card, Drawer, Empty, Field, Loading, Notice, PageHead, Seg, Stat, errText, useLoad, useToast } from '../components/ui'
import PatientCard from '../components/PatientCard'
import QuickAssessment from '../components/QuickAssessment'
import { EmergencyAccess, TaskList } from '../components/PatientRecord'
import { DueBadge } from '../components/Intelligence'
import { TIER_LABEL, ago, fmtDT } from '../util'

const greet = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening' }

function useWorklist() { return useLoad(() => get('/api/worklist'), []) }

// ===================================================================== NURSE
export function NurseHome() {
  const { user } = useAuth()
  const wl = useWorklist()
  const tasks = useLoad(() => get('/api/tasks?scope=role'), [])
  const [filter, setFilter] = useState('ALL')
  const [assess, setAssess] = useState(null)
  const nav = useNavigate()
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items
  const shown = items.filter((p) => filter === 'ALL' || p.care_setting === filter)
  const overdue = items.filter((p) => p.overdue_minutes).length
  const openAssess = async (p) => setAssess(await get(`/api/encounters/${p.encounter_id}/record`))
  return (
    <div>
      <div className="hero mb">
        <div className="kicker">Recover Nurse · command centre</div>
        <h1>{greet()}, {user.display_name.split(' (')[0]}</h1>
        <p>Your postoperative patients ordered by what needs attention first. Ordering uses flag categories and overdue time — not a risk score.</p>
      </div>
      <div className="grid g4 mb">
        <Stat label="Patients in your care" value={items.length} icon={Users} sub={`${items.filter((p) => p.care_setting === 'PACU').length} PACU · ${items.filter((p) => p.care_setting === 'WARD').length} ward · ${items.filter((p) => p.care_setting === 'HOME').length} home`} />
        <Stat label="Observations overdue" value={overdue} tone={overdue ? 'alert' : 'ok'} icon={FileClock} sub="Absent data is never treated as normal" />
        <Stat label="With review prompts" value={items.filter((p) => p.priority_tier <= 2).length} tone={items.some((p) => p.priority_tier <= 2) ? 'alert' : ''} icon={AlertTriangle} sub="Explained on each record" />
        <Stat label="Open nursing tasks" value={tasks.data?.length ?? '…'} icon={ClipboardList} sub="Routed to the nursing role" />
      </div>
      <div className="grid g-side">
        <div>
          <div className="row between mb">
            <h2>Worklist</h2>
            <Seg options={[{ value: 'ALL', label: 'All' }, { value: 'PACU', label: 'PACU' }, { value: 'WARD', label: 'Ward' }, { value: 'HOME', label: 'Home' }]} value={filter} onChange={(x) => setFilter(x || 'ALL')} />
          </div>
          <div className="col">{shown.length === 0 ? <Empty>No patients</Empty> : shown.map((p) => <PatientCard key={p.encounter_id} p={p} onAssess={p.care_setting !== 'HOME' ? openAssess : null} />)}</div>
        </div>
        <div className="col">
          {tasks.data && <TaskList tasks={tasks.data} reload={() => { tasks.reload(); wl.reload() }} showPatient onOpen={(t) => nav(`/patients/${t.encounter_id}`)} />}
          <EmergencyAccess />
        </div>
      </div>
      {assess && <QuickAssessment record={assess} onClose={() => { setAssess(null); wl.reload(); tasks.reload() }} />}
    </div>
  )
}

export function HandoverBoard() {
  const wl = useWorklist()
  const toast = useToast()
  const [draft, setDraft] = useState(null)
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items.filter((p) => p.care_setting !== 'HOME')
  const open = async (p) => { try { setDraft({ p, ...(await post(`/api/encounters/${p.encounter_id}/handovers/draft?handover_type=SHIFT`)) }) } catch (e) { toast(errText(e), 'error') } }
  async function sign() {
    try {
      await post(`/api/encounters/${draft.p.encounter_id}/handovers`, { handover_type: 'SHIFT', situation: draft.situation, background: draft.background, assessment: draft.assessment, recommendation: draft.recommendation, sign: true })
      toast(`Shift handover signed for ${draft.p.mrn}`); setDraft(null)
    } catch (e) { toast(errText(e), 'error') }
  }
  return (
    <div>
      <PageHead kicker="Structured handover" title="Shift handover (SBAR)" sub="Generate a draft from documented facts for each patient, edit it with your clinical judgement, then sign. Drafts never include inferred diagnoses." />
      <Card pad={false}>
        <table className="t">
          <thead><tr><th>Patient</th><th>Setting</th><th>Next due</th><th>Attention</th><th /></tr></thead>
          <tbody>{items.map((p) => (
            <tr key={p.encounter_id}><td><b>{p.label}</b><div className="tiny muted">{p.mrn} · {p.procedure} · POD {p.pod}</div></td><td>{p.setting_label}{p.ward ? ` · ${p.ward}` : ''}</td>
              <td><DueBadge next={p.next_due_at} overdue={p.overdue_minutes} /></td><td><Badge tone={p.priority_tier <= 2 ? 'coral' : 'outline'}>{TIER_LABEL[p.priority_tier]}</Badge></td>
              <td><Button size="sm" variant="primary" icon={ArrowRightLeft} onClick={() => open(p)}>Prepare SBAR</Button></td></tr>))}</tbody>
        </table>
      </Card>
      {draft && <Drawer title={`SBAR · ${draft.p.label}`} sub={`${draft.p.mrn} · ${draft.p.procedure}`} onClose={() => setDraft(null)} footer={<><Button onClick={() => setDraft(null)}>Cancel</Button><Button variant="primary" icon={PenLine} onClick={sign}>Sign handover</Button></>}>
        <Notice tone="warn">Draft generated from documented facts only. Review and edit before signing.</Notice>
        {['situation', 'background', 'assessment', 'recommendation'].map((k) => <div key={k} className="mt-s"><Field label={k.toUpperCase()}><textarea className="input" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} style={{ minHeight: 90 }} /></Field></div>)}
      </Drawer>}
    </div>
  )
}

// ===================================================================== RESIDENT
export function ResidentHome() {
  const { user } = useAuth()
  const wl = useWorklist()
  const tasks = useLoad(() => get('/api/tasks?scope=role'), [])
  const nav = useNavigate()
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items
  const review = items.filter((p) => p.priority_tier <= 2)
  const functional = items.filter((p) => p.priority_tier === 4)
  return (
    <div>
      <div className="hero mb">
        <div className="kicker">Recover Resident · clinical review</div>
        <h1>{greet()}, {user.display_name.split(' (')[0]}</h1>
        <p>New and worsening findings, outstanding reviews and discharge work for your patients. The engine explains why each patient appears here; the assessment is yours.</p>
      </div>
      <div className="grid g4 mb">
        <Stat label="Awaiting your review" value={tasks.data?.filter((t) => ['clinical_review', 'escalation', 'post_discharge_review', 'functional_review'].includes(t.category)).length ?? '…'} icon={Stethoscope} tone="alert" />
        <Stat label="Physiological / symptom prompts" value={review.length} icon={AlertTriangle} />
        <Stat label="Functional recovery delays" value={functional.length} icon={Activity} />
        <Stat label="Patients" value={items.length} icon={Users} sub={`${items.filter((p) => p.care_setting === 'HOME').length} recovering at home`} />
      </div>
      <div className="grid g-side">
        <div className="col">
          <h2>Patients requiring clinical review</h2>
          {review.length === 0 ? <Empty>No physiological or symptom review prompts in your patients.</Empty> : review.map((p) => <PatientCard key={p.encounter_id} p={p} />)}
          <h2 className="mt">Functional recovery behind expectation</h2>
          {functional.length === 0 ? <Empty>None</Empty> : functional.map((p) => <PatientCard key={p.encounter_id} p={p} compact />)}
        </div>
        <div className="col">{tasks.data && <TaskList tasks={tasks.data} reload={() => { tasks.reload(); wl.reload() }} showPatient onOpen={(t) => nav(`/patients/${t.encounter_id}?tab=review`)} />}<EmergencyAccess /></div>
      </div>
    </div>
  )
}

export function MyPatients() {
  const wl = useWorklist()
  const [filter, setFilter] = useState('ALL')
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items.filter((p) => filter === 'ALL' || p.care_setting === filter)
  return (
    <div>
      <PageHead kicker="Patients" title="My patients" sub={wl.data.ordering}>
        <Seg options={[{ value: 'ALL', label: 'All' }, { value: 'PACU', label: 'PACU' }, { value: 'WARD', label: 'Ward' }, { value: 'HOME', label: 'Home' }]} value={filter} onChange={(x) => setFilter(x || 'ALL')} />
      </PageHead>
      <div className="grid g2">{items.map((p) => <PatientCard key={p.encounter_id} p={p} />)}</div>
    </div>
  )
}

export function DischargePlanning() {
  const wl = useWorklist()
  const nav = useNavigate()
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items.filter((p) => p.care_setting === 'WARD')
  return (
    <div>
      <PageHead kicker="Discharge planning" title="Ward patients — discharge readiness work" sub="Milestones and outstanding prompts help plan the discharge conversation. Discharge itself is always a clinician decision." />
      <Card pad={false}>
        <table className="t">
          <thead><tr><th>Patient</th><th>POD</th><th>Milestones</th><th>Open review prompts</th><th>Open tasks</th><th /></tr></thead>
          <tbody>{items.map((p) => (
            <tr key={p.encounter_id}><td><b>{p.label}</b><div className="tiny muted">{p.mrn} · {p.procedure}</div></td><td>{p.pod}</td>
              <td>{p.counts.milestones_achieved}/{p.counts.milestones_total}{p.counts.milestones_behind ? <Badge tone="violet">{p.counts.milestones_behind} behind</Badge> : null}</td>
              <td>{p.counts.review_prompts ? <Badge tone="coral">{p.counts.review_prompts}</Badge> : <span className="muted">0</span>}</td><td>{p.open_tasks}</td>
              <td><Button size="sm" icon={ClipboardCheck} onClick={() => nav(`/patients/${p.encounter_id}?tab=plan`)}>Discharge checklist</Button></td></tr>))}</tbody>
        </table>
      </Card>
    </div>
  )
}

// ===================================================================== CONSULTANT
export function ConsultantHome() {
  const { user } = useAuth()
  const wl = useWorklist()
  const tasks = useLoad(() => get('/api/tasks?scope=role'), [])
  const nav = useNavigate()
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items
  const t = tasks.data || []
  const pd = items.filter((p) => p.priority_tier === 1)
  const prompts = items.filter((p) => p.priority_tier === 2)
  const countersign = t.filter((x) => x.category === 'consultant_review')
  const discharges = t.filter((x) => x.category === 'discharge')
  const escal = t.filter((x) => ['escalation', 'post_discharge_review', 'clinical_review'].includes(x.category))
  return (
    <div>
      <div className="hero mb">
        <div className="kicker">Recover Clinician · consultant oversight</div>
        <h1>{greet()}, {user.display_name.split(' (')[0]}</h1>
        <p>Every patient under your care — from PACU to home — with explained trajectories, outstanding reviews and decisions awaiting you.</p>
      </div>
      <div className="grid g5 mb">
        <Stat label="Census" value={items.length} icon={Users} sub={`${items.filter((p) => p.care_setting === 'PACU').length} PACU · ${items.filter((p) => p.care_setting === 'WARD').length} ward · ${items.filter((p) => p.care_setting === 'HOME').length} home`} />
        <Stat label="Post-discharge concerns" value={pd.length} tone={pd.length ? 'alert' : 'ok'} icon={Home} />
        <Stat label="Escalations & reviews for you" value={escal.length} tone={escal.length ? 'alert' : ''} icon={Stethoscope} />
        <Stat label="Resident reviews to countersign" value={countersign.length} icon={PenLine} />
        <Stat label="Discharge decisions waiting" value={discharges.length} icon={ClipboardCheck} />
      </div>
      <div className="grid g-side">
        <div className="col">
          {pd.length > 0 && <><h2>Post-discharge concerns</h2>{pd.map((p) => <PatientCard key={p.encounter_id} p={p} />)}</>}
          <h2 className={pd.length ? 'mt' : ''}>Deteriorating or concerning trajectories</h2>
          {prompts.length === 0 ? <Empty>No physiological or symptom review prompts.</Empty> : prompts.map((p) => <PatientCard key={p.encounter_id} p={p} />)}
          <h2 className="mt">Incomplete milestones & documentation</h2>
          <div className="grid g2">{items.filter((p) => p.priority_tier >= 3 && p.priority_tier <= 5).map((p) => <PatientCard key={p.encounter_id} p={p} compact />)}</div>
        </div>
        <div className="col">
          {tasks.data && <TaskList tasks={t} reload={() => { tasks.reload(); wl.reload() }} showPatient onOpen={(x) => nav(`/patients/${x.encounter_id}?tab=${x.category === 'discharge' ? 'plan' : 'review'}`)} />}
        </div>
      </div>
    </div>
  )
}

export function Census() {
  const wl = useLoad(() => get('/api/worklist?include_closed=true'), [])
  const [q, setQ] = useState('')
  const [setting, setSetting] = useState('ALL')
  const nav = useNavigate()
  if (wl.loading && !wl.data) return <Loading />
  const items = wl.data.items.filter((p) => (setting === 'ALL' || p.care_setting === setting) &&
    (!q || `${p.label} ${p.mrn} ${p.procedure} ${p.specialty}`.toLowerCase().includes(q.toLowerCase())))
  return (
    <div>
      <PageHead kicker="Consultant census" title="All patients under your care" sub={wl.data.ordering}>
        <div className="row"><Search size={16} color="var(--muted)" /><input className="input" placeholder="Search name, ID, procedure" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 240 }} /></div>
        <Seg options={['ALL', 'PACU', 'WARD', 'HOME', 'CLOSED'].map((x) => ({ value: x, label: x === 'ALL' ? 'All' : x[0] + x.slice(1).toLowerCase() }))} value={setting} onChange={(x) => setSetting(x || 'ALL')} />
      </PageHead>
      <Card pad={false}>
        <div style={{ overflowX: 'auto' }}>
          <table className="t">
            <thead><tr><th>Patient</th><th>Procedure / pathway</th><th>Setting</th><th>POD</th><th>Next assessment</th><th>Attention (category)</th><th>Milestones</th><th>Tasks</th></tr></thead>
            <tbody>{items.map((p) => (
              <tr key={p.encounter_id} className="click" onClick={() => nav(`/patients/${p.encounter_id}`)}>
                <td><b>{p.label}</b><div className="tiny muted">{p.mrn} · {p.age} y{p.paediatric ? ' · paediatric' : ''}</div></td>
                <td>{p.procedure}<div className="tiny muted">{p.specialty} · {p.pathway_code}</div></td>
                <td>{p.setting_label}{p.ward && p.care_setting !== 'HOME' ? <div className="tiny muted">{p.ward}</div> : null}</td><td>{p.pod}</td>
                <td>{p.status === 'active' ? <DueBadge next={p.next_due_at} overdue={p.overdue_minutes} /> : '—'}</td>
                <td><Badge tone={p.priority_tier <= 2 ? 'coral' : p.priority_tier === 3 ? 'amber' : p.priority_tier === 4 ? 'violet' : 'outline'}>{TIER_LABEL[p.priority_tier]}</Badge><div className="tiny muted">{p.flag_titles.slice(0, 2).join(' · ')}</div></td>
                <td>{p.counts.milestones_achieved}/{p.counts.milestones_total}</td><td>{p.open_tasks}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </Card>
      <div className="mt" style={{ maxWidth: 640 }}><EmergencyAccess /></div>
    </div>
  )
}

export function TasksPage() {
  const { user } = useAuth()
  const [scope, setScope] = useState('role')
  const [status, setStatus] = useState('open')
  const tasks = useLoad(() => get(`/api/tasks?scope=${scope}&status=${status}`), [scope, status])
  const nav = useNavigate()
  return (
    <div>
      <PageHead kicker="Work queue" title={user.role === 'consultant' ? 'Clinical review queue' : 'Tasks'} sub="Tasks are routed automatically by the engine (with idempotent keys) or created by colleagues through escalation.">
        <Seg options={[{ value: 'role', label: `For ${user.role}s` }, { value: 'mine', label: 'Assigned to me' }, { value: 'all', label: 'All my patients' }]} value={scope} onChange={(x) => x && setScope(x)} />
        <Seg options={[{ value: 'open', label: 'Open' }, { value: 'done', label: 'Completed' }, { value: 'all', label: 'All' }]} value={status} onChange={(x) => x && setStatus(x)} />
      </PageHead>
      {tasks.loading && !tasks.data ? <Loading /> : <TaskList tasks={tasks.data || []} reload={tasks.reload} showPatient onOpen={(t) => nav(`/patients/${t.encounter_id}`)} />}
    </div>
  )
}
