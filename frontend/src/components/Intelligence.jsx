import { AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, CircleDashed, Clock, FileQuestion, Info, Route } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge } from './ui'
import { fmtDT, fmtTime, fmtDate, toDate, v } from '../util'

const MOD_LABEL = { single_observation: 'Single observation', trend: 'Trend', functional: 'Functional recovery', symptom: 'Symptom burden',
  data: 'Missing / overdue data', pathway: 'Pathway comparison', post_discharge: 'Post-discharge report', paediatric: 'Paediatric guardrail' }

const PNAME = { hr: 'Heart rate', sbp: 'Systolic BP', spo2: 'SpO₂', rr: 'Respiratory rate', temp: 'Temperature', pain_score: 'Pain score', oral_intake: 'Oral intake', mobility_level: 'Mobility', ponv: 'Nausea / vomiting' }
const unitOf = (p) => ({ hr: ' bpm', sbp: ' mmHg', spo2: '%', rr: '/min', temp: ' °C', pain_score: '/10' }[p] || '')
const show = (pt, p) => {
  if (!pt) return '—'
  if (Array.isArray(pt.value)) return pt.value.join(', ') || 'none'
  return pt.value === null || pt.value === undefined ? 'not recorded' : v(pt.value, unitOf(p))
}

export function FlagCard({ f }) {
  const kindClass = f.kind === 'review_prompt' ? (['functional', 'pathway'].includes(f.module) ? f.module : '') : f.kind
  const Icon = f.kind === 'data_gap' ? FileQuestion : f.kind === 'information' ? Info : f.direction === 'falling' ? ArrowDownRight : f.direction === 'rising' ? ArrowUpRight : AlertTriangle
  return (
    <div className={`concern ${kindClass}`}>
      <div className="row between top">
        <h4><Icon size={16} />{f.title}</h4>
        <div className="row" style={{ gap: 6 }}>
          <Badge tone={f.kind === 'review_prompt' ? 'coral' : f.kind === 'data_gap' ? 'amber' : 'blue'}>{f.kind === 'review_prompt' ? 'Review prompt' : f.kind === 'data_gap' ? 'Data gap' : 'Information'}</Badge>
          <Badge tone="outline">{MOD_LABEL[f.module] || f.module}</Badge>
        </div>
      </div>
      {(f.latest || f.previous || f.baseline || f.interval_hours) && (
        <div className="kv">
          {f.parameter && <div><div className="k">Parameter</div><div className="v">{PNAME[f.parameter] || f.parameter}</div></div>}
          {f.baseline && <div><div className="k">Baseline</div><div className="v">{show(f.baseline, f.parameter)}</div><div className="tiny muted">{fmtDT(f.baseline.at)}</div></div>}
          {f.previous && <div><div className="k">Previous</div><div className="v">{show(f.previous, f.parameter)}</div><div className="tiny muted">{fmtDT(f.previous.at)}</div></div>}
          {f.latest && <div><div className="k">Latest</div><div className="v">{show(f.latest, f.parameter)}</div><div className="tiny muted">{f.latest.at ? fmtDT(f.latest.at) : 'no assessment'}{f.latest.source ? ` · ${f.latest.source}` : ''}</div></div>}
          {f.interval_hours != null && <div><div className="k">Interval</div><div className="v">{f.interval_hours} h</div></div>}
          {f.direction && <div><div className="k">Direction</div><div className="v">{f.direction}{f.change != null ? ` (${f.change > 0 ? '+' : ''}${f.change})` : ''}{f.consistent_direction ? ' · consistent' : ''}</div></div>}
        </div>
      )}
      {f.supporting?.length > 0 && (
        <div className="points">{f.supporting.map((s, i) => <span key={i}>{s.at ? fmtDT(s.at) + ': ' : ''}{Array.isArray(s.value) ? s.value.join(', ') : s.text || v(s.value, unitOf(f.parameter))}{s.source && !s.at ? ` (${s.source})` : ''}</span>)}</div>
      )}
      <div className="why"><b>Why flagged:</b> {f.rationale} <span className="muted tiny mono">[{f.rule_id} · {f.ruleset}]</span></div>
      {f.missing_information?.length > 0 && <div className="why" style={{ background: 'var(--amber-50)' }}><b>Missing information:</b> {f.missing_information.join('; ')}</div>}
      <div className="workflow"><Route size={15} style={{ flex: 'none', marginTop: 2 }} /><span><b>Review workflow:</b> {f.recommended_workflow}</span></div>
    </div>
  )
}

