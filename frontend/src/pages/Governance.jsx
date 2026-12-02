import { useState } from 'react'
import { BookOpenCheck, CheckCircle2, GitBranch, Lock, XCircle } from 'lucide-react'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { Badge, Button, Card, Field, Loading, Modal, Notice, PageHead, Tabs, errText, useLoad, useToast } from '../components/ui'
import { fmtDT } from '../util'

export default function Governance() {
  const { user } = useAuth()
  const toast = useToast()
  const [tab, setTab] = useState('rules')
  const rules = useLoad(() => get('/api/governance/rulesets'), [])
  const paths = useLoad(() => get('/api/governance/pathways'), [])
  const [view, setView] = useState(null)
  const [propose, setPropose] = useState(null)
  const canPropose = user.permissions.includes('governance.propose')
  const canApprove = user.permissions.includes('governance.approve')
  const decide = async (kind, id, decision) => {
    const note = window.prompt(`${decision} — governance note`) || ''
    try { await post(`/api/governance/${kind}/${id}/decision`, { decision, note }); toast(`${decision}d`); rules.reload(); paths.reload() } catch (e) { toast(errText(e), 'error') }
  }
  const status = (s) => <Badge tone={s === 'active' ? 'teal' : s === 'pending_approval' ? 'amber' : s === 'draft' ? 'blue' : 'outline'}>{s.replace('_', ' ')}</Badge>
  return (
    <div>
      <PageHead kicker="Clinical governance" title="Pathways and review rules" sub="Every rule is versioned, transparent and testable. New versions require approval by a different consultant designated as governance lead (two-person rule). Nurses and residents have read-only access." />
      <Notice tone="warn">All content is DEMO material for synthetic use. Thresholds are illustrative, not validated, and must be set by your institution's clinical governance process before live deployment.</Notice>
      <div className="mt"><Tabs value={tab} onChange={setTab} tabs={[{ id: 'rules', label: 'Review rule sets', icon: GitBranch }, { id: 'paths', label: 'Recovery pathways', icon: BookOpenCheck }]} /></div>
      {tab === 'rules' && (rules.data ? <Card pad={false}><table className="t"><thead><tr><th>Rule set</th><th>Population</th><th>Version</th><th>Status</th><th>Proposed / approved</th><th /></tr></thead><tbody>
        {rules.data.map((r) => <tr key={r.id}><td><b>{r.code}</b><div className="tiny muted">{r.rules.label}</div></td><td>{r.population}</td><td>v{r.version}</td><td>{status(r.status)}{r.demo_only && <Badge tone="amber">demo only</Badge>}</td>
          <td className="small">{r.created_by || 'seed'}<br />{r.approved_by ? `approved by ${r.approved_by} · ${fmtDT(r.approved_at)}` : '—'}</td>
          <td><div className="row"><Button size="sm" onClick={() => setView(r)}>View</Button>
            {canPropose && <Button size="sm" onClick={() => setPropose({ code: r.code, population: r.population, rules: JSON.stringify(r.rules, null, 2), change_note: '' })}>New version</Button>}
            {canApprove && r.status === 'pending_approval' && <><Button size="sm" variant="primary" icon={CheckCircle2} onClick={() => decide('rulesets', r.id, 'approve')}>Approve</Button><Button size="sm" icon={XCircle} onClick={() => decide('rulesets', r.id, 'reject')}>Reject</Button></>}</div></td></tr>)}
      </tbody></table></Card> : <Loading />)}
      {tab === 'paths' && (paths.data ? <div className="grid g2">{paths.data.map((p) => (
        <Card key={p.id} title={`${p.name}`} icon={BookOpenCheck} actions={<>{status(p.status)}<Badge>v{p.version}</Badge></>}>
          <div className="small muted">{p.code} · {p.specialty} · population {p.definition.population}</div>
          <div className="small mt-s"><b>Observation interval:</b> {Object.entries(p.definition.observation_interval_min).map(([k, x]) => `${k} ${x} min`).join(' · ')}</div>
          <div className="small"><b>Milestones:</b> {p.definition.milestones.map((m) => `${m.label} (POD ${m.expected_by_pod})`).join('; ')}</div>
          <div className="small"><b>Follow-up:</b> {p.definition.follow_up.map((f) => `day ${f.day} ${f.kind}`).join('; ')}</div>
          <div className="tiny muted mt-s">{p.change_note}</div>
          {canApprove && p.status === 'pending_approval' && <div className="row mt-s"><Button size="sm" variant="primary" onClick={() => decide('pathways', p.id, 'approve')}>Approve</Button><Button size="sm" onClick={() => decide('pathways', p.id, 'reject')}>Reject</Button></div>}
        </Card>))}</div> : <Loading />)}
      {view && <Modal title={`${view.code} v${view.version}`} onClose={() => setView(null)}><pre className="json">{JSON.stringify(view.rules, null, 2)}</pre><div className="tiny muted">{view.change_note}</div></Modal>}
      {propose && <Modal title={`Propose new version · ${propose.code}`} onClose={() => setPropose(null)} footer={<><Button onClick={() => setPropose(null)}>Cancel</Button><Button variant="primary" icon={Lock} onClick={async () => { try { await post('/api/governance/rulesets', { code: propose.code, population: propose.population, rules: JSON.parse(propose.rules), change_note: propose.change_note }); toast('Submitted for approval by another governance lead'); setPropose(null); rules.reload() } catch (e) { toast(errText(e), 'error') } }}>Submit for approval</Button></>}>
        <Field label="Rules (JSON)"><textarea className="input mono" style={{ minHeight: 300 }} value={propose.rules} onChange={(e) => setPropose({ ...propose, rules: e.target.value })} /></Field>
        <div className="mt-s"><Field label="Change rationale (evidence / committee reference)"><textarea className="input" value={propose.change_note} onChange={(e) => setPropose({ ...propose, change_note: e.target.value })} /></Field></div>
      </Modal>}
    </div>
  )
}
