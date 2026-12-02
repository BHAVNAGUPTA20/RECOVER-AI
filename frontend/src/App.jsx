import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import { Loading } from './components/ui'
import Shell from './components/Shell'
import Login from './pages/Login'
import Account from './pages/Account'
import PatientRecordPage from './components/PatientRecord'
import { Census, ConsultantHome, DischargePlanning, HandoverBoard, MyPatients, NurseHome, ResidentHome, TasksPage } from './pages/Clinical'
import PatientApp from './pages/PatientApp'
import CaregiverHome from './pages/Caregiver'
import { AuditPage, OpsDashboard, OrgPage, PrivacyDesk, UsersPage } from './pages/Admin'
import QualityHome from './pages/Quality'
import Governance from './pages/Governance'
import Integrations from './pages/Integrations'
import { PermissionMatrix, SysadminHome } from './pages/Platform'
import { ROLE_HOME } from './util'

const Guard = ({ roles, children }) => {
  const { user } = useAuth()
  if (!roles.includes(user.role)) return <Navigate to={ROLE_HOME[user.role]} replace />
  return children
}
const CLIN = ['nurse', 'resident', 'consultant']

export default function App() {
  const { user } = useAuth()
  if (user === undefined) return <Loading />
  if (!user) return <Routes><Route path="*" element={<Login />} /></Routes>
  if (user.role === 'patient') return <PatientApp mode="patient" />
  if (user.role === 'caregiver') return <CaregiverHome />
  return (
    <Shell>
      <Routes>
        <Route path="/nurse" element={<Guard roles={['nurse']}><NurseHome /></Guard>} />
        <Route path="/nurse/handover" element={<Guard roles={CLIN}><HandoverBoard /></Guard>} />
        <Route path="/resident" element={<Guard roles={['resident']}><ResidentHome /></Guard>} />
        <Route path="/resident/patients" element={<Guard roles={CLIN}><MyPatients /></Guard>} />
        <Route path="/resident/discharge" element={<Guard roles={['resident', 'consultant']}><DischargePlanning /></Guard>} />
        <Route path="/consultant" element={<Guard roles={['consultant']}><ConsultantHome /></Guard>} />
        <Route path="/consultant/census" element={<Guard roles={['consultant']}><Census /></Guard>} />
        <Route path="/tasks" element={<Guard roles={CLIN}><TasksPage /></Guard>} />
        <Route path="/patients/:eid" element={<Guard roles={CLIN}><PatientRecordPage /></Guard>} />
        <Route path="/governance" element={<Guard roles={[...CLIN, 'hospital_admin', 'quality_officer']}><Governance /></Guard>} />
        <Route path="/integrations" element={<Guard roles={['consultant', 'hospital_admin', 'system_admin']}><Integrations /></Guard>} />
        <Route path="/admin" element={<Guard roles={['hospital_admin']}><OpsDashboard /></Guard>} />
        <Route path="/admin/org" element={<Guard roles={['hospital_admin']}><OrgPage /></Guard>} />
        <Route path="/admin/users" element={<Guard roles={['hospital_admin']}><UsersPage /></Guard>} />
        <Route path="/admin/privacy" element={<Guard roles={['hospital_admin']}><PrivacyDesk /></Guard>} />
        <Route path="/admin/audit" element={<Guard roles={['hospital_admin', 'system_admin']}><AuditPage /></Guard>} />
        <Route path="/quality" element={<Guard roles={['quality_officer']}><QualityHome /></Guard>} />
        <Route path="/quality/ops" element={<Guard roles={['quality_officer']}><OpsDashboard /></Guard>} />
        <Route path="/sysadmin" element={<Guard roles={['system_admin']}><SysadminHome /></Guard>} />
        <Route path="/permissions" element={<PermissionMatrix />} />
        <Route path="/account" element={<Account />} />
        <Route path="*" element={<Navigate to={ROLE_HOME[user.role] || '/account'} replace />} />
      </Routes>
    </Shell>
  )
}