export function Milestones({ items, onRecord }) {
  const I = { achieved: CheckCircle2, behind: AlertTriangle, due_today: Clock, upcoming: CircleDashed, not_applicable: CircleDashed }
  return (
    <div>
      {items.map((m) => {
        const Ic = I[m.status]
        return (
          <div className="milestone" key={m.code}>
            <div className={`mdot ${m.status}`}><Ic size={13} /></div>
            <div className="grow">
              <div style={{ fontWeight: 600, fontSize: 13 }}>{m.label}</div>
              <div className="tiny muted">Expected by POD {m.expected_by_pod} · {m.status === 'achieved' ? `achieved ${fmtDT(m.achieved_at)} (${m.evidence})` : m.status.replace('_', ' ')}</div>
            </div>
            {onRecord && m.status !== 'achieved' && m.status !== 'not_applicable' && <button className="btn sm" onClick={() => onRecord(m.code)}>Mark achieved</button>}
          </div>
        )
      })}
    </div>
  )
}

const SERIES = [
  ['hr', 'Heart rate', 'bpm', '#0E9C91', [120, 40]], ['spo2', 'SpO₂', '%', '#2B5A86', [92]], ['temp', 'Temperature', '°C', '#C2502F', [38]],
  ['rr', 'Respiratory rate', '/min', '#6A5AA8', [25]], ['sbp', 'Systolic BP', 'mmHg', '#163349', [90]], ['pain_score', 'Pain', '/10', '#8A5A00', [8]],
]

export function TrendCharts({ observations, paediatric }) {
  const obs = observations.filter((o) => o.status === 'final')
  const data = obs.map((o) => ({ ...o, t: toDate(o.recorded_at).getTime() }))
  return (
    <div className="grid g3">
      {SERIES.map(([k, label, unit, color, refs]) => {
        const pts = data.filter((d) => d[k] !== null && d[k] !== undefined)
        const last = pts[pts.length - 1]
        return (
          <div key={k} className="card" style={{ padding: '12px 12px 4px' }}>
            <div className="row between"><span className="small" style={{ fontWeight: 700 }}>{label}</span><span className="small"><b>{last ? v(last[k]) : '—'}</b> <span className="muted">{unit}</span></span></div>
            {pts.length === 0 ? <div className="empty small">Not recorded</div> : (
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={pts} margin={{ top: 8, right: 6, left: -26, bottom: 0 }}>
                  <CartesianGrid stroke="#F0ECE2" vertical={false} />
                  <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} tickFormatter={(t) => fmtDate(new Date(t).toISOString())} tick={{ fontSize: 10, fill: '#9AA6AE' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 10, fill: '#9AA6AE' }} axisLine={false} tickLine={false} tickCount={4} domain={[(m) => Math.floor(m - 1), (m) => Math.ceil(m + 1)]} tickFormatter={(x) => Math.round(x * 10) / 10} />
                  <Tooltip labelFormatter={(t) => fmtDT(new Date(t).toISOString())} formatter={(val) => [`${val} ${unit}`, label]} contentStyle={{ borderRadius: 10, fontSize: 12 }} />
                  {!paediatric && refs.map((r) => <ReferenceLine key={r} y={r} stroke="#E07A5F" strokeDasharray="4 4" strokeOpacity={0.6} />)}
                  <Line type="monotone" dataKey={k} stroke={color} strokeWidth={2.4} dot={{ r: 3 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        )
      })}
      <div className="tiny muted" style={{ gridColumn: '1 / -1' }}>{paediatric ? 'Paediatric record: no adult reference lines are drawn.' : 'Dashed lines mark configured DEMO thresholds (illustrative, not clinically validated).'} Times shown in your local time zone.</div>
    </div>
  )
}

export function DueBadge({ next, overdue }) {
  if (overdue) return <span className="due overdue"><Clock size={13} />Overdue {overdue >= 120 ? `${Math.round(overdue / 60)} h` : `${overdue} min`}</span>
  if (!next) return <span className="due muted">No schedule</span>
  const m = Math.round((toDate(next).getTime() - Date.now()) / 60000)
  return <span className={`due ${m < 30 ? 'soon' : 'ok'}`}><Clock size={13} />Due {m <= 0 ? 'now' : m < 120 ? `in ${m} min` : `at ${fmtTime(next)}`}</span>
}
