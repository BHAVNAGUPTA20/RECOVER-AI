import { useState } from 'react'
import { Activity, AlertOctagon, BarChart3, Building2, CheckCircle2, ClipboardList, FileClock, Hourglass, KeyRound, ShieldAlert, ShieldCheck, UserPlus, Users } from 'lucide-react'
import { Bar as RBar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { get, post, put } from '../api'
import { useAuth } from '../auth'
import { Badge, Bar, Button, Card, Empty, Field, Loading, Modal, Notice, PageHead, Seg, Stat, Tabs, errText, useLoad, useToast } from '../components/ui'
import { fmtDT } from '../util'

export function OpsDashboard() {
  const [dept, setDept] = useState('')
  const d = useLoad(() => get(`/api/admin/analytics/operational${dept ? `?department_id=${dept}` : ''}`), [dept])
  if (d.loading && !d.data) return <Loading />
  const o = d.data
  const census = [{ k: 'PACU', n: o.census.PACU }, { k: 'Ward', n: o.census.WARD }, { k: 'Home', n: o.census.HOME }, { k: 'Discharged (30 d)', n: o.census.discharged_last_30_days }]
  return (
    <div>
      <PageHead kicker="Hospital operations" title="Postoperative recovery service — operational view" sub="Aggregate counts only. No clinical notes or patient identifiers are shown to administrators.">
        <select className="input" style={{ width: 280 }} value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Department"><option value="">Whole hospital</option>{o.departments.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
      </PageHead>
      <div className="grid g5 mb">
        <Stat label="Active postoperative patients" value={o.census.total_active} icon={Users} />
        <Stat label="Overdue assessments (now)" value={o.assessments.patients_overdue_now} tone={o.assessments.patients_overdue_now ? 'alert' : 'ok'} icon={Hourglass} sub={`${o.assessments.pending_tasks} pending assessment tasks`} />
        <Stat label="Awaiting clinical review" value={o.clinical_review.awaiting_review} icon={ClipboardList} sub={`${o.clinical_review.urgent_awaiting} with urgent routing`} />
        <Stat label="Median prompt → review" value={o.clinical_review.median_minutes_prompt_to_review != null ? `${o.clinical_review.median_minutes_prompt_to_review} min` : '—'} icon={Activity} sub={`n = ${o.clinical_review.n_reviewed} reviewed`} />
        <Stat label="Median overdue → assessed" value={o.assessments.median_minutes_overdue_task_to_completion != null ? `${o.assessments.median_minutes_overdue_task_to_completion} min` : '—'} icon={FileClock} sub={`n = ${o.assessments.n_completed}`} />
      </div>
      <div className="grid g3 mb">
        <Card title="Census by care setting" icon={BarChart3}>
          <ResponsiveContainer width="100%" height={200}><BarChart data={census} margin={{ left: -20 }}><CartesianGrid stroke="#F0ECE2" vertical={false} /><XAxis dataKey="k" tick={{ fontSize: 11 }} interval={0} /><YAxis allowDecimals={false} tick={{ fontSize: 11 }} /><Tooltip /><RBar dataKey="n" fill="#0E9C91" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer>
        </Card>
        <Card title="Recovery milestones (due so far)" icon={CheckCircle2}>
          <div className="value" style={{ fontFamily: 'var(--display)', fontSize: 30, fontWeight: 800 }}>{o.milestones.pct ?? '—'}%</div>
          <Bar pct={o.milestones.pct} /><div className="small muted mt-s">{o.milestones.numerator} of {o.milestones.denominator} milestones due by today are achieved · {o.milestones.patients_with_any_behind} patients with any behind</div>
          <div className="divider" />
          <div className="small"><b>{o.home_followup.label}:</b> {o.home_followup.numerator}/{o.home_followup.denominator} ({o.home_followup.pct ?? '—'}%)</div>
        </Card>
        <Card title="Discharge workflow" icon={ClipboardList}>
          {Object.entries(o.discharge_workflow).map(([k, n]) => <div key={k} className="row between" style={{ padding: '6px 0' }}><span className="small">{k.replaceAll('_', ' ')}</span><b>{n}</b></div>)}
        </Card>
      </div>
      <Card title="Wards — workload and staffing" icon={Building2} pad={false}>
        <table className="t"><thead><tr><th>Ward</th><th>Setting</th><th>Beds</th><th>Patients</th><th>Overdue</th><th>Awaiting review</th><th>Nurses assigned</th><th>Patients / assigned nurse</th></tr></thead>
          <tbody>{o.wards.map((w) => <tr key={w.ward}><td><b>{w.ward}</b></td><td>{w.setting}</td><td>{w.beds}</td><td>{w.patients}</td><td>{w.overdue ? <Badge tone="amber">{w.overdue}</Badge> : 0}</td><td>{w.awaiting_review}</td><td>{w.nurses_assigned}</td><td>{w.patients_per_assigned_nurse ?? '—'}</td></tr>)}</tbody></table>
      </Card>
      <div className="mt small muted">{o.notes.join(' ')} No savings or outcome improvements are claimed; measure before and after deployment against a prespecified baseline.</div>
    </div>
  )
}

export function OrgPage() {
  const toast = useToast()
  const org = useLoad(() => get('/api/admin/organisation'), [])
  const [dep, setDep] = useState({ name: '', specialty: '' })
  const [ward, setWard] = useState({ name: '', care_setting: 'WARD', beds: 12, department_id: '' })
  const [hfr, setHfr] = useState('')
  const act = async (fn, msg) => { try { const r = await fn(); toast(msg + (r?.hfr ? ` — ${r.hfr.message}` : '')); org.reload() } catch (e) { toast(errText(e), 'error') } }
  if (org.loading && !org.data) return <Loading />
  const o = org.data
  return (
    <div>
      <PageHead kicker="Organisation" title={o.tenant.name} sub={`${o.tenant.facility_type} · ${o.tenant.city || ''} ${o.tenant.state || ''} · tenant ${o.tenant.code} · ${o.tenant.data_origin} data`} />
      <div className="grid g2">
        <Card title={`Departments (${o.departments.length})`} icon={Building2}>
          {o.departments.map((d) => <div key={d.id} className="row between" style={{ padding: '6px 0', borderBottom: '1px dashed var(--line-2)' }}><b className="small">{d.name}</b><span className="tiny muted">{d.specialty}</span></div>)}
          <div className="row mt"><input className="input" placeholder="Department name" value={dep.name} onChange={(e) => setDep({ ...dep, name: e.target.value })} /><input className="input" placeholder="Specialty" value={dep.specialty} onChange={(e) => setDep({ ...dep, specialty: e.target.value })} />
            <Button variant="primary" onClick={() => act(() => post('/api/admin/departments', dep).then(() => setDep({ name: '', specialty: '' })), 'Department created')} disabled={dep.name.length < 2 || dep.specialty.length < 2}>Add</Button></div>
        </Card>
        <Card title={`Wards & units (${o.wards.length})`} icon={Building2}>
          {o.wards.map((w) => <div key={w.id} className="row between" style={{ padding: '6px 0', borderBottom: '1px dashed var(--line-2)' }}><b className="small">{w.name}</b><span className="tiny muted">{w.care_setting} · {w.beds} beds</span></div>)}
          <div className="grid g2 mt">
            <input className="input" placeholder="Ward name" value={ward.name} onChange={(e) => setWard({ ...ward, name: e.target.value })} />
            <select className="input" value={ward.care_setting} onChange={(e) => setWard({ ...ward, care_setting: e.target.value })}>{['PACU', 'WARD', 'DAYCARE'].map((x) => <option key={x}>{x}</option>)}</select>
            <input className="input" type="number" value={ward.beds} onChange={(e) => setWard({ ...ward, beds: Number(e.target.value) })} />
            <select className="input" value={ward.department_id} onChange={(e) => setWard({ ...ward, department_id: e.target.value })}><option value="">No department</option>{o.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
          </div>
          <Button className="mt-s" variant="primary" disabled={ward.name.length < 2} onClick={() => act(() => post('/api/admin/wards', { ...ward, department_id: ward.department_id || null }), 'Ward created')}>Add ward</Button>
        </Card>
        <Card title="Patient-facing escalation contacts" icon={ShieldAlert}>
          <Notice>These numbers are shown to patients and caregivers with every home report. Configure them through local governance.</Notice>
          {o.tenant.escalation_contacts.map((c) => <div key={c.label} className="row between mt-s"><span className="small"><b>{c.label}</b> · {c.hours}</span><span className="small">{c.phone}{c.emergency ? ' (emergency)' : ''}</span></div>)}
        </Card>
        <Card title="Health Facility Registry (HFR)" icon={CheckCircle2}>
          <div className="small">Current: {o.tenant.hfr_id || 'not linked'} · <Badge>{o.tenant.hfr_status}</Badge></div>
          <div className="row mt"><input className="input" placeholder="DEMO-HFR-… (mock)" value={hfr} onChange={(e) => setHfr(e.target.value)} /><Button onClick={() => act(() => put('/api/admin/organisation', { hfr_id: hfr }), 'HFR')}>Verify (mock)</Button></div>
          <div className="small muted mt-s">Retention policy: {Object.entries(o.tenant.retention_policy).map(([k, x]) => `${k.replaceAll('_', ' ')}: ${x}`).join(' · ')}</div>
        </Card>
      </div>
    </div>
  )
}

export function UsersPage({ tenantId }) {
  const toast = useToast()
  const q = tenantId ? `?tenant_id=${tenantId}` : ''
  const users = useLoad(() => get(`/api/admin/users${q}`), [tenantId])
  const wards = useLoad(() => (tenantId ? Promise.resolve([]) : get('/api/wards')), [tenantId])
  const [show, setShow] = useState(false)
  const [nu, setNu] = useState({ username: '', display_name: '', role: 'nurse', temporary_password: '', ward_ids: [], governance_lead: false, hpr_id: '' })
  const act = async (fn, msg) => { try { const r = await fn(); toast(r?.message || msg); users.reload() } catch (e) { toast(errText(e), 'error') } }
  if (users.loading && !users.data) return <Loading />
  return (
    <div>
      <PageHead kicker="Identity & access" title="Users and roles" sub="Least-privilege roles enforced on the server. Deactivation revokes all sessions immediately; every change is audited.">
        <Button variant="primary" icon={UserPlus} onClick={() => setShow(true)}>Provision user</Button>
      </PageHead>
      <Card pad={false}>
        <table className="t"><thead><tr><th>User</th><th>Role</th><th>Wards</th><th>HPR</th><th>Last login</th><th>Status</th><th /></tr></thead>
          <tbody>{users.data.map((u) => (
            <tr key={u.id}><td><b>{u.display_name}</b><div className="tiny muted mono">{u.username}</div></td><td>{u.role_label}{u.governance_lead && <div><Badge tone="teal">Governance lead</Badge></div>}</td>
              <td className="small">{u.wards.join(', ') || '—'}</td><td className="small">{u.hpr_id ? `${u.hpr_id} (${u.hpr_status})` : '—'}</td><td className="small">{fmtDT(u.last_login_at)}</td>
              <td>{u.is_active ? <Badge tone="teal">Active</Badge> : <Badge tone="coral">Deactivated</Badge>}{u.must_change_password && <div className="tiny muted">must change password</div>}</td>
              <td><div className="row">{u.is_active ? <Button size="sm" onClick={() => act(() => post(`/api/admin/users/${u.id}/deactivate`), 'User deactivated')}>Deactivate</Button> : <Button size="sm" onClick={() => act(() => post(`/api/admin/users/${u.id}/reactivate`), 'Reactivated')}>Reactivate</Button>}
                <Button size="sm" icon={KeyRound} onClick={() => act(() => post(`/api/admin/users/${u.id}/reset-password`), 'Reset issued')}>Reset</Button></div></td></tr>))}</tbody></table>
      </Card>
      {show && <Modal title="Provision user" onClose={() => setShow(false)} footer={<><Button onClick={() => setShow(false)}>Cancel</Button><Button variant="primary" onClick={async () => { try { await post('/api/admin/users', { ...nu, hpr_id: nu.hpr_id || null, tenant_id: tenantId || null }); toast('User created — must change password at first login'); setShow(false); users.reload() } catch (e) { toast(errText(e), 'error') } }}>Create</Button></>}>
        <div className="grid g2">
          <Field label="Username"><input className="input" value={nu.username} onChange={(e) => setNu({ ...nu, username: e.target.value.toLowerCase() })} /></Field>
          <Field label="Display name"><input className="input" value={nu.display_name} onChange={(e) => setNu({ ...nu, display_name: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })}>{['nurse', 'resident', 'consultant', 'caregiver', 'hospital_admin', 'quality_officer'].map((r) => <option key={r}>{r}</option>)}</select></Field>
          <Field label="Temporary password" hint="10+ chars, upper, lower, digit, symbol"><input className="input" type="password" value={nu.temporary_password} onChange={(e) => setNu({ ...nu, temporary_password: e.target.value })} /></Field>
          <Field label="HPR ID (optional, mock)"><input className="input" value={nu.hpr_id} onChange={(e) => setNu({ ...nu, hpr_id: e.target.value })} placeholder="DEMO-HPR-…" /></Field>
          {nu.role === 'consultant' && <label className="check" style={{ alignSelf: 'end' }}><input type="checkbox" checked={nu.governance_lead} onChange={(e) => setNu({ ...nu, governance_lead: e.target.checked })} />Clinical governance lead</label>}
        </div>
        {(wards.data || []).length > 0 && <><div className="form-section">Ward assignments</div><div className="row wrap">{wards.data.map((w) => <label key={w.id} className={`check ${nu.ward_ids.includes(w.id) ? 'on good' : ''}`}><input type="checkbox" checked={nu.ward_ids.includes(w.id)} onChange={(e) => setNu({ ...nu, ward_ids: e.target.checked ? [...nu.ward_ids, w.id] : nu.ward_ids.filter((x) => x !== w.id) })} />{w.name}</label>)}</div></>}
      </Modal>}
    </div>
  )
}

export function PrivacyDesk() {
  const toast = useToast()
  const [tab, setTab] = useState('rights')
  const rights = useLoad(() => get('/api/admin/rights-requests'), [])
  const breaches = useLoad(() => get('/api/admin/breaches'), [])
  const bg = useLoad(() => get('/api/admin/break-glass'), [])
  const guardians = useLoad(() => get('/api/admin/guardian-verifications'), [])
  const [resp, setResp] = useState({})
  const [nb, setNb] = useState(null)
  const act = async (fn, msg, r) => { try { await fn(); toast(msg); r.reload() } catch (e) { toast(errText(e), 'error') } }
  return (
    <div>
      <PageHead kicker="DPDP privacy desk" title="Data protection operations" sub="Supports obligations under the DPDP Act 2023 and DPDP Rules 2025 (phased commencement). Implementing these workflows does not by itself establish legal compliance; institutional legal review is required." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'rights', label: 'Data-principal requests', icon: ShieldCheck, count: rights.data?.filter((r) => !['completed', 'rejected'].includes(r.status)).length },
        { id: 'breach', label: 'Breach response', icon: AlertOctagon }, { id: 'bg', label: 'Break-glass review', icon: ShieldAlert, count: bg.data?.filter((x) => !x.review_outcome).length }, { id: 'guardian', label: 'Guardian verification', icon: Users }]} />
      {tab === 'rights' && (rights.data ? <Card pad={false}>{rights.data.length === 0 ? <Empty>No requests</Empty> : rights.data.map((r) => (
        <div key={r.id} className="list-item"><div className="grow"><div className="row wrap"><Badge tone="blue">{r.type}</Badge><Badge tone={r.status === 'completed' ? 'teal' : 'amber'}>{r.status}</Badge>{r.overdue && <Badge tone="coral">past target date</Badge>}<span className="tiny muted">{r.patient_mrn} · received {fmtDT(r.created_at)} · target {fmtDT(r.due_by)}</span></div>
          <div className="small mt-s">{r.details}</div>{r.response && <div className="why">{r.response}</div>}
          {!['completed', 'rejected'].includes(r.status) && <div className="row mt-s"><input className="input" placeholder="Response to data principal" value={resp[r.id] || ''} onChange={(e) => setResp({ ...resp, [r.id]: e.target.value })} />
            <Button size="sm" onClick={() => act(() => post(`/api/admin/rights-requests/${r.id}`, { status: 'in_review', response: resp[r.id] || 'Under review' }), 'Updated', rights)}>In review</Button>
            <Button size="sm" variant="primary" disabled={(resp[r.id] || '').length < 5} onClick={() => act(() => post(`/api/admin/rights-requests/${r.id}`, { status: 'completed', response: resp[r.id] }), 'Completed', rights)}>Complete</Button></div>}
        </div></div>))}</Card> : <Loading />)}
      {tab === 'breach' && breaches.data && <div className="col">
        <Notice tone="warn">Under the DPDP Rules 2025 (operative from 13 May 2027), affected principals must be informed without delay and the Data Protection Board must receive an intimation without delay and a detailed report within 72 hours of becoming aware. Confirm current obligations with legal counsel.</Notice>
        <div><Button variant="coral" icon={AlertOctagon} onClick={() => setNb({ title: '', description: '', discovered_at: new Date().toISOString().slice(0, 16), affected_estimate: '' })}>Record incident</Button></div>
        {breaches.data.map((b) => (
          <Card key={b.id} title={b.title} icon={AlertOctagon} actions={<><Badge tone={b.status === 'closed' ? 'teal' : 'coral'}>{b.status}</Badge><Badge tone="amber">severity: {b.severity}</Badge></>}>
            <div className="small">{b.description}</div>
            <div className="grid g4 mt">
              <div><div className="tiny muted">Discovered</div><b className="small">{fmtDT(b.discovered_at)}</b></div>
              <div><div className="tiny muted">72 h detailed-report deadline</div><b className="small" style={{ color: b.hours_remaining < 24 && !b.board_report_at ? 'var(--coral-600)' : undefined }}>{fmtDT(b.detailed_report_deadline)} ({b.hours_remaining} h)</b></div>
              <div><div className="tiny muted">Board intimated / report</div><b className="small">{fmtDT(b.board_intimated_at)} / {fmtDT(b.board_report_at)}</b></div>
              <div><div className="tiny muted">Principals notified</div><b className="small">{fmtDT(b.principals_notified_at)}</b></div>
            </div>
            <div className="timeline mt">{b.timeline.map((t, i) => <div key={i} className="tl-item"><div className="when">{fmtDT(t.at)} · {t.by}</div><div className="small"><b>{t.event}</b> {t.note}</div></div>)}</div>
            {b.status !== 'closed' && <div className="row wrap">{[['assess', 'Assess'], ['contain', 'Contain'], ['intimate_board', 'Intimate Board'], ['notify_principals', 'Notify principals'], ['board_report', 'Detailed report filed'], ['close', 'Close']].map(([s, l]) =>
              <Button key={s} size="sm" onClick={() => { const note = window.prompt(`${l}: note`); if (note) act(() => post(`/api/admin/breaches/${b.id}/step`, { step: s, note, severity: s === 'assess' ? 'medium' : undefined }), l, breaches) }}>{l}</Button>)}</div>}
          </Card>))}
      </div>}
      {tab === 'bg' && bg.data && <Card pad={false}>{bg.data.map((g) => (
        <div key={g.id} className="list-item"><div className="grow"><div className="row wrap"><b className="small">{g.user}</b><Badge>{g.role}</Badge><span className="tiny muted">patient {g.patient_mrn} · {fmtDT(g.granted_at)} → {fmtDT(g.expires_at)}</span>{g.review_outcome ? <Badge tone={g.review_outcome === 'appropriate' ? 'teal' : 'coral'}>{g.review_outcome}</Badge> : <Badge tone="amber">awaiting review</Badge>}</div>
          <div className="why">Justification: {g.justification}</div>{g.review_note && <div className="small muted">Review: {g.review_note}</div>}</div>
          {!g.review_outcome && <div className="col"><Button size="sm" onClick={() => act(() => post(`/api/admin/break-glass/${g.id}/review`, { outcome: 'appropriate', note: 'Justification consistent with clinical need' }), 'Reviewed', bg)}>Appropriate</Button><Button size="sm" variant="coral" onClick={() => act(() => post(`/api/admin/break-glass/${g.id}/review`, { outcome: 'needs_follow_up', note: 'Referred for follow-up' }), 'Flagged', bg)}>Follow up</Button></div>}
        </div>))}</Card>}
      {tab === 'guardian' && guardians.data && <Card pad={false}>{guardians.data.map((g) => (
        <div key={g.id} className="list-item"><div className="grow"><b className="small">{g.guardian}</b> — {g.relationship} of {g.patient_mrn}<div className="tiny muted">{g.verification_method || 'Not verified'} {g.verified_at ? `· ${fmtDT(g.verified_at)}` : ''}</div></div>
          {g.verification_status === 'verified' ? <Badge tone="teal">verified</Badge> : <Button size="sm" onClick={() => act(() => post(`/api/admin/guardian-verifications/${g.id}/verify`, { method: 'Documents verified at desk (demo)' }), 'Verified', guardians)}>Verify</Button>}</div>))}</Card>}
      {nb && <Modal title="Record personal-data breach" onClose={() => setNb(null)} footer={<><Button onClick={() => setNb(null)}>Cancel</Button><Button variant="coral" onClick={() => act(() => post('/api/admin/breaches', { ...nb, affected_estimate: nb.affected_estimate ? Number(nb.affected_estimate) : null }), 'Incident recorded — 72-hour clock started', breaches).then(() => setNb(null))}>Record</Button></>}>
        <Field label="Title"><input className="input" value={nb.title} onChange={(e) => setNb({ ...nb, title: e.target.value })} /></Field>
        <div className="mt-s"><Field label="Description"><textarea className="input" value={nb.description} onChange={(e) => setNb({ ...nb, description: e.target.value })} /></Field></div>
        <div className="grid g2 mt-s"><Field label="Discovered at"><input className="input" type="datetime-local" value={nb.discovered_at} onChange={(e) => setNb({ ...nb, discovered_at: e.target.value })} /></Field><Field label="Estimated affected principals"><input className="input" value={nb.affected_estimate} onChange={(e) => setNb({ ...nb, affected_estimate: e.target.value })} /></Field></div>
      </Modal>}
    </div>
  )
}

