import { useState } from 'react'
import { Building2, KeyRound, Plus } from 'lucide-react'
import { get, post } from '../api'
import { Badge, Button, Card, Field, Loading, Modal, PageHead, errText, useLoad, useToast } from '../components/ui'
import { UsersPage } from './Admin'
import { fmtDT } from '../util'

export function SysadminHome() {
  const toast = useToast()
  const t = useLoad(() => get('/api/sysadmin/tenants'), [])
  const [show, setShow] = useState(false)
  const [sel, setSel] = useState(null)
  const [nt, setNt] = useState({ code: '', name: '', city: '', state: '', admin_username: '', admin_display_name: '', admin_temporary_password: '' })
  if (t.loading && !t.data) return <Loading />
  return (
    <div>
      <PageHead kicker="Platform" title="Hospitals (tenants)" sub="Each hospital is an isolated tenant: users, patients, pathways, rules, consents and integrations are scoped to it and enforced on the server.">
        <Button variant="primary" icon={Plus} onClick={() => setShow(true)}>Create hospital</Button>
      </PageHead>
      <Card pad={false}><table className="t"><thead><tr><th>Hospital</th><th>Code</th><th>Location</th><th>Users</th><th>Patients</th><th>Episodes</th><th>Data</th><th>Created</th><th /></tr></thead>
        <tbody>{t.data.map((x) => <tr key={x.id}><td><b>{x.name}</b></td><td className="mono">{x.code}</td><td className="small">{x.city} {x.state}</td><td>{x.users}</td><td>{x.patients}</td><td>{x.episodes}</td><td><Badge tone="amber">{x.data_origin}</Badge></td><td className="small">{fmtDT(x.created_at)}</td><td><Button size="sm" icon={KeyRound} onClick={() => setSel(x)}>Users</Button></td></tr>)}</tbody></table></Card>
      {sel && <div className="mt"><h2 className="mb">{sel.name}</h2><UsersPage tenantId={sel.id} /></div>}
      {show && <Modal title="Create hospital tenant" onClose={() => setShow(false)} footer={<><Button onClick={() => setShow(false)}>Cancel</Button><Button variant="primary" onClick={async () => { try { await post('/api/sysadmin/tenants', nt); toast('Hospital created with governance templates and a first administrator'); setShow(false); t.reload() } catch (e) { toast(errText(e), 'error') } }}>Create</Button></>}>
        <div className="grid g2">
          <Field label="Tenant code (A-Z, 0-9, -)"><input className="input" value={nt.code} onChange={(e) => setNt({ ...nt, code: e.target.value.toUpperCase() })} placeholder="DEMO-HILLVIEW" /></Field>
          <Field label="Hospital name"><input className="input" value={nt.name} onChange={(e) => setNt({ ...nt, name: e.target.value })} /></Field>
          <Field label="City"><input className="input" value={nt.city} onChange={(e) => setNt({ ...nt, city: e.target.value })} /></Field>
          <Field label="State"><input className="input" value={nt.state} onChange={(e) => setNt({ ...nt, state: e.target.value })} /></Field>
          <Field label="First administrator username"><input className="input" value={nt.admin_username} onChange={(e) => setNt({ ...nt, admin_username: e.target.value.toLowerCase() })} /></Field>
          <Field label="Administrator name"><input className="input" value={nt.admin_display_name} onChange={(e) => setNt({ ...nt, admin_display_name: e.target.value })} /></Field>
          <Field label="Temporary password"><input className="input" type="password" value={nt.admin_temporary_password} onChange={(e) => setNt({ ...nt, admin_temporary_password: e.target.value })} /></Field>
        </div>
      </Modal>}
    </div>
  )
}

export function PermissionMatrix() {
  const m = useLoad(() => get('/api/admin/permission-matrix'), [])
  if (m.loading) return <Loading />
  const roles = Object.keys(m.data.roles)
  return (
    <div>
      <PageHead kicker="Least privilege" title="Role permission matrix" sub="Generated from the server-side source of truth (recover_ai/core/rbac.py). Row-level patient access is additionally limited by care-team, ward, self, caregiver scope or audited break-glass." />
      <Card pad={false}><div style={{ overflowX: 'auto' }}><table className="t"><thead><tr><th>Permission</th>{roles.map((r) => <th key={r}>{m.data.roles[r]}</th>)}</tr></thead>
        <tbody>{Object.entries(m.data.permissions).map(([p, desc]) => <tr key={p}><td><span className="mono">{p}</span><div className="tiny muted">{desc}</div></td>{roles.map((r) => <td key={r} style={{ textAlign: 'center' }}>{m.data.matrix[r].some((x) => x.startsWith(p)) ? '●' : ''}</td>)}</tr>)}</tbody></table></div></Card>
    </div>
  )
}
