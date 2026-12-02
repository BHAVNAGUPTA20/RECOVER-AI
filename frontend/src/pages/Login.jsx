import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { HeartPulse, LogIn } from 'lucide-react'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { Button, Field, Notice, errText } from '../components/ui'
import { ROLE_HOME } from '../util'

export default function Login() {
  const { login, expired } = useAuth()
  const nav = useNavigate()
  const [u, setU] = useState('')
  const [p, setP] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [demo, setDemo] = useState(null)
  const [reset, setReset] = useState(false)
  useEffect(() => { get('/api/auth/demo-accounts').then(setDemo).catch(() => setDemo(null)) }, [])
  async function submit(e) {
    e?.preventDefault(); setBusy(true); setErr('')
    try { const user = await login(u, p); nav(ROLE_HOME[user.role] || '/') } catch (x) { setErr(errText(x)) } finally { setBusy(false) }
  }
  return (
    <div className="login">
      <div className="login-art">
        <div className="row"><div className="brand-mark" style={{ width: 42, height: 42 }}><HeartPulse color="#2BC4B4" /></div><div><div className="brand-name" style={{ fontSize: 20 }}>RECOVER AI</div><div className="brand-sub">Surgical recovery intelligence</div></div></div>
        <div>
          <div className="kicker">The intelligence layer for surgical recovery</div>
          <h1>From the recovery room to the patient's home.</h1>
          <p>One connected, explainable recovery record for nurses, residents, consultants, patients, caregivers and hospital leadership.</p>
          <div className="flow">{['PACU', 'Surgical ward', 'Discharge', 'Home recovery', 'Follow-up'].map((s, i) => <span key={s}>{i + 1}. {s}</span>)}</div>
        </div>
        <div className="small" style={{ color: '#8FB3BF' }}>Synthetic demonstration environment. Not a medical device. Review prompts support — never replace — clinical judgement and local escalation policy.</div>
      </div>
      <div className="login-form">
        <div><div className="kicker">Secure sign-in</div><h2>Welcome</h2></div>
        {expired && <Notice tone="warn">Your session ended. Please sign in again.</Notice>}
        <form onSubmit={submit} className="col">
          <Field label="Username"><input className="input" name="username" autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} /></Field>
          <Field label="Password"><input className="input" name="password" type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} /></Field>
          {err && <Notice tone="danger">{err}</Notice>}
          <Button variant="primary" size="lg" icon={LogIn} busy={busy} type="submit">Sign in</Button>
          <button type="button" className="btn ghost sm" onClick={() => setReset(!reset)}>Forgot password?</button>
        </form>
        {reset && <ResetFlow />}
        {demo && (
          <div>
            <Notice tone="warn"><b>{demo.notice}</b> Password for every demo account: <span className="mono">{demo.password}</span></Notice>
            <div className="demo-grid mt-s">{demo.accounts.map((a) => (
              <button key={a.username} className="demo-acc" onClick={() => { setU(a.username); setP(demo.password) }} data-user={a.username}>
                <div className="u">{a.username}</div><div className="w">{a.who}</div>
              </button>))}</div>
          </div>
        )}
      </div>
    </div>
  )
}

function ResetFlow() {
  const [u, setU] = useState('')
  const [token, setToken] = useState('')
  const [pw, setPw] = useState('')
  const [msg, setMsg] = useState('')
  const [outbox, setOutbox] = useState(null)
  return (
    <div className="card card-pad col">
      <Field label="Username"><input className="input" value={u} onChange={(e) => setU(e.target.value)} /></Field>
      <Button onClick={async () => { const r = await post('/api/auth/password/reset-request', { username: u }); setMsg(r.message); try { setOutbox(await get(`/api/auth/demo-outbox?username=${encodeURIComponent(u)}`)) } catch { /* not demo */ } }}>Send reset code</Button>
      {msg && <div className="small muted">{msg}</div>}
      {outbox?.[0] && <Notice>Demo outbox (stands in for email/SMS): {outbox[0].body}</Notice>}
      <Field label="Reset code"><input className="input" value={token} onChange={(e) => setToken(e.target.value)} /></Field>
      <Field label="New password" hint="10+ characters with upper, lower, digit and symbol"><input className="input" type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
      <Button variant="primary" onClick={async () => { try { await post('/api/auth/password/reset', { token, new_password: pw }); setMsg('Password reset. You can now sign in.') } catch (e) { setMsg(errText(e)) } }}>Set new password</Button>
    </div>
  )
}
