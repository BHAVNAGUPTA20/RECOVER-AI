import { useState } from 'react'
import { CircleDot, DownloadCloud, Network, RefreshCw } from 'lucide-react'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { Badge, Button, Card, Loading, Notice, PageHead, errText, useLoad, useToast } from '../components/ui'
import { fmtDT } from '../util'

export default function Integrations() {
  const { user } = useAuth()
  const toast = useToast()
  const s = useLoad(() => get('/api/integrations/status'), [])
  const [busy, setBusy] = useState(false)
  if (s.loading && !s.data) return <Loading />
  const a = s.data.abdm
  const canManage = user.permissions.includes('integration.manage') && user.tenant_id
  const imp = async (episode, failures = 0) => {
    setBusy(true)
    try { const r = await post('/api/integrations/hmis/import', { episode, simulate_transient_failures: failures }); toast(`HMIS import: ${r.status}${r.attempts ? ` after ${r.attempts} attempt(s)` : ''}${r.mrn ? ` · ${r.mrn}` : ''}`); s.reload() } catch (e) { toast(errText(e), 'error') } finally { setBusy(false) }
  }
  return (
    <div>
      <PageHead kicker="Interoperability" title="ABDM & hospital-system integration" sub="Adapters for ABHA, HIE-CM, HIP/HIU, HPR, HFR, FHIR and HMIS. The status below is derived from configuration and verified evidence — it is never shown as connected without a verified gateway session.">
        <Button icon={RefreshCw} onClick={s.reload}>Refresh</Button>
      </PageHead>
      <Notice tone="warn">{s.data.notice}</Notice>
      <Card className="mt" title={`ABDM lifecycle · mode: ${a.mode.toUpperCase()}`} icon={Network}>
        <div className="stage-track">{a.stages.map((st) => <div key={st.code} className={`stage ${st.state}`}><div className="sl"><CircleDot size={12} color={st.state === 'current' ? 'var(--teal-600)' : st.state === 'done' ? 'var(--teal-500)' : 'var(--faint)'} /> {st.label}</div><div className="tiny muted">{st.description}</div></div>)}</div>
        {a.blockers.length > 0 && <div className="mt"><b className="small">Next steps / blockers</b>{a.blockers.map((b) => <div key={b} className="small">• {b}</div>)}</div>}
        <div className="grid g2 mt">
          <div className="small"><b>Sandbox configuration</b>{Object.entries(a.sandbox).map(([k, x]) => <div key={k} className="tiny"><span className="muted">{k}:</span> {x || 'not set'}</div>)}</div>
          <div className="small"><b>Production configuration (separate)</b>{Object.entries(a.production).map(([k, x]) => <div key={k} className="tiny"><span className="muted">{k}:</span> {x || 'not set'}</div>)}</div>
        </div>
        <div className="small mt-s">Live external calls enabled: <Badge tone={a.live_calls_enabled ? 'teal' : 'outline'}>{a.live_calls_enabled ? 'yes' : 'no'}</Badge></div>
      </Card>
      <div className="grid g2 mt">
        <Card title="Components" icon={Network} pad={false}>
          <table className="t"><tbody>{s.data.components.map((c) => <tr key={c.name}><td><b className="small">{c.name}</b><div className="tiny muted mono">{c.module}</div></td><td><Badge tone={c.mode.startsWith('mock') ? 'amber' : 'outline'}>{c.mode}</Badge></td></tr>)}</tbody></table>
        </Card>
        <Card title="Synthetic HMIS → RECOVER AI (FHIR import)" icon={DownloadCloud}>
          <div className="small muted">Fetches a synthetic FHIR bundle from the mock HMIS, validates it, maps local codes to LOINC, detects duplicates, applies an idempotency key and records provenance.</div>
          {canManage ? <div className="row wrap mt">
            <Button busy={busy} onClick={() => imp(1)}>Import episode 1</Button><Button busy={busy} onClick={() => imp(2, 2)}>Import episode 2 (2 simulated timeouts → retry)</Button><Button busy={busy} onClick={() => imp(1)}>Re-send episode 1 (idempotent)</Button>
          </div> : <div className="small mt">Imports are run by hospital administrators.</div>}
        </Card>
      </div>
      <Card className="mt" title="Exchange log (provenance)" pad={false}>
        <table className="t"><thead><tr><th>Time</th><th>System</th><th>Direction</th><th>Operation</th><th>Status</th><th>Attempts</th><th>Summary</th></tr></thead>
          <tbody>{s.data.exchange_log.length === 0 ? <tr><td colSpan={7} className="muted">No exchanges yet</td></tr> : s.data.exchange_log.map((l, i) => <tr key={i}><td className="small">{fmtDT(l.at)}</td><td>{l.system}</td><td>{l.direction}</td><td className="small">{l.operation}</td><td><Badge tone={l.status === 'success' ? 'teal' : l.status === 'duplicate' ? 'amber' : 'coral'}>{l.status}</Badge></td><td>{l.attempts}</td><td className="tiny mono">{l.error || JSON.stringify(l.summary).slice(0, 140)}</td></tr>)}</tbody></table>
      </Card>
    </div>
  )
}
