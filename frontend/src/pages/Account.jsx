import { useState } from 'react'
import { post } from '../api'
import { useAuth } from '../auth'
import { Button, Card, Field, Notice, PageHead, errText, useToast } from '../components/ui'

export default function Account() {
  const { user, refresh } = useAuth()
  const toast = useToast()
  const [f, setF] = useState({ current_password: '', new_password: '' })
  return (
    <div style={{ maxWidth: 560 }}>
      <PageHead kicker="Account" title="Password & session" sub={`Signed in as ${user.username} (${user.role_label}). Sessions end after ${user.session_idle_minutes} minutes of inactivity.`} />
      {user.must_change_password && <Notice tone="warn">Please change your temporary password.</Notice>}
      <Card className="mt">
        <Field label="Current password"><input className="input" type="password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} /></Field>
        <div className="mt-s"><Field label="New password" hint="10+ characters with upper, lower, digit and symbol"><input className="input" type="password" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field></div>
        <Button className="mt" variant="primary" onClick={async () => { try { await post('/api/auth/password/change', f); toast('Password changed'); setF({ current_password: '', new_password: '' }); refresh() } catch (e) { toast(errText(e), 'error') } }}>Change password</Button>
        <div className="tiny muted mt">Multi-factor authentication is on the security roadmap (TOTP / hospital SSO).</div>
      </Card>
    </div>
  )
}
