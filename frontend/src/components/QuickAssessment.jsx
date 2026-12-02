import { useState } from 'react'
import { ClipboardPlus } from 'lucide-react'
import { Button, Drawer, Field, Notice, Seg, errText, useToast } from './ui'
import { post } from '../api'
import { MOBILITY, INTAKE, PONV } from '../util'
import { FlagCard } from './Intelligence'

const num = (s) => (s === '' || s === null || s === undefined ? null : Number(s))
const VITALS = [['hr', 'Heart rate', 'bpm'], ['sbp', 'Systolic BP', 'mmHg'], ['dbp', 'Diastolic BP', 'mmHg'], ['spo2', 'SpO₂', '%'], ['rr', 'Resp. rate', '/min'], ['temp', 'Temperature', '°C']]
const SYMPTOMS = [['breathless', 'Breathlessness'], ['bleeding', 'Bleeding'], ['confusion', 'New confusion'], ['chest_pain', 'Chest pain'], ['calf_pain', 'Calf pain / swelling']]

export default function QuickAssessment({ record, onClose, onSaved }) {
  const toast = useToast()
  const tools = record.pathway.pain_tools || ['NRS']
  const [f, setF] = useState({ pain_tool: tools[0] })
  const [ms, setMs] = useState([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const set = (k, val) => setF((x) => ({ ...x, [k]: val }))
  const pending = record.engine.milestones.filter((m) => m.status !== 'achieved' && m.status !== 'not_applicable')
  const missingRequired = (record.pathway.required_observations || []).filter((k) => VITALS.find((x) => x[0] === k) && (f[k] === undefined || f[k] === ''))
  async function save() {
    setBusy(true)
    try {
      const body = { ...f }
      for (const [k] of VITALS) body[k] = num(f[k])
      for (const k of ['intake_ml', 'urine_output_ml', 'drain_output_ml']) body[k] = num(f[k])
      body.pain_score = f.pain_score ?? null
      body.milestones_achieved = ms
      const out = await post(`/api/encounters/${record.encounter.id}/observations`, body)
      setResult(out)
      toast(`Assessment saved${out.tasks_created.length ? ` · ${out.tasks_created.length} task(s) routed` : ''}`)
      onSaved?.()
    } catch (e) { toast(errText(e), 'error') } finally { setBusy(false) }
  }
  if (result) {
    return (
      <Drawer title="Assessment saved" sub={`${record.patient.mrn} · ${record.encounter.procedure}`} onClose={onClose} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
        <Notice tone="ok">Saved at {new Date().toLocaleTimeString()}. The Recover Intelligence Engine re-evaluated the record.</Notice>
        <div className="form-section">Review prompts after this assessment ({result.review_prompts.length})</div>
        {result.review_prompts.length === 0 ? <Notice>No configured review prompt is present. This does not establish that the patient is safe — continue clinical observation per the care plan.</Notice>
          : <div className="col">{result.review_prompts.map((x) => <FlagCard key={x.id} f={x} />)}</div>}
        {result.tasks_created.length > 0 && <><div className="form-section">Work routed</div>{result.tasks_created.map((t) => <div key={t.id} className="small">• {t.title} → {t.target_role}{t.assigned_name ? ` (${t.assigned_name})` : ''}</div>)}</>}
      </Drawer>
    )
  }
  return (
    <Drawer title="Quick assessment" sub={`${record.patient.mrn} · ${record.patient.label} · ${record.encounter.setting_label}`} onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" icon={ClipboardPlus} busy={busy} onClick={save}>Save assessment</Button></>}>
      {record.patient.paediatric && <Notice tone="warn">Paediatric patient: use the age-appropriate pain tool. Adult thresholds are not applied.</Notice>}
      <div className="form-section">Physiological observations</div>
      <div className="grid g3">
        {VITALS.map(([k, label, unit]) => (
          <Field key={k} label={`${label} (${unit})`}><input className="input" inputMode="decimal" value={f[k] ?? ''} onChange={(e) => set(k, e.target.value)} aria-label={label} name={k} /></Field>
        ))}
      </div>
      <label className="check mt-s"><input type="checkbox" checked={!!f.o2_therapy} onChange={(e) => set('o2_therapy', e.target.checked)} />Receiving supplemental oxygen</label>
      {missingRequired.length > 0 && <div className="tiny muted mt-s">Pathway-required values not yet entered: {missingRequired.join(', ')}. Missing values are recorded as missing — never assumed normal.</div>}
      <div className="form-section">Pain</div>
      <div className="row wrap"><Seg options={tools} value={f.pain_tool} onChange={(t) => set('pain_tool', t || tools[0])} /><span className="muted small">Score 0–10</span></div>
      <div className="pain-scale mt-s" style={{ maxWidth: 520 }}>
        {[...Array(11).keys()].map((n) => <button type="button" key={n} className={f.pain_score === n ? 'on' : ''} style={f.pain_score === n ? { background: n >= 7 ? '#C2502F' : n >= 4 ? '#E0A63B' : '#0E9C91' } : undefined} onClick={() => set('pain_score', f.pain_score === n ? null : n)}>{n}</button>)}
      </div>
      <label className={`check mt-s ${f.pain_interferes_mobility ? 'on' : ''}`}><input type="checkbox" checked={!!f.pain_interferes_mobility} onChange={(e) => set('pain_interferes_mobility', e.target.checked)} />Pain limiting mobilisation / physiotherapy</label>
      <div className="form-section">Nausea & vomiting · Mobility · Oral intake</div>
      <div className="col">
        <div className="row wrap"><span className="small" style={{ width: 90 }}>PONV</span><Seg options={PONV.map((l, i) => ({ value: i, label: l }))} value={f.ponv} onChange={(x) => set('ponv', x)} /></div>
        <div className="row wrap"><span className="small" style={{ width: 90 }}>Mobility</span><Seg options={MOBILITY.map((l, i) => ({ value: i, label: l }))} value={f.mobility_level} onChange={(x) => set('mobility_level', x)} /></div>
        <div className="row wrap"><span className="small" style={{ width: 90 }}>Oral intake</span><Seg options={INTAKE.map((l, i) => ({ value: i, label: l }))} value={f.oral_intake} onChange={(x) => set('oral_intake', x)} /></div>
      </div>
      <div className="form-section">Wound & bleeding</div>
      <Seg options={[{ value: 'clean', label: 'Clean / dry' }, { value: 'ooze', label: 'Ooze' }, { value: 'discharge', label: 'Discharge' }, { value: 'bleeding', label: 'Bleeding' }, { value: 'not_assessed', label: 'Not assessed' }]} value={f.wound_status} onChange={(x) => set('wound_status', x)} />
      <div className="form-section">Symptoms present now</div>
      <div className="row wrap">{SYMPTOMS.map(([k, l]) => <label key={k} className={`check ${f[k] ? 'on' : ''}`}><input type="checkbox" checked={!!f[k]} onChange={(e) => set(k, e.target.checked)} />{l}</label>)}</div>
      <div className="form-section">Intake / output (where applicable)</div>
      <div className="grid g3">
        <Field label="Oral/IV intake since last (mL)"><input className="input" value={f.intake_ml ?? ''} onChange={(e) => set('intake_ml', e.target.value)} /></Field>
        <Field label="Urine output (mL)"><input className="input" value={f.urine_output_ml ?? ''} onChange={(e) => set('urine_output_ml', e.target.value)} /></Field>
        <Field label="Drain output (mL)"><input className="input" value={f.drain_output_ml ?? ''} onChange={(e) => set('drain_output_ml', e.target.value)} /></Field>
      </div>
      {pending.length > 0 && <>
        <div className="form-section">Recovery milestones achieved now</div>
        <div className="row wrap">{pending.map((m) => <label key={m.code} className={`check ${ms.includes(m.code) ? 'on good' : ''}`}><input type="checkbox" checked={ms.includes(m.code)} onChange={(e) => setMs((x) => e.target.checked ? [...x, m.code] : x.filter((c) => c !== m.code))} />{m.label}</label>)}</div>
      </>}
      <div className="form-section">Nursing note</div>
      <textarea className="input" placeholder="Optional free-text observation (no identifiers)" value={f.notes || ''} onChange={(e) => set('notes', e.target.value)} />
    </Drawer>
  )
}
