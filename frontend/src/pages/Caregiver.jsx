import { useState } from 'react'
import { Baby, LogOut, ShieldCheck, Users } from 'lucide-react'
import { get } from '../api'
import { useAuth } from '../auth'
import { Badge, Loading, Notice, useLoad } from '../components/ui'
import PatientApp from './PatientApp'

export default function CaregiverHome() {
  const { user, logout } = useAuth()
  const list = useLoad(() => get('/api/caregiver/patients'), [])
  const [sel, setSel] = useState(null)
  if (sel) return <PatientApp mode="caregiver" patientId={sel} onBack={() => setSel(null)} />
  if (list.loading) return <Loading />
  return (
    <div className="papp"><div className="papp-inner">
      <div className="papp-top">
        <div className="row between"><span className="synthetic-pill" style={{ background: 'rgba(255,255,255,.14)', color: '#FDE9B5' }}>Synthetic demo</span><button className="btn sm" onClick={logout} style={{ background: 'rgba(255,255,255,.12)', color: '#fff', borderColor: 'transparent' }}><LogOut size={14} /></button></div>
        <div className="small" style={{ marginTop: 16 }}>Caregiver access</div><h1>{user.display_name}</h1>
        <p>You see only what each patient (or the hospital, for a verified guardian) has shared with you.</p>
      </div>
      <div className="papp-body">
        {list.data.length === 0 && <div className="pcard2"><Notice>No active sharing. Access appears when a patient grants it, and disappears if it is revoked.</Notice></div>}
        {list.data.map((p) => (
          <button key={p.patient_id} className="pcard2" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => setSel(p.patient_id)}>
            <div className="row between"><h3>{p.paediatric ? <Baby size={16} /> : <Users size={16} />} {p.label}</h3>{p.is_guardian && <Badge tone="teal"><ShieldCheck size={12} />Guardian · {p.verification_status}</Badge>}</div>
            <div className="small muted">{p.relationship} · {p.procedure} · {p.care_setting}</div>
            <div className="row wrap mt-s">{p.scopes.map((s) => <Badge key={s} tone="outline">{s.replaceAll('_', ' ')}</Badge>)}</div>
          </button>
        ))}
      </div>
    </div></div>
  )
}