export function AuditPage() {
  const [filter, setFilter] = useState('')
  const rows = useLoad(() => get(`/api/admin/audit?limit=300${filter ? `&action=${filter}` : ''}`), [filter])
  const verify = useLoad(() => get('/api/admin/audit/verify'), [])
  return (
    <div>
      <PageHead kicker="Accountability" title="Audit trail" sub="Append-only and hash-chained. No role can edit or delete audit records; viewing the trail is itself audited.">
        <Seg options={[{ value: '', label: 'All' }, { value: 'auth', label: 'Sign-in' }, { value: 'patient', label: 'Record access' }, { value: 'observation', label: 'Observations' }, { value: 'note', label: 'Notes & sign-off' }, { value: 'consent', label: 'Consent' }, { value: 'abdm', label: 'ABDM' }, { value: 'fhir', label: 'FHIR' }, { value: 'data.export', label: 'Exports' }, { value: 'permission', label: 'Denials' }, { value: 'user', label: 'Users' }]} value={filter} onChange={(x) => setFilter(x || '')} />
      </PageHead>
      {verify.data && <div className="mb"><Notice tone={verify.data.valid ? 'ok' : 'danger'}>Hash-chain verification: {verify.data.valid ? 'intact' : `BROKEN at record ${verify.data.first_invalid_id}`} · {verify.data.records_checked} records checked.</Notice></div>}
      <Card pad={false}>{rows.loading && !rows.data ? <Loading /> : (
        <div style={{ overflowX: 'auto', maxHeight: 640 }}><table className="t"><thead><tr><th>#</th><th>Time</th><th>Actor</th><th>Action</th><th>Resource</th><th>Outcome</th><th>Detail</th><th>Hash</th></tr></thead>
          <tbody>{rows.data.map((a) => <tr key={a.id}><td className="mono">{a.id}</td><td className="small">{fmtDT(a.at)}</td><td className="small">{a.actor || 'system'}<div className="tiny muted">{a.role}</div></td><td className="mono">{a.action}</td><td className="tiny">{a.resource_type} {a.resource_id?.slice(0, 10)}</td>
            <td>{a.outcome === 'success' ? <Badge tone="teal">success</Badge> : <Badge tone="coral">{a.outcome}</Badge>}</td><td className="tiny mono" style={{ maxWidth: 320, wordBreak: 'break-word' }}>{JSON.stringify(a.detail).slice(0, 160)}</td><td className="mono tiny">{a.hash}</td></tr>)}</tbody></table></div>)}
      </Card>
    </div>
  )
}
