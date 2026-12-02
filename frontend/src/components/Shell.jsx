import { NavLink, useNavigate } from 'react-router-dom'
import { Activity, BarChart3, BookOpenCheck, Building2, ClipboardCheck, ClipboardList, FileClock, Gauge, KeyRound, LayoutDashboard,
  LogOut, Network, ShieldCheck, Stethoscope, Users, Workflow, HeartPulse, ArrowRightLeft, ListChecks } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useAuth } from '../auth'

const NAV = {
  nurse: [['Nursing', [['/nurse', 'Command centre', LayoutDashboard], ['/tasks', 'My tasks', ClipboardList], ['/nurse/handover', 'Shift handover', ArrowRightLeft]]],
          ['Reference', [['/governance', 'Pathways & rules', BookOpenCheck]]]],
  resident: [['Clinical review', [['/resident', 'Review queue', Stethoscope], ['/resident/patients', 'My patients', Users], ['/resident/discharge', 'Discharge planning', ClipboardCheck], ['/tasks', 'Tasks', ClipboardList], ['/nurse/handover', 'Handover', ArrowRightLeft]]],
             ['Reference', [['/governance', 'Pathways & rules', BookOpenCheck]]]],
  consultant: [['Clinical oversight', [['/consultant', 'Oversight', Gauge], ['/consultant/census', 'Census', Users], ['/tasks', 'Review queue', ClipboardList]]],
               ['Governance', [['/governance', 'Pathways & rules', Workflow], ['/integrations', 'Interoperability', Network]]]],
  hospital_admin: [['Operations', [['/admin', 'Operational dashboard', BarChart3], ['/admin/org', 'Organisation', Building2], ['/admin/users', 'Users & access', KeyRound]]],
                   ['Governance', [['/admin/privacy', 'Privacy desk (DPDP)', ShieldCheck], ['/admin/audit', 'Audit trail', FileClock], ['/integrations', 'Interoperability', Network], ['/governance', 'Clinical pathways', BookOpenCheck]]]],
  quality_officer: [['Quality', [['/quality', 'Outcomes & cohorts', Activity], ['/quality/ops', 'Service operations', BarChart3], ['/governance', 'Pathways & rules', BookOpenCheck]]]],
  system_admin: [['Platform', [['/sysadmin', 'Hospitals (tenants)', Building2], ['/integrations', 'Integrations', Network], ['/admin/audit', 'Platform audit', FileClock], ['/permissions', 'Permission matrix', ListChecks]]]],
}

function SessionTimer({ minutes }) {
  const [left, setLeft] = useState(minutes * 60)
  useEffect(() => {
    const reset = () => setLeft(minutes * 60)
    const evs = ['click', 'keydown']
    evs.forEach((e) => window.addEventListener(e, reset))
    const t = setInterval(() => setLeft((x) => Math.max(0, x - 1)), 1000)
    return () => { clearInterval(t); evs.forEach((e) => window.removeEventListener(e, reset)) }
  }, [minutes])
  const m = Math.floor(left / 60)
  return <span className="muted small" title="Session ends after inactivity">Session: {m} min</span>
}

export default function Shell({ children }) {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const groups = NAV[user.role] || []
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><HeartPulse size={19} color="#2BC4B4" /></div>
          <div><div className="brand-name">RECOVER AI</div><div className="brand-sub">Recovery intelligence</div></div>
        </div>
        <div className="role-chip">
          <div className="r">{user.role_label}</div>
          <div className="n">{user.display_name}</div>
          <div className="t">{user.tenant_name || 'All tenants (platform)'}</div>
        </div>
        {groups.map(([label, items]) => (
          <div key={label} className="nav">
            <div className="nav-label">{label}</div>
            {items.map(([to, text, Icon]) => (
              <NavLink key={to} to={to} end={to.split('/').length <= 2}><Icon size={16} />{text}</NavLink>
            ))}
          </div>
        ))}
        <div className="nav"><div className="nav-label">Account</div><NavLink to="/account"><KeyRound size={16} />Password & session</NavLink></div>
        <div className="foot">
          RECOVER AI {user.version}<br />Synthetic demonstration build. Not a medical device. Review prompts support — never replace — clinical judgement.
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <span className="synthetic-pill">Synthetic data · Demo</span>
          <span className="muted small">From the recovery room to the patient's home.</span>
          <div className="grow" />
          <SessionTimer minutes={user.session_idle_minutes} />
          <button className="btn sm" onClick={async () => { await logout(); nav('/login') }}><LogOut size={14} />Sign out</button>
        </header>
        <main className="content fade-in">{children}</main>
      </div>
    </div>
  )
}
