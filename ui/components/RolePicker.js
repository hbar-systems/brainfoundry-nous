import { useEffect, useState } from 'react'
import { useRouter } from 'next/router'
import { mergeAnswers, buttonFor, installLine } from '../lib/roles'

// The role picker (2026-10-27): the entrances to a brain. Used at first use (/roles) and in Settings.
// One press: the api installs the role's packs (nothing removed, memory untouched) and records the role;
// then the role's layout answers go to the bridge (undo there brings the old layout back) and the
// role's home app opens. No bridge on this brain: the layout step is skipped and said so.

const API = '/api/bf'

async function applyLayout(roleLayout) {
  if (!roleLayout || !Object.keys(roleLayout).length) return 'no layout change'
  try {
    const cur = await fetch('/cc/layout', { cache: 'no-store' })
    if (!cur.ok) return 'layout not set: no console bridge on this brain'
    const j = await cur.json()
    const r = await fetch('/cc/layout/answers', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: mergeAnswers(j.answers, roleLayout) }),
    })
    return r.ok ? 'layout set (undo at /layout)' : 'layout refused by the bridge'
  } catch (e) {
    return 'layout not set: no console bridge on this brain'
  }
}

export default function RolePicker({ openHome = true }) {
  const router = useRouter()
  const [d, setD] = useState(null)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')

  const load = () => fetch(`${API}/apps/roles`, { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : { roles: [], error: `The roles could not be read (${r.status}).` }))
    .catch(() => ({ roles: [], error: 'The roles could not be read: the brain did not answer.' })).then(setD)   // never 'reading' forever (SEQ-1122-eed7cb)
  useEffect(() => { load() }, [])

  const choose = async (role) => {
    setBusy(role.name); setMsg('')
    try {
      const r = await fetch(`${API}/apps/roles/${role.name}/choose`, { method: 'POST' })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setMsg(`${role.title}: not chosen (${r.status})`); return }
      const lay = await applyLayout(j.layout)
      const failed = Object.values(j.packs || {}).flatMap(p => p.failed || [])
      setMsg(`${j.title}: ${failed.length ? `${failed.length} app(s) did not install; ` : ''}${lay}.`)
      if (openHome && j.home_route) router.push(j.home_route)
      else load()
    } catch (e) {
      setMsg(`${role.title}: the brain did not answer; it may have installed part of it. Reload this page to see.`); load()
    } finally { setBusy('') }
  }

  if (!d) return <div style={{ color: 'var(--muted)', fontSize: 13 }}>reading the roles</div>
  if (!d.roles || !d.roles.length) return <div style={{ color: 'var(--muted)', fontSize: 13 }}>{d.error || 'This brain ships no roles.'}</div>
  const hasRole = !!d.current

  return (
    <div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 12 }}>
        {d.roles.map(role => {
          const b = buttonFor(role, hasRole)
          return (
            <div key={role.name} style={{
              background: 'var(--surface)', borderRadius: 10, padding: 16,
              border: `1px solid ${role.current ? 'var(--accent)' : 'var(--border)'}`,
              opacity: role.available ? 1 : 0.6, display: 'flex', flexDirection: 'column', gap: 8,
            }}>
              <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--text)' }}>{role.title}</div>
              <div style={{ fontSize: 13, color: 'var(--text)' }}>{role.line}</div>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                First, in {role.first_task.minutes} minutes: {role.first_task.text}
              </div>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>You keep: {role.first_task.holds}</div>
              <div style={{ fontSize: 11, color: 'var(--muted)' }}>{installLine(role)}</div>
              <button onClick={() => choose(role)} disabled={!b.enabled || !!busy} style={{
                marginTop: 'auto', alignSelf: 'flex-start', fontSize: 12, fontWeight: 600, borderRadius: 6,
                padding: '6px 14px', border: 'none', cursor: b.enabled && !busy ? 'pointer' : 'default',
                background: b.enabled ? 'var(--accent)' : 'var(--surface2)', color: b.enabled ? 'var(--bg)' : 'var(--muted)',
              }}>{busy === role.name ? 'installing' : b.label}</button>
            </div>
          )
        })}
      </div>
      <p style={{ fontSize: 12, color: 'var(--muted)', marginTop: 12 }}>
        Switching keeps everything: apps stay installed, memory is untouched, the old layout is one undo away at /layout.
      </p>
      {msg && <p style={{ fontSize: 13, color: 'var(--text)' }}>{msg}</p>}
    </div>
  )
}
