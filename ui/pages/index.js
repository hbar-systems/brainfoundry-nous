import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { loadModelsAndDefault } from '../lib/defaultModel'
import CC from './cc'
import { WELCOME_VERSION } from '../lib/welcome'
import { homeOnWall } from '../lib/wall'

// First-use checklist (unreleased 0.10.0). Server-driven from
// GET /onboarding/first-use: add a model key -> drop ten files (progress
// n of 10) -> open the first pre-installed app. On the very first login of a
// fresh brain (no documents, no chats) the console opens that app once, then
// remembers it did (localStorage). Falls back to the older three-step card
// when the endpoint is unavailable (a brain on 0.9.x behind a newer console).
function FirstRunChecklist() {
  const router = useRouter()
  const [state, setState] = useState(null)      // first-use state from the api
  const [legacy, setLegacy] = useState(null)    // { persona, knowledge, chat }
  const [dismissed, setDismissed] = useState(false)

  useEffect(() => {
    if (typeof window === 'undefined') return
    if (localStorage.getItem('brain_firstrun_dismissed')) { setDismissed(true); return }
    fetch('/api/bf/onboarding/first-use')
      .then(r => (r.ok ? r.json() : null))
      .catch(() => null)
      .then(d => {
        if (d && Array.isArray(d.steps)) {
          setState(d)
          // One app opens on first login: fresh brain, an app installed, never done before.
          if (d.fresh && d.first_app && !localStorage.getItem('brain_first_app_opened')) {
            localStorage.setItem('brain_first_app_opened', d.first_app.id)
            router.replace(d.first_app.route)
          }
          return
        }
        Promise.all([
          fetch('/api/bf/persona/status').then(r => (r.ok ? r.json() : null)).catch(() => null),
          fetch('/api/bf/documents/stats').then(r => (r.ok ? r.json() : null)).catch(() => null),
          fetch('/api/bf/sessions').then(r => (r.ok ? r.json() : null)).catch(() => null),
        ]).then(([p, dd, s]) => {
          setLegacy({
            persona: !!(p && p.configured),
            knowledge: !!(dd && ((dd.total_chunks || 0) > 0 || (dd.unique_documents || 0) > 0)),
            chat: !!(s && Array.isArray(s.sessions) && s.sessions.length > 0),
          })
        })
      })
  }, [])

  const dismiss = () => {
    if (typeof window !== 'undefined') localStorage.setItem('brain_firstrun_dismissed', '1')
    setDismissed(true)
  }

  if (dismissed) return null

  let rows, title, intro
  if (state) {
    if (state.complete) return null
    rows = state.steps
    title = 'Your first hour'
    intro = 'A key, ten files, one app. Then talk to it.'
  } else if (legacy) {
    if (legacy.persona && legacy.knowledge && legacy.chat) return null
    rows = [
      { key: 'persona', done: legacy.persona, label: 'Set your brain’s persona',
        sub: 'Who it is, how it thinks — the system prompt on every turn.', href: '/persona', cta: 'Persona' },
      { key: 'knowledge', done: legacy.knowledge, label: 'Add your first knowledge',
        sub: 'Paste text or drop a file — the brain learns from what you give it.', href: '/upload', cta: 'Knowledge' },
      { key: 'chat', done: legacy.chat, label: 'Start a chat',
        sub: 'Talk to your brain — it answers from your persona and knowledge.', href: '/chat', cta: 'Chat' },
    ]
    title = 'Get your brain started'
    intro = 'Three steps from a blank brain to a useful one.'
  } else {
    return null
  }

  return (
    <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12, padding: 24, marginBottom: 32 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 4 }}>
        <h2 style={{ fontSize: 16, fontWeight: 700, color: 'var(--text)', margin: 0 }}>{title}</h2>
        <button onClick={dismiss} style={{ background: 'none', border: 'none', color: 'var(--muted)', fontSize: 12, cursor: 'pointer' }}>
          Dismiss
        </button>
      </div>
      <p style={{ fontSize: 13, color: 'var(--muted)', margin: '0 0 16px 0' }}>{intro}</p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {rows.map(r => (
          <div key={r.key} style={{ display: 'flex', alignItems: 'center', gap: 12, opacity: r.done ? 0.55 : 1 }}>
            <div style={{
              width: 22, height: 22, borderRadius: '50%', flexShrink: 0,
              border: `1px solid ${r.done ? '#00d4aa55' : 'var(--border)'}`,
              background: r.done ? 'rgba(0,212,170,0.12)' : 'transparent',
              color: '#00d4aa', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12,
            }}>{r.done ? '✓' : ''}</div>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 14, color: 'var(--text)', textDecoration: r.done ? 'line-through' : 'none' }}>{r.label}</div>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>{r.sub}</div>
              {r.progress && !r.done && (
                <div style={{ marginTop: 6, height: 4, background: 'var(--border)', borderRadius: 2, maxWidth: 260 }}>
                  <div style={{ height: 4, width: `${Math.min(100, 100 * r.progress.done / Math.max(1, r.progress.target))}%`, background: 'var(--accent)', borderRadius: 2 }} />
                </div>
              )}
            </div>
            {!r.done && (
              <a href={r.href} style={{
                flexShrink: 0, fontSize: 12, fontWeight: 600, color: 'var(--bg)',
                background: 'var(--accent)', borderRadius: 6, padding: '6px 14px', textDecoration: 'none',
              }}>{r.cta} &rarr;</a>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

// "What is this for" — the value the dashboard was missing. States the core
// loop plainly (your brain learns you as you talk) and routes into Chat, where
// the live "your mind" panel makes it visible. DRAFT copy — operator refines.
function MindValueCard() {
  return (
    <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12, padding: 24, marginBottom: 32 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 18, flexWrap: 'wrap' }}>
        <div style={{ fontSize: 30, lineHeight: 1, flexShrink: 0 }}>🧠</div>
        <div style={{ flex: 1, minWidth: 220 }}>
          <h2 style={{ fontSize: 16, fontWeight: 700, color: 'var(--text)', margin: '0 0 4px 0' }}>
            Talk to your brain — it learns you as you go
          </h2>
          <p style={{ fontSize: 13, color: '#777', margin: 0, lineHeight: 1.5 }}>
            As you chat, your brain forms a model of you — and shows it to you live
            in the “your mind” panel. It’s yours, it’s private, and it remembers.
          </p>
        </div>
        <a href="/chat" style={{
          flexShrink: 0, fontSize: 13, fontWeight: 600, color: 'var(--bg)',
          background: 'var(--accent)', borderRadius: 6, padding: '9px 18px', textDecoration: 'none',
        }}>Open Chat &rarr;</a>
      </div>
    </div>
  )
}

function StatCard({ label, value, sub, accent }) {
  return (
    <div style={{
      backgroundColor: 'var(--surface)',
      border: '1px solid var(--border)',
      borderRadius: '12px',
      padding: '24px',
    }}>
      <div style={{ fontSize: '12px', color: 'var(--muted)', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.08em' }}>
        {label}
      </div>
      <div style={{ fontSize: '26px', fontWeight: '700', color: accent || 'var(--text)', marginBottom: '4px' }}>
        {value}
      </div>
      {sub && <div style={{ fontSize: '13px', color: 'var(--muted)' }}>{sub}</div>}
    </div>
  )
}

// Status badge for a retrieval architecture — live / coming / locked.
// Status badge for a retrieval architecture card.
function ArchBadge({ kind }) {
  const map = {
    active: { text: 'Active', color: '#00d4aa', bg: 'rgba(0,212,170,0.1)', border: '#00d4aa40' },
    select: { text: 'Select', color: 'var(--muted)', bg: 'var(--surface)', border: 'var(--border)' },
    coming: { text: 'Coming', color: 'var(--muted)', bg: 'var(--surface2)', border: 'var(--border)' },
  }
  const s = map[kind] || map.select
  return (
    <span style={{
      fontSize: '10px', fontWeight: 600,
      textTransform: 'uppercase', letterSpacing: '0.06em',
      color: s.color, background: s.bg,
      border: `1px solid ${s.border}`,
      borderRadius: '999px', padding: '3px 8px',
      whiteSpace: 'nowrap', flexShrink: 0,
    }}>
      {s.text}
    </span>
  )
}

// The four retrieval architectures. `key` matches the backend setting; only
// `selectable` ones can be switched to. 'hybrid_routed' is described but not
// yet wired (it needs a query router) — it stays a Coming card.
const ARCHITECTURES = [
  { key: 'tiered', name: 'Tiered Retrieval', selectable: true,
    desc: 'Identity tier always on, then the thinking / projects / writing tiers, then the rest of the corpus. The default.' },
  { key: 'flat', name: 'Flat Similarity', selectable: true,
    desc: 'A single cosine-similarity sweep across the whole corpus at once, with no tier weighting.' },
  { key: 'layer_scoped', name: 'Layer-Scoped', selectable: true,
    desc: 'Retrieval restricted to a chosen subset of your memory layers.' },
  { key: 'hybrid_routed', name: 'Hybrid + Routed', selectable: false,
    desc: 'A router classifies each query, then picks the retrieval strategy turn by turn. Coming later.' },
]

// Front-page section beneath Chat and Knowledge — the brain's retrieval
// architecture (Track C3). Selecting one persists the choice (it survives
// restarts) and applies from the next chat turn.
function MindArchitecture() {
  const [active, setActive] = useState(null)
  const [layerScope, setLayerScope] = useState([])
  const [declaredLayers, setDeclaredLayers] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('/api/bf/settings/retrieval-architecture')
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d) return
        setActive(d.active)
        setLayerScope(d.layer_scope || [])
        setDeclaredLayers(d.declared_layers || [])
      })
      .catch(() => {})
  }, [])

  const post = async body => {
    setBusy(true)
    setError(null)
    try {
      const r = await fetch('/api/bf/settings/retrieval-architecture', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (r.ok) {
        const d = await r.json()
        setActive(d.active)
        setLayerScope(d.layer_scope || [])
      } else {
        const e = await r.json().catch(() => ({}))
        setError(e.detail || `Failed (${r.status})`)
      }
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const selectArch = key => { if (!busy && key !== active) post({ architecture: key }) }
  const toggleLayer = name => {
    if (busy) return
    const next = layerScope.includes(name)
      ? layerScope.filter(x => x !== name)
      : [...layerScope, name]
    post({ architecture: 'layer_scoped', layer_scope: next })
  }

  return (
    <div style={{ marginBottom: '48px' }}>
      <h2 style={{ fontSize: '16px', fontWeight: 700, color: 'var(--text)', margin: '0 0 4px 0' }}>
        Mind Architecture
      </h2>
      <p style={{ fontSize: '13px', color: 'var(--muted)', margin: '0 0 16px 0', lineHeight: 1.6 }}>
        How the brain retrieves from memory. Pick an architecture — the choice persists and applies from the next chat turn.
      </p>
      {error && (
        <div style={{
          backgroundColor: '#1a0a0a', border: '1px solid #ff6b6b30', borderRadius: '8px',
          padding: '8px 12px', marginBottom: '12px', color: '#ff6b6b', fontSize: '12px',
        }}>{error}</div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
        {ARCHITECTURES.map(a => {
          const isActive = a.key === active
          const clickable = a.selectable && !isActive && !busy
          return (
            <div
              key={a.key}
              onClick={clickable ? () => selectArch(a.key) : undefined}
              style={{
                backgroundColor: 'var(--surface)',
                border: `1px solid ${isActive ? '#00d4aa55' : 'var(--border)'}`,
                borderRadius: '12px',
                padding: '24px',
                boxSizing: 'border-box',
                cursor: clickable ? 'pointer' : 'default',
                opacity: a.selectable ? 1 : 0.6,
                transition: 'border-color 0.15s ease',
              }}
              onMouseOver={clickable ? e => { e.currentTarget.style.borderColor = '#00d4aa55' } : undefined}
              onMouseOut={clickable ? e => { e.currentTarget.style.borderColor = 'var(--border)' } : undefined}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', marginBottom: '8px' }}>
                <div style={{ fontSize: '14px', fontWeight: '600', color: 'var(--text)' }}>{a.name}</div>
                <ArchBadge kind={!a.selectable ? 'coming' : isActive ? 'active' : 'select'} />
              </div>
              <div style={{ fontSize: '13px', color: 'var(--muted)', lineHeight: '1.6' }}>{a.desc}</div>

              {a.key === 'layer_scoped' && isActive && (
                <div style={{ marginTop: '14px' }} onClick={e => e.stopPropagation()}>
                  <div style={{ fontSize: '11px', color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: '8px' }}>
                    Layers in scope{layerScope.length === 0 ? ' — all' : ''}
                  </div>
                  {declaredLayers.length === 0 ? (
                    <div style={{ fontSize: '12px', color: 'var(--muted)', lineHeight: 1.6 }}>
                      No memory layers defined yet — Layer-Scoped behaves like Flat Similarity until you add layers in Settings.
                    </div>
                  ) : (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                      {declaredLayers.map(name => {
                        const on = layerScope.includes(name)
                        return (
                          <button
                            key={name}
                            onClick={() => toggleLayer(name)}
                            disabled={busy}
                            style={{
                              fontSize: '11px', padding: '4px 10px', borderRadius: '999px',
                              cursor: busy ? 'wait' : 'pointer',
                              border: `1px solid ${on ? '#00d4aa55' : 'var(--border)'}`,
                              background: on ? 'rgba(0,212,170,0.1)' : 'var(--surface)',
                              color: on ? '#00d4aa' : 'var(--muted)',
                            }}
                          >{name}</button>
                        )
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function Dashboard() {
  const [health, setHealth] = useState(null)
  const [models, setModels] = useState([])
  const [defaultModelName, setDefaultModelName] = useState('')
  const [sessionCount, setSessionCount] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('/api/health')
      .then(r => r.json())
      .then(setHealth)
      .catch(e => setError(e.message))

    loadModelsAndDefault()
      .then(({ models, default: def }) => { setModels(models); setDefaultModelName(def) })
      .catch(() => {})

    fetch('/api/bf/sessions')
      .then(r => r.ok ? r.json() : null)
      .then(d => d && setSessionCount((d.sessions || []).length))
      .catch(() => {})
  }, [])

  const isOnline = health && health.status !== 'error'
  const primaryModel = models.find(m => m.name === defaultModelName) || models[0]

  return (
    <div style={{ padding: '40px 32px', maxWidth: '920px', margin: '0 auto' }}>
      <div style={{ marginBottom: '40px' }}>
        <h1 style={{ fontSize: '26px', fontWeight: '700', margin: '0 0 6px 0', color: 'var(--text)' }}>
          Console
        </h1>
        <p style={{ color: 'var(--muted)', fontSize: '13px', margin: 0 }}>
          {process.env.NEXT_PUBLIC_BRAIN_NODE_ID || 'brain-node'} &middot; {process.env.NEXT_PUBLIC_BRAIN_HOST || 'localhost'}
        </p>
      </div>

      <FirstRunChecklist />

      <MindValueCard />

      {error && (
        <div style={{
          backgroundColor: '#1a0a0a',
          border: '1px solid #ff6b6b30',
          borderRadius: '10px',
          padding: '14px 16px',
          marginBottom: '24px',
          color: '#ff6b6b',
          fontSize: '13px',
        }}>
          {error}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '16px', marginBottom: '32px' }}>
        <StatCard
          label="Brain Status"
          value={health === null ? '...' : isOnline ? 'Online' : 'Offline'}
          sub={health?.version || health?.model || ''}
          accent={health === null ? '#444' : isOnline ? '#00d4aa' : '#ff6b6b'}
        />
        <StatCard
          label="Active Model"
          value={primaryModel ? (primaryModel.name.split('/').pop().split(':')[0]) : '—'}
          sub={models.length > 1 ? `+${models.length - 1} available` : 'Anthropic API + Ollama'}
        />
        <StatCard
          label="Chat Sessions"
          value={sessionCount === null ? '...' : sessionCount}
          sub="stored in pgvector"
        />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px', marginBottom: '48px' }}>
        {[
          { href: '/chat', label: 'Chat', desc: 'Talk to your brain. RAG-backed, session-aware, model-selectable.' },
          { href: '/docs', label: 'Knowledge', desc: 'Browse and search your ingested documents across all tiers.' },
        ].map(item => (
          <a key={item.href} href={item.href} style={{ textDecoration: 'none' }}>
            <div
              style={{
                backgroundColor: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '12px',
                padding: '24px',
                cursor: 'pointer',
                transition: 'border-color 0.15s ease',
                height: '100%',
                boxSizing: 'border-box',
              }}
              onMouseOver={e => e.currentTarget.style.borderColor = '#667eea60'}
              onMouseOut={e => e.currentTarget.style.borderColor = 'var(--border)'}
            >
              <div style={{ fontSize: '14px', fontWeight: '600', color: 'var(--text)', marginBottom: '8px' }}>
                {item.label}
              </div>
              <div style={{ fontSize: '13px', color: 'var(--muted)', lineHeight: '1.6' }}>
                {item.desc}
              </div>
            </div>
          </a>
        ))}
      </div>

      <MindArchitecture />

      {health && (
        <details style={{ marginTop: '8px' }}>
          <summary style={{ fontSize: '12px', color: '#333', cursor: 'pointer', userSelect: 'none' }}>
            Raw health response
          </summary>
          <pre style={{
            marginTop: '12px',
            backgroundColor: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            padding: '16px',
            fontSize: '12px',
            color: '#666',
            overflow: 'auto',
            fontFamily: 'monospace',
            lineHeight: '1.5',
          }}>
            {JSON.stringify(health, null, 2)}
          </pre>
        </details>
      )}
    </div>
  )
}


// D54 (2026-09-18): when CC is enabled on this brain, "/" is CC, the mind you speak
// into; the dashboard lives at /dashboard. The api says which via /apps/list.ccHome.
// Before either, a fresh brain (no documents, no chats) whose owner has not seen
// the welcome film at WELCOME_VERSION goes to /welcome once (seen is kept on the
// server, so once per person, not per browser). Any failure falls through to home.
export default function Home() {
  const router = useRouter()
  const [ccHome, setCcHome] = useState(null)
  useEffect(() => {
    const json = u => fetch(u).then(r => (r.ok ? r.json() : null)).catch(() => null)
    Promise.all([json('/api/bf/onboarding/first-use'), json('/api/bf/onboarding/welcome')])
      .then(([fu, w]) => {
        if (fu && fu.fresh && w && (w.seen_version || 0) < WELCOME_VERSION) {
          router.replace('/welcome')
          return
        }
        // Roles (2026-10-27): after the film, a fresh brain with no role picks where to start, once per browser.
        if (fu && fu.pick_role && !localStorage.getItem('brain_roles_offered')) {
          localStorage.setItem('brain_roles_offered', '1')
          router.replace('/roles')
          return
        }
        json('/api/bf/apps/list').then(async d => {
          const cc = !!(d && d.ccHome)
          // WALL-4: the bare console address opens on the wall when the brain's setting says so; /talk and
          // /?threads=1 (the brand, the Chat entry) stay the conversation
          if (cc && homeOnWall(router.asPath, await json('/cc/wall'))) { router.replace('/wall'); return }
          setCcHome(cc)
        })
      })
  }, [])
  if (ccHome === null) return null
  return ccHome ? <CC /> : <Dashboard />
}
