import { useState } from 'react'
import { Activity, Download, Filter, HeartPulse } from 'lucide-react'
import { Bar as RBar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { download, get } from '../api'
import { Badge, Bar, Button, Card, Loading, Notice, PageHead, errText, useLoad, useToast } from '../components/ui'

const Metric = ({ label, m, def }) => (
  <div className="card stat">
    <div className="label">{label}</div>
    <div className="value">{m?.pct != null ? `${m.pct}%` : '—'}</div>
    <Bar pct={m?.pct} />
    <div className="sub mt-s">{m ? `${m.numerator} / ${m.denominator}` : ''}{def ? <div className="tiny">{def}</div> : null}</div>
  </div>
)

export default function QualityHome() {
  const toast = useToast()
  const [f, setF] = useState({ specialty: '', pathway: '', age_group: '', care_setting: '', date_from: '', date_to: '' })
  const qs = Object.entries(f).filter(([, x]) => x).map(([k, x]) => `${k}=${encodeURIComponent(x)}`).join('&')
  const d = useLoad(() => get(`/api/quality/metrics${qs ? `?${qs}` : ''}`), [qs])
  if (d.loading && !d.data) return <Loading />
  const q = d.data, m = q.metrics
  const opt = q.filter_options
  return (
    <div>
      <PageHead kicker="Quality & research" title="Postoperative recovery outcomes" sub="Cohort-level quality indicators with numerators, denominators and missing data shown for every figure.">
        <Button variant="primary" icon={Download} onClick={() => download(`/api/quality/export.csv${qs ? `?${qs}` : ''}`, 'recover-ai-quality-export.csv').then(() => toast('De-identified export downloaded (audited)')).catch((e) => toast(errText(e), 'error'))}>De-identified CSV</Button>
      </PageHead>
      <Notice tone="warn">{q.data_notice} Data origin in this cohort: {Object.entries(q.data_origin).map(([k, n]) => `${k}: ${n}`).join(', ') || 'none'}.</Notice>
      <Card className="mt" title="Cohort filters" icon={Filter}>
        <div className="grid g3">
          {[['specialty', 'Specialty', opt.specialty], ['pathway', 'Procedure pathway', opt.pathway], ['age_group', 'Age group', opt.age_group], ['care_setting', 'Care setting', opt.care_setting]].map(([k, l, os]) => (
            <label key={k} className="field">{l}<select className="input" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}><option value="">All</option>{os.map((o) => <option key={o}>{o}</option>)}</select></label>))}
          <label className="field">Surgery from<input className="input" type="date" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} /></label>
          <label className="field">Surgery to<input className="input" type="date" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} /></label>
        </div>
        <div className="small muted mt-s">{q.episodes} episodes in cohort.</div>
      </Card>
      <div className="grid g4 mt">
        <Metric label="Postoperative complications" m={m.complications} />
        <Metric label="Unplanned ICU transfer" m={m.unplanned_icu} />
        <Metric label="Unplanned readmission" m={m.readmission} />
        <div className="card stat"><div className="label">Length of stay (median)</div><div className="value">{m.length_of_stay_days.median ?? '—'} <span className="small muted">days</span></div><div className="sub">n = {m.length_of_stay_days.n} · missing {m.length_of_stay_days.missing} ({m.length_of_stay_days.missing_reason})</div></div>
        <Metric label="Milestone completion" m={m.milestone_completion} />
        <Metric label="Pathway adherence (on time)" m={m.pathway_adherence_on_time} def={q.definitions.pathway_adherence_on_time} />
        <Metric label="Follow-up completion" m={m.follow_up_completion} />
        <Metric label="Assessment timeliness" m={m.assessment_timeliness} def={q.definitions.assessment_timeliness} />
        <Metric label="Data completeness" m={m.data_completeness} def={q.definitions.data_completeness} />
        <Metric label="Episodes with patient-reported check-ins" m={m.patient_reported.episodes_with_checkins} />
        <div className="card stat"><div className="label">Pain burden</div><div className="value">{m.pain_burden.median_max_pain ?? '—'}<span className="small muted">/10 median max</span></div><div className="sub">{m.pain_burden.episodes_with_pain_ge7.numerator}/{m.pain_burden.episodes_with_pain_ge7.denominator} episodes with pain ≥7 · missing {m.pain_burden.missing}</div></div>
        <div className="card stat"><div className="label">Alert burden</div><div className="value">{m.alert_burden.per_10_patient_days ?? '—'}</div><div className="sub">review-prompt tasks per 10 patient-days ({m.alert_burden.review_prompt_tasks} / {m.alert_burden.episode_days} d)</div></div>
      </div>
      <div className="grid g2 mt">
        <Card title="Pain by postoperative day (median, all recorded scores)" icon={HeartPulse}>
          <ResponsiveContainer width="100%" height={230}><LineChart data={q.pain_by_pod} margin={{ left: -20 }}><CartesianGrid stroke="#F0ECE2" vertical={false} /><XAxis dataKey="pod" tick={{ fontSize: 11 }} label={{ value: 'POD', position: 'insideBottomRight', fontSize: 11 }} /><YAxis domain={[0, 10]} tick={{ fontSize: 11 }} /><Tooltip formatter={(v, n, p) => [`${v} (n=${p.payload.n})`, 'Median pain']} /><Line dataKey="median" stroke="#C2502F" strokeWidth={2.5} dot={{ r: 4 }} /></LineChart></ResponsiveContainer>
        </Card>
        <Card title="By specialty" icon={Activity}>
          <ResponsiveContainer width="100%" height={230}><BarChart data={q.by_specialty.map((s) => ({ ...s, completion: s.milestones_due ? Math.round(100 * s.milestones_achieved / s.milestones_due) : 0, short: s.specialty.split(' ')[0] }))} margin={{ left: -20 }}><CartesianGrid stroke="#F0ECE2" vertical={false} /><XAxis dataKey="short" tick={{ fontSize: 10 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><RBar dataKey="episodes" fill="#163349" radius={[5, 5, 0, 0]} name="Episodes" /><RBar dataKey="completion" fill="#0E9C91" radius={[5, 5, 0, 0]} name="Milestone completion %" /></BarChart></ResponsiveContainer>
        </Card>
      </div>
      <div className="small muted mt">Export: direct identifiers removed, per-export random pseudonyms, surgery dates generalised to month, age banded, and episodes without active research consent excluded. Every export is audited. Apply small-cell suppression before external release.</div>
    </div>
  )
}
