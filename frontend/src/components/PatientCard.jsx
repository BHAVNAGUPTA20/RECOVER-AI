import { useNavigate } from 'react-router-dom'
import { ClipboardList, Home, Baby } from 'lucide-react'
import { Badge } from './ui'
import { DueBadge } from './Intelligence'
import { TIER_LABEL, ago, v } from '../util'

export default function PatientCard({ p, onAssess, compact }) {
  const nav = useNavigate()
  return (
    <div className={`pcard t${p.priority_tier}`} onClick={() => nav(`/patients/${p.encounter_id}`)} role="button" tabIndex={0}
      onKeyDown={(e) => e.key === 'Enter' && nav(`/patients/${p.encounter_id}`)} data-mrn={p.mrn}>
      <div className="rail" />
      <div className="body">
        <div className="row between top">
          <div className="grow">
            <div className="name">{p.label} <span className="muted small" style={{ fontWeight: 500 }}>· {p.mrn} · {p.age} y</span></div>
            <div className="proc">{p.procedure}</div>
          </div>
          <div className="col" style={{ alignItems: 'flex-end', gap: 4 }}>
            <Badge tone={p.care_setting === 'HOME' ? 'violet' : p.care_setting === 'PACU' ? 'blue' : 'teal'}>{p.care_setting === 'HOME' && <Home size={11} />}{p.setting_label}{p.ward && p.care_setting !== 'HOME' ? ` · ${p.ward}` : ''}</Badge>
            <span className="tiny muted">POD {p.pod}</span>
          </div>
        </div>
        <div className="row wrap" style={{ marginTop: 6, gap: 10 }}>
          <DueBadge next={p.next_due_at} overdue={p.overdue_minutes} />
          <span className="tiny muted">Last: {p.last_assessment_at ? `${ago(p.last_assessment_at)} (${p.last_assessment_source})` : 'none'}</span>
          {p.paediatric && <Badge tone="violet"><Baby size={11} />Paediatric</Badge>}
          {p.open_tasks > 0 && <Badge tone="amber"><ClipboardList size={11} />{p.open_tasks} task{p.open_tasks > 1 ? 's' : ''}</Badge>}
        </div>
        {!compact && p.latest && Object.keys(p.latest).length > 0 && (
          <div className="vitals-strip">
            <span>HR <b>{v(p.latest.hr)}</b></span><span>BP <b>{v(p.latest.sbp)}</b></span><span>SpO₂ <b>{v(p.latest.spo2)}</b></span>
            <span>RR <b>{v(p.latest.rr)}</b></span><span>T <b>{v(p.latest.temp)}</b></span><span>Pain <b>{v(p.latest.pain_score)}</b></span>
          </div>
        )}
        <div className="flags">
          <Badge tone={p.priority_tier <= 2 ? 'coral' : p.priority_tier === 3 ? 'amber' : p.priority_tier === 4 ? 'violet' : 'outline'}>{TIER_LABEL[p.priority_tier]}</Badge>
          {p.flag_titles.slice(0, compact ? 2 : 4).map((t) => <Badge key={t} tone="outline">{t}</Badge>)}
        </div>
        {onAssess && <div className="row mt-s" onClick={(e) => e.stopPropagation()}><button className="btn sm primary" onClick={() => onAssess(p)}>Quick assessment</button><button className="btn sm" onClick={() => nav(`/patients/${p.encounter_id}?tab=handover`)}>Handover</button></div>}
      </div>
    </div>
  )
}
