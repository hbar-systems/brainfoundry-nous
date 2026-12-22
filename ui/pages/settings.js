import { useEffect, useState } from 'react'
import { wake as wakePresses } from '../lib/presses'
import { setConsoleTheme, setFont as setSkinFont } from '../lib/skin'
import { SeatBoard, loadSeats } from '../components/SeatSwitch'

const API = '/api/bf'

// Theme + font lists kept in sync with chat.js (THEME_OPTIONS / FONT_OPTIONS).
// Same localStorage keys + data-attribute approach so a theme set from
// Settings persists to chat and vice versa.
const APPEARANCE_THEMES = [
  { value: 'gold',     label: 'gold',     swatch: '#c9a96e' },
  { value: 'paper',    label: 'paper',    swatch: '#8a6e3c' },
  { value: 'sapphire', label: 'sapphire', swatch: '#6b8cce' },
  { value: 'forest',   label: 'forest',   swatch: '#88a868' },
  { value: 'crimson',  label: 'crimson',  swatch: '#c87878' },
  { value: 'mono',     label: 'mono',     swatch: '#b0b0b0' },
  { value: 'fox',      label: 'fox',      swatch: '#d77a3a' },
  { value: 'octopus',  label: 'octopus',  swatch: '#3a9ea0' },
  { value: 'owl',      label: 'owl',      swatch: '#5b4d80' },
  { value: 'dusk',     label: 'dusk',     swatch: '#f0b37e' },
  { value: 'ocean',    label: 'ocean',    swatch: '#7fd1c7' },
  { value: 'rose',     label: 'rose',     swatch: '#f2a7b8' },
  { value: 'sage',     label: 'sage',     swatch: '#3f6a3b' },
  { value: 'sand',     label: 'sand',     swatch: '#a8452b' },
]

const APPEARANCE_FONTS = [
  { value: 'system',    label: 'System sans' },
  { value: 'inter',     label: 'Inter' },
  { value: 'lora',      label: 'Lora' },
  { value: 'crimson',   label: 'Crimson Pro' },
  { value: 'dm-mono',   label: 'DM Mono' },
  { value: 'jetbrains', label: 'JetBrains Mono' },
]
const FONT_MIGRATION = { ui: 'system', serif: 'lora', mono: 'dm-mono' }

// Header height is a continuous pixel value; the drag handle on the nav
// writes the same localStorage key. 36..88 bounds match Nav.js.
const NAV_H_MIN = 36
const NAV_H_MAX = 88
const NAV_H_DEFAULT = 52

function AppearancePanel() {
  const [theme, setTheme] = useState('gold')
  const [font, setFont] = useState('system')
  const [navH, setNavH] = useState(NAV_H_DEFAULT)

  useEffect(() => {
    if (typeof window === 'undefined') return
    setTheme(localStorage.getItem('bf-theme') || 'gold')
    const storedFont = localStorage.getItem('bf-font') || 'system'
    setFont(FONT_MIGRATION[storedFont] || storedFont)
    const stored = parseInt(localStorage.getItem('bf-nav-h') || '', 10)
    setNavH(Number.isFinite(stored) ? stored : NAV_H_DEFAULT)
  }, [])

  const applyTheme = (val) => {
    setTheme(val)
    if (typeof window === 'undefined') return
    setConsoleTheme(val, document.documentElement)
  }

  const applyFont = (val) => {
    setFont(val)
    if (typeof window === 'undefined') return
    setSkinFont(val, document.documentElement)
  }

  const applyNavH = (val) => {
    const n = Math.max(NAV_H_MIN, Math.min(NAV_H_MAX, parseInt(val, 10) || NAV_H_DEFAULT))
    setNavH(n)
    if (typeof window === 'undefined') return
    localStorage.setItem('bf-nav-h', String(n))
    document.documentElement.style.setProperty('--nav-h', `${n}px`)
  }

  const resetNavH = () => {
    setNavH(NAV_H_DEFAULT)
    if (typeof window === 'undefined') return
    localStorage.removeItem('bf-nav-h')
    document.documentElement.style.removeProperty('--nav-h')
  }

  return (
    <div style={{ paddingTop: 14, color: 'var(--text-dim)', fontSize: 13, lineHeight: 1.6 }}>
      <p style={{ margin: '0 0 14px 0' }}>
        Set the chat surface's palette and typography. Saved per-browser
        (localStorage); chat picker stays in sync.
      </p>

      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>
          Theme
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {APPEARANCE_THEMES.map(t => (
            <button
              key={t.value}
              onClick={() => applyTheme(t.value)}
              title={t.label}
              style={{
                display: 'flex', alignItems: 'center', gap: 8,
                padding: '6px 12px 6px 8px',
                background: theme === t.value ? 'var(--surface2)' : 'transparent',
                color: theme === t.value ? 'var(--text)' : 'var(--text-dim)',
                border: `1px solid ${theme === t.value ? '#c9a96e66' : 'var(--border)'}`,
                borderRadius: 8,
                cursor: 'pointer',
                fontSize: 13,
                fontFamily: 'DM Mono, monospace',
              }}
            >
              <span style={{
                width: 14, height: 14, borderRadius: '50%',
                background: t.swatch, border: '1px solid rgba(0,0,0,0.3)',
                display: 'inline-block',
              }} />
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>
          Font
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {APPEARANCE_FONTS.map(f => (
            <button
              key={f.value}
              onClick={() => applyFont(f.value)}
              style={{
                padding: '6px 12px',
                background: font === f.value ? 'var(--surface2)' : 'transparent',
                color: font === f.value ? 'var(--text)' : 'var(--text-dim)',
                border: `1px solid ${font === f.value ? '#c9a96e66' : 'var(--border)'}`,
                borderRadius: 8,
                cursor: 'pointer',
                fontSize: 13,
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      <div>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8, display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
          <span>Header size</span>
          <span style={{ fontFamily: 'DM Mono, monospace', textTransform: 'none', letterSpacing: 0, color: 'var(--accent)', fontSize: 11 }}>{navH}px</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>{NAV_H_MIN}</span>
          <input
            type="range"
            min={NAV_H_MIN}
            max={NAV_H_MAX}
            step={1}
            value={navH}
            onChange={(e) => applyNavH(e.target.value)}
            style={{ flex: 1, accentColor: 'var(--accent)' }}
          />
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>{NAV_H_MAX}</span>
          <button
            onClick={resetNavH}
            title="Reset to default (52px)"
            style={{ background: 'transparent', border: '1px solid var(--border)', color: 'var(--text-dim)', borderRadius: 6, padding: '4px 10px', cursor: 'pointer', fontSize: 11, fontFamily: 'DM Mono, monospace' }}
          >
            reset
          </button>
        </div>
        <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 6, fontStyle: 'italic' }}>
          Or drag the bottom edge of the header itself.
        </div>
      </div>
    </div>
  )
}

// ---------- Customize your brain (server-backed config plane) ----------
// Talks to the api appearance plane (/appearance). The ONLY thing it writes is
// a validated config object — menu title, theme, accent, hidden/reordered tabs.
// No code, files, SQL, or shell. menuTitle + hide/reorder take effect via the
// nav's /apps/list fetch; theme/accent are applied live here (localStorage +
// data-attrs) so the change is instant without a redeploy.
function BrainLayoutPanel() {
  const [cfg, setCfg] = useState(null)
  const [tabs, setTabs] = useState([])
  const [accents, setAccents] = useState(['default'])
  const [protectedTabs, setProtectedTabs] = useState([])
  const [apps, setApps] = useState([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const [nl, setNl] = useState('')
  const [proposal, setProposal] = useState(null)

  const applyLive = (c) => {
    if (typeof window === 'undefined' || !c) return
    if (c.theme) setConsoleTheme(c.theme, document.documentElement)
    // accent override: 'default' clears the inline override (theme accent wins)
    if (c.accent && c.accent !== 'default') {
      document.documentElement.style.setProperty('--accent', c.accent)
    } else {
      document.documentElement.style.removeProperty('--accent')
    }
  }

  const load = async () => {
    setErr(null)
    try {
      const d = await api('/appearance')
      setCfg(d.config); setTabs(d.tabs || []); setAccents(d.accents || ['default'])
      setProtectedTabs(d.protected_tabs || [])
      setApps(d.apps || [])
      applyLive(d.config)
    } catch (e) { setErr(String(e.message || e)) }
  }
  useEffect(() => { load() }, [])

  const save = async (patch) => {
    setBusy(true); setErr(null); setMsg(null)
    try {
      const d = await api('/appearance', { method: 'PUT', body: JSON.stringify(patch) })
      setCfg(d.config); applyLive(d.config); setMsg('Applied.')
    } catch (e) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }

  const doRevert = async () => {
    setBusy(true); setErr(null); setMsg(null)
    try {
      const d = await api('/appearance/revert', { method: 'POST' })
      setCfg(d.config); applyLive(d.config); setMsg('Reverted to previous.')
    } catch (e) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  const doReset = async () => {
    setBusy(true); setErr(null); setMsg(null)
    try {
      const d = await api('/appearance/reset', { method: 'POST' })
      setCfg(d.config); applyLive(d.config); setMsg('Reset to default.')
    } catch (e) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }

  const proposeNL = async () => {
    if (!nl.trim()) return
    setBusy(true); setErr(null); setMsg(null); setProposal(null)
    try {
      const d = await api('/appearance/nl', { method: 'POST', body: JSON.stringify({ instruction: nl }) })
      if (!d.diff || Object.keys(d.diff).length === 0) {
        setErr(d.error || 'Could not express that as a config change.')
      } else {
        setProposal(d)
      }
    } catch (e) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  const confirmNL = async () => {
    if (!proposal) return
    await save(proposal.diff)
    setProposal(null); setNl('')
  }

  if (!cfg) {
    return <div style={{ paddingTop: 14, color: 'var(--text-dim)', fontSize: 13 }}>
      {err ? <span style={{ color: '#c87878' }}>{err}</span> : 'Loading…'}
    </div>
  }

  const isHidden = (id) => (cfg.hiddenTabs || []).includes(id)
  const toggleHidden = (id) => {
    const next = isHidden(id)
      ? cfg.hiddenTabs.filter(x => x !== id)
      : [...(cfg.hiddenTabs || []), id]
    save({ hiddenTabs: next })
  }
  // Effective order: tabOrder first, then any unlisted tabs in registry order.
  const orderedIds = (() => {
    const known = tabs.map(t => t.id)
    const listed = (cfg.tabOrder || []).filter(id => known.includes(id))
    const rest = known.filter(id => !listed.includes(id))
    return [...listed, ...rest]
  })()
  const move = (id, dir) => {
    const arr = [...orderedIds]
    const i = arr.indexOf(id)
    const j = i + dir
    if (i < 0 || j < 0 || j >= arr.length) return
    ;[arr[i], arr[j]] = [arr[j], arr[i]]
    save({ tabOrder: arr })
  }
  // Apps in the menu (EXTEND-1, 2026-12-19): an installed app pinned here gets its own tab after the built-ins.
  const isPinned = (id) => (cfg.pinnedApps || []).includes(id)
  const togglePinned = (id) => save({ pinnedApps: isPinned(id) ? cfg.pinnedApps.filter(x => x !== id) : [...(cfg.pinnedApps || []), id] })
  const labelFor = (id) => (tabs.find(t => t.id === id) || {}).label || id

  return (
    <div style={{ paddingTop: 14, color: 'var(--text-dim)', fontSize: 13, lineHeight: 1.6 }}>
      <p style={{ margin: '0 0 14px 0' }}>
        Adjust your brain's header, theme, and which tabs show — saved on the
        server (so it follows you across devices) with one-step revert. This
        only changes appearance; your reasoner, memory, and tools are untouched.
      </p>
      {err && <div style={{ color: '#c87878', marginBottom: 10 }}>{err}</div>}
      {msg && <div style={{ color: '#88a868', marginBottom: 10 }}>{msg}</div>}

      {/* Menu title */}
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Menu header</div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            style={{ ...INPUT, flex: 1 }}
            placeholder="(default brand name)"
            defaultValue={cfg.menuTitle || ''}
            maxLength={40}
            onKeyDown={(e) => { if (e.key === 'Enter') save({ menuTitle: e.currentTarget.value || null }) }}
            id="bf-menu-title"
          />
          <button style={BTN} disabled={busy}
            onClick={() => save({ menuTitle: (document.getElementById('bf-menu-title').value || null) })}>
            Save
          </button>
        </div>
      </div>

      {/* Theme */}
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Theme</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {APPEARANCE_THEMES.map(t => (
            <button key={t.value} onClick={() => save({ theme: t.value })} title={t.label} disabled={busy}
              style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 12px 6px 8px',
                background: cfg.theme === t.value ? 'var(--surface2)' : 'transparent',
                color: cfg.theme === t.value ? 'var(--text)' : 'var(--text-dim)',
                border: `1px solid ${cfg.theme === t.value ? '#c9a96e66' : 'var(--border)'}`,
                borderRadius: 8, cursor: 'pointer', fontSize: 13, fontFamily: 'DM Mono, monospace' }}>
              <span style={{ width: 14, height: 14, borderRadius: '50%', background: t.swatch, border: '1px solid rgba(0,0,0,0.3)', display: 'inline-block' }} />
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Accent */}
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Accent</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {accents.map(a => (
            <button key={a} onClick={() => save({ accent: a })} title={a} disabled={busy}
              style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '6px 10px',
                background: cfg.accent === a ? 'var(--surface2)' : 'transparent',
                color: cfg.accent === a ? 'var(--text)' : 'var(--text-dim)',
                border: `1px solid ${cfg.accent === a ? '#c9a96e66' : 'var(--border)'}`,
                borderRadius: 8, cursor: 'pointer', fontSize: 12, fontFamily: 'DM Mono, monospace' }}>
              {a !== 'default' && <span style={{ width: 12, height: 12, borderRadius: '50%', background: a, display: 'inline-block', border: '1px solid rgba(0,0,0,0.3)' }} />}
              {a}
            </button>
          ))}
        </div>
      </div>

      {/* Tabs: show/hide + reorder */}
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Tabs — show / hide / reorder</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {orderedIds.map((id, idx) => {
            const locked = protectedTabs.includes(id)
            return (
              <div key={id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '6px 10px', background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6 }}>
                <input type="checkbox" checked={!isHidden(id)} disabled={locked || busy}
                  onChange={() => toggleHidden(id)} style={{ accentColor: 'var(--accent)' }} />
                <span style={{ flex: 1, color: isHidden(id) ? 'var(--muted)' : 'var(--text)' }}>
                  {labelFor(id)} {locked && <span style={{ fontSize: 10, color: 'var(--muted)' }}>(always shown)</span>}
                </span>
                <button onClick={() => move(id, -1)} disabled={idx === 0 || busy} title="Move up"
                  style={{ ...BTN_GHOST, padding: '2px 8px', opacity: idx === 0 ? 0.4 : 1 }}>↑</button>
                <button onClick={() => move(id, 1)} disabled={idx === orderedIds.length - 1 || busy} title="Move down"
                  style={{ ...BTN_GHOST, padding: '2px 8px', opacity: idx === orderedIds.length - 1 ? 0.4 : 1 }}>↓</button>
              </div>
            )
          })}
        </div>
      </div>

      {/* Apps in the menu: installed apps pinned as tabs (EXTEND-1) */}
      {apps.length > 0 && (
        <div style={{ marginBottom: 18 }}>
          <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Apps in the menu</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {apps.map(a => (
              <button key={a.id} onClick={() => togglePinned(a.id)} disabled={busy} aria-pressed={isPinned(a.id)}
                style={{ padding: '6px 10px', background: isPinned(a.id) ? 'var(--surface2)' : 'transparent',
                  color: isPinned(a.id) ? 'var(--text)' : 'var(--text-dim)',
                  border: `1px solid ${isPinned(a.id) ? 'var(--accent)' : 'var(--border)'}`,
                  borderRadius: 8, cursor: 'pointer', fontSize: 12 }}>
                {a.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Natural-language input — thin translator to a validated diff */}
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Or just say it</div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input style={{ ...INPUT, flex: 1 }} value={nl} placeholder='e.g. "hide the economy tab and rename the header to Praxis Müller"'
            onChange={(e) => setNl(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') proposeNL() }} />
          <button style={BTN_GHOST} disabled={busy} onClick={proposeNL}>Propose</button>
        </div>
        {proposal && (
          <div style={{ marginTop: 10, padding: 12, background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 8 }}>
            <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 6 }}>Proposed change:</div>
            <pre style={{ margin: 0, color: 'var(--text)', fontSize: 12, whiteSpace: 'pre-wrap', fontFamily: 'DM Mono, monospace' }}>
              {JSON.stringify(proposal.diff, null, 2)}
            </pre>
            <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
              <button style={BTN} disabled={busy} onClick={confirmNL}>Apply</button>
              <button style={BTN_GHOST} disabled={busy} onClick={() => setProposal(null)}>Cancel</button>
            </div>
          </div>
        )}
      </div>

      {/* Revert / Reset */}
      <div style={{ display: 'flex', gap: 8, borderTop: '1px solid var(--border)', paddingTop: 14 }}>
        <button style={BTN_GHOST} disabled={busy} onClick={doRevert}>Revert last change</button>
        <button style={BTN_GHOST} disabled={busy} onClick={doReset}>Reset to default</button>
      </div>
    </div>
  )
}

const PROVIDER_LABELS = {
  anthropic: 'Anthropic (Claude)',
  openai: 'OpenAI (GPT, o-series)',
  gemini: 'Google Gemini',
  xai: 'xAI (Grok)',
  groq: 'Groq',
  openrouter: 'OpenRouter',
  together: 'Together.ai',
  mistral: 'Mistral',
}

// Sovereign/BYOK note: no key of yours ever leaves your brain.
// Your brain calls these providers directly; BrainFoundry is not in the path.

async function api(path, opts = {}) {
  const r = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    cache: 'no-store',
    ...opts,
  })
  if (!r.ok) {
    let detail = ''
    try {
      const text = await r.text()
      try {
        const body = JSON.parse(text)
        // Brain wraps HTTPException(detail) as body.error.details.detail.
        // Plain FastAPI errors arrive as body.detail. Try both.
        const inner = body?.error?.details?.detail ?? body?.detail
        if (typeof inner === 'string') {
          detail = inner
        } else if (inner && typeof inner === 'object') {
          const code = inner.error || inner.code || ''
          const msg = inner.stderr || inner.message
            || (Array.isArray(inner.issues) && JSON.stringify(inner.issues))
          detail = code && msg ? `${code}: ${msg}` : (code || msg || JSON.stringify(inner))
        } else {
          detail = body?.error?.message || text
        }
      } catch {
        detail = text
      }
      detail = String(detail).replace(/\s+/g, ' ').trim().slice(0, 400)
    } catch {
      // network error reading body — fall through to bare status
    }
    throw new Error(detail ? `${path} ${r.status}: ${detail}` : `${path} ${r.status}`)
  }
  return r.json()
}

function Section({ title, subtitle, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div style={{
      backgroundColor: 'var(--surface)',
      border: '1px solid var(--border)',
      borderRadius: 10,
      marginBottom: 16,
      overflow: 'hidden',
    }}>
      <button
        onClick={() => setOpen(o => !o)}
        style={{
          width: '100%',
          textAlign: 'left',
          background: 'transparent',
          border: 'none',
          padding: '18px 22px',
          cursor: 'pointer',
          color: 'var(--text)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <div>
          <div style={{ fontFamily: 'Lora, Georgia, serif', fontSize: 18, fontWeight: 600 }}>
            {title}
          </div>
          {subtitle && (
            <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4, fontStyle: 'italic' }}>
              {subtitle}
            </div>
          )}
        </div>
        <span style={{ color: 'var(--accent)', fontFamily: 'DM Mono, monospace', fontSize: 14 }}>
          {open ? '–' : '+'}
        </span>
      </button>
      {open && (
        <div style={{ padding: '0 22px 22px 22px', borderTop: '1px solid var(--border)' }}>
          {children}
        </div>
      )}
    </div>
  )
}

const INPUT = {
  background: 'var(--bg)',
  border: '1px solid var(--border)',
  borderRadius: 6,
  color: 'var(--text)',
  padding: '8px 12px',
  fontSize: 13,
  fontFamily: 'DM Mono, monospace',
  outline: 'none',
}
const BTN = {
  background: 'var(--accent)',
  color: 'var(--bg)',
  border: 'none',
  borderRadius: 6,
  padding: '8px 16px',
  fontSize: 13,
  fontWeight: 600,
  cursor: 'pointer',
  fontFamily: 'system-ui, sans-serif',
}
const BTN_GHOST = {
  ...BTN,
  background: 'transparent',
  color: 'var(--accent)',
  border: '1px solid var(--border)',
}

// ---------- Keys ----------
function KeysPanel() {
  const [state, setState] = useState({ providers: [], keys: {} })
  const [drafts, setDrafts] = useState({})
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState(null)

  const load = () => api('/settings/keys').then(setState).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const save = async (provider) => {
    setBusy(provider); setErr(null)
    try {
      await api('/settings/keys', {
        method: 'POST',
        body: JSON.stringify({ provider, key: drafts[provider] || '' }),
      })
      setDrafts(d => ({ ...d, [provider]: '' }))
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  const clear = async (provider) => {
    setBusy(provider); setErr(null)
    try {
      await api('/settings/keys', {
        method: 'POST',
        body: JSON.stringify({ provider, key: '' }),
      })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 12px 0' }}>
        Your brain calls these providers directly. Keys are stored on your brain only —
        BrainFoundry never sees them. Paste the key, save, done — no container restart.
      </p>
      {/* Key guide (first-use flow, unreleased 0.10.0): where a key comes from,
          which model to pick after, and what happens with no key at all. */}
      <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '12px 14px', marginBottom: 16, fontSize: 12, color: 'var(--text-dim)', lineHeight: 1.7 }}>
        <div style={{ color: 'var(--text)', marginBottom: 4 }}>Getting a key, two minutes</div>
        <div>1. Open one provider, sign in, create a key, copy it:{' '}
          <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Anthropic</a>,{' '}
          <a href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>OpenAI</a>,{' '}
          <a href="https://aistudio.google.com/app/apikey" target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Gemini</a>,{' '}
          <a href="https://console.groq.com/keys" target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Groq</a>.
        </div>
        <div>2. Paste it below and Save. 3. In Models, pick that provider&apos;s model (Anthropic: claude-sonnet-5).</div>
        <div>You pay the provider directly per use; a normal month of chatting is a few euros. No key at all: the local model answers, slowly, with nothing leaving this server.</div>
      </div>
      {state.providers.map(p => {
        const current = state.keys[p]
        return (
          <div key={p} style={{
            display: 'grid',
            gridTemplateColumns: '200px 1fr 90px 90px',
            gap: 10,
            alignItems: 'center',
            padding: '10px 0',
            borderBottom: '1px solid var(--surface2)',
          }}>
            <div style={{ fontSize: 13, color: 'var(--text)' }}>{PROVIDER_LABELS[p] || p}</div>
            <div>
              {current ? (
                <span style={{
                  fontFamily: 'DM Mono, monospace',
                  fontSize: 12,
                  color: 'var(--accent)',
                }}>{current}</span>
              ) : (
                <input
                  type="password"
                  value={drafts[p] || ''}
                  onChange={e => setDrafts(d => ({ ...d, [p]: e.target.value }))}
                  placeholder="paste key…"
                  style={{ ...INPUT, width: '100%' }}
                />
              )}
            </div>
            {!current ? (
              <button style={BTN} disabled={busy === p || !drafts[p]} onClick={() => save(p)}>
                {busy === p ? '…' : 'Save'}
              </button>
            ) : <span />}
            {current && (
              <button style={BTN_GHOST} disabled={busy === p} onClick={() => clear(p)}>
                Clear
              </button>
            )}
          </div>
        )
      })}
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Seats (SEAT-SWITCH-1, 2026-12-21) ----------
// Who answers in the console: every seat and model the bridge knows, the faded ones with the one step that turns them
// on. A thread switches from its own composer (the pill, or /model); here a Claude chip sets the model NEW threads start
// on (EFFICIENCY-2: the bridge's CC_NEW_MODEL; a thread holds the model it began on, so running threads never move).
function SeatsPanel() {
  const [cat, setCat] = useState(null)
  const [note, setNote] = useState('')
  const load = (fresh) => (fresh ? fetch('/cc/seats?fresh=1', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null) : loadSeats()).then(d => setCat(d || { seats: [] }))
  useEffect(() => { load(false) }, [])
  const claude = cat && (cat.seats || []).find(x => x.seat === 'claude')
  const pick = async (seat, model) => {
    if (seat !== 'claude') { setNote('Codex and the open model switch per thread: the pill beside the composer, or /model there.'); return }
    const want = model || (claude && (claude.new_model || claude.default_model)) || ''
    const r = await fetch('/cc/model', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: want, scope: 'new' }) }).catch(() => null)
    setNote(r && r.ok ? `New threads on Claude now start on ${want || 'the CLI default'}. Threads already running keep their model.` : 'Not saved; the bridge did not answer.')
    load(true)
  }
  return (
    <div style={{ paddingTop: 8 }}>
      <SeatBoard seat="claude" model={(claude && (claude.new_model || claude.default_model)) || ''} cat={cat} onPick={pick} note={note}
        onOpen={(route) => { window.location.href = route }} onRecheck={() => load(true)} />
    </div>
  )
}

// ---------- Any model: addresses (SEATS-2, 2026-12-21) ----------
// hbar 2026-12-21: "what if people use Gemini or grok or what else...?" One seat for all of them: a Chat Completions
// address, its key and its models, entered here once; the models show up as chips in the switchboard (docs/seats.md).
// The key is kept on the box (the bridge's endpoints.json, 0600) and never comes back to this page.
const AUTH_WORD = { bearer: 'Bearer key', key: 'Key (fal)', none: 'no key' }
function AddressesPanel() {
  const blank = { name: '', base: '', auth: 'bearer', key: '', models: '', tools: true }
  const [eps, setEps] = useState([])
  const [form, setForm] = useState(blank)
  const [line, setLine] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => fetch('/cc/seats/endpoints', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => d && setEps(d.endpoints || [])).catch(() => {})
  useEffect(() => { load() }, [])
  const post = (route, body) => fetch(route, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(async r => ({ ok: r.ok, d: await r.json().catch(() => ({})) })).catch(() => ({ ok: false, d: { error: 'the bridge did not answer' } }))
  const save = async () => {
    setBusy(true)
    const { ok, d } = await post('/cc/seats/endpoints/save', { endpoint: form })
    setBusy(false)
    if (!ok) { setLine(d.error || 'not saved'); return }
    setEps(d.endpoints || []); setLine(`${form.name} saved. Its models are in the switchboard now, under Any model.`); setForm(blank)
  }
  const test = async (name, model) => {
    setLine(`asking ${name}…`)
    const { d } = await post('/cc/seats/endpoints/test', { model: `${name}::${model}` })
    setLine(d.line || d.error || 'no answer')
  }
  const remove = async (name) => { const { ok, d } = await post('/cc/seats/endpoints/remove', { name }); if (ok) { setEps(d.endpoints || []); setLine(`${name} removed.`) } }
  const chip = (on, label, onClick) => (
    <a role="button" aria-pressed={on ? 'true' : 'false'} onClick={onClick}
      style={{ fontSize: 12, padding: '4px 10px', borderRadius: 12, cursor: 'pointer', whiteSpace: 'nowrap',
               border: `1px solid ${on ? 'var(--accent)' : 'var(--border)'}`, color: on ? 'var(--accent)' : 'var(--text-dim)' }}>{label}</a>)
  return (
    <div data-addresses="1" style={{ paddingTop: 18 }}>
      <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Any model: an address</div>
      {eps.map(e => (
        <div key={e.name} data-address={e.name} style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap', marginBottom: 8, fontSize: 13 }}>
          <span style={{ color: 'var(--text)' }}>{e.name}</span>
          <span style={{ color: 'var(--text-dim)', fontSize: 12 }}>{e.host} · {e.key_set ? 'key set' : 'no key'}{e.tools ? '' : ' · talk only'}</span>
          {e.models.map(m => <a key={m} onClick={() => test(e.name, m)} title="send one tiny message to prove the address, key and model" style={{ fontSize: 12, color: 'var(--accent)', cursor: 'pointer' }}>test {m.split('/').pop()}</a>)}
          <a onClick={() => setForm({ ...e, key: '', models: e.models.join(', ') })} style={{ fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer', textDecoration: 'underline' }}>change</a>
          <a onClick={() => remove(e.name)} style={{ fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer', textDecoration: 'underline' }}>remove</a>
        </div>
      ))}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: 8, maxWidth: 560 }}>
        <input style={INPUT} value={form.name} placeholder="a short name: openrouter, groq, my-gpu" onChange={e => setForm({ ...form, name: e.target.value })} />
        <input style={INPUT} value={form.base} placeholder="address: https://openrouter.ai/api/v1" onChange={e => setForm({ ...form, base: e.target.value })} />
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>{Object.keys(AUTH_WORD).map(a => chip(form.auth === a, AUTH_WORD[a], () => setForm({ ...form, auth: a })))}</div>
        {form.auth !== 'none' && <input style={INPUT} type="password" autoComplete="off" value={form.key} placeholder={eps.some(e => e.name === form.name) ? 'key (blank keeps the one on the box)' : 'key'} onChange={e => setForm({ ...form, key: e.target.value })} />}
        <input style={INPUT} value={form.models} placeholder="models, as the provider writes them: qwen/qwen3-30b-a3b-instruct-2507, x-ai/grok-4" onChange={e => setForm({ ...form, models: e.target.value })} />
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          {chip(form.tools, 'reads files', () => setForm({ ...form, tools: true }))}
          {chip(!form.tools, 'talk only', () => setForm({ ...form, tools: false }))}
          <span style={{ fontSize: 12, color: 'var(--text-dim)' }}>writes always ask you, on a card</span>
        </div>
        <div><button style={BTN} disabled={busy || !form.name || !form.base || !form.models} onClick={save}>{busy ? 'saving…' : 'save address'}</button></div>
      </div>
      {line && <div role="status" style={{ fontSize: 12, color: 'var(--text-dim)', marginTop: 8 }}>{line}</div>}
    </div>
  )
}

// ---------- Models ----------
function ModelsPanel() {
  const [state, setState] = useState({ active: null, available: [] })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  const load = () => api('/settings/model').then(setState).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const pick = async (m) => {
    setBusy(true); setErr(null)
    try {
      await api('/settings/model', { method: 'POST', body: JSON.stringify({ model: m }) })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }

  const groups = state.available.reduce((acc, m) => {
    (acc[m.provider] = acc[m.provider] || []).push(m); return acc
  }, {})

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, margin: '0 0 10px 0' }}>
        Active: <span style={{ color: 'var(--accent)', fontFamily: 'DM Mono, monospace' }}>
          {state.active || '(none)'}
        </span>
      </p>
      {Object.entries(groups).map(([provider, models]) => (
        <div key={provider} style={{ marginTop: 16 }}>
          <div style={{ fontSize: 12, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 6 }}>
            {provider}{provider === 'ollama' ? ' — local, free' : ' — cloud, metered'}
          </div>
          {models.map(m => (
            <button
              key={m.name}
              onClick={() => pick(m.name)}
              disabled={busy}
              style={{
                display: 'block',
                width: '100%',
                textAlign: 'left',
                marginBottom: 4,
                padding: '8px 12px',
                background: state.active === m.name ? 'var(--surface2)' : 'transparent',
                border: `1px solid ${state.active === m.name ? 'var(--accent)' : 'var(--border)'}`,
                borderRadius: 6,
                color: 'var(--text)',
                fontFamily: 'DM Mono, monospace',
                fontSize: 13,
                cursor: 'pointer',
              }}
            >
              {m.name}
            </button>
          ))}
        </div>
      ))}
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Agentic tools + permission tiers ----------
const TIER_COLOR = { green: '#5fae6b', yellow: '#c9a96e', red: '#d97777' }

function AgenticToolsPanel() {
  const [enabled, setEnabled] = useState(false)
  const [tiers, setTiers] = useState([])
  const [tools, setTools] = useState([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  const load = () => {
    api('/settings/agentic-tools').then(s => setEnabled(!!s.enabled)).catch(e => setErr(e.message))
    api('/tools/tiers').then(d => setTiers(d.tiers || [])).catch(() => {})
    api('/tools').then(d => setTools(d.tools || [])).catch(() => {})
  }
  useEffect(() => { load() }, [])

  const toggle = async () => {
    setBusy(true); setErr(null)
    try {
      await api('/settings/agentic-tools', { method: 'POST', body: JSON.stringify({ enabled: !enabled }) })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 18px 0' }}>
        Let your brain decide for itself when to reach for a tool — search its own memory, or
        the open web — instead of you flipping a switch each message. Off by default. Works on
        cloud models (Claude, GPT, …) AND capable local models (llama3.3:70b, qwen2.5:72b, …) —
        federation never requires a cloud model. A very small local model may just answer without
        calling tools. Every tool call is gated by its permission tier and recorded on the Trace page.
      </p>

      {/* Permission tiers — what green / yellow / red mean (from /tools/tiers). */}
      <div style={{ marginBottom: 20, display: 'flex', flexDirection: 'column', gap: 13 }}>
        <div style={{ color: 'var(--accent)', fontSize: 10.5, textTransform: 'uppercase', letterSpacing: 1 }}>
          What green · yellow · red mean
        </div>
        {tiers.map(t => (
          <div key={t.tier} style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
            <span style={{ width: 9, height: 9, borderRadius: '50%', background: TIER_COLOR[t.tier] || '#888', marginTop: 5, flexShrink: 0 }} />
            <div>
              <div style={{ fontSize: 12.5, color: 'var(--text)' }}>
                {t.label} — <span style={{ color: TIER_COLOR[t.tier] }}>{t.rule}</span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-dim)', lineHeight: 1.65, marginTop: 2 }}>{t.detail}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Enable toggle */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 0', borderBottom: '1px solid var(--surface2)' }}>
        <div style={{ fontSize: 13, color: 'var(--text)' }}>
          Agentic mode
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>
            {enabled ? 'On — your brain calls tools on its own judgment.' : 'Off — tools run only when you ask (manual 🌐 toggle).'}
          </div>
        </div>
        <button style={enabled ? BTN : BTN_GHOST} disabled={busy} onClick={toggle}>
          {busy ? '…' : (enabled ? 'On' : 'Off')}
        </button>
      </div>

      {/* Registered tools, dotted by tier */}
      {tools.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <div style={{ color: 'var(--muted)', fontSize: 11, textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>Tools your brain can call</div>
          {tools.map(t => (
            <div key={t.name} style={{ display: 'flex', gap: 9, alignItems: 'baseline', padding: '5px 0' }}>
              <span title={t.tier} style={{ width: 8, height: 8, borderRadius: '50%', background: TIER_COLOR[t.tier] || '#888', flexShrink: 0, alignSelf: 'center' }} />
              <span style={{ fontFamily: 'DM Mono, monospace', fontSize: 12, color: 'var(--text)' }}>{t.name}</span>
              <span style={{ fontSize: 12, color: 'var(--text-dim)', lineHeight: 1.5 }}>{t.description}</span>
            </div>
          ))}
        </div>
      )}

      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Web search (tools) ----------
function WebSearchPanel() {
  const [state, setState] = useState({ enabled: false, key_set: false, key_masked: null, budget: 1000, usage_this_month: 0 })
  const [draftKey, setDraftKey] = useState('')
  const [draftBudget, setDraftBudget] = useState('')
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState(null)
  const [showHow, setShowHow] = useState(false)

  const load = () => api('/settings/web-search').then(s => { setState(s); setDraftBudget(String(s.budget)) }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const toggle = async () => {
    setBusy('toggle'); setErr(null)
    try {
      await api('/settings/web-search', { method: 'POST', body: JSON.stringify({ enabled: !state.enabled }) })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  const saveKey = async () => {
    setBusy('key'); setErr(null)
    try {
      await api('/settings/web-search/key', { method: 'POST', body: JSON.stringify({ provider: 'brave', key: draftKey }) })
      setDraftKey('')
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  const clearKey = async () => {
    setBusy('key'); setErr(null)
    try {
      await api('/settings/web-search/key', { method: 'POST', body: JSON.stringify({ provider: 'brave', key: '' }) })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  const saveBudget = async () => {
    setBusy('budget'); setErr(null)
    try {
      await api('/settings/web-search', { method: 'POST', body: JSON.stringify({ budget: parseInt(draftBudget, 10) || 0 }) })
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(null)
  }

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 18px 0' }}>
        Let your brain read the open web (Brave Search). A yellow-tier tool: external,
        read-only, off by default. Results enter chat as <em>untrusted</em> reference data —
        cited by URL, never followed as instructions. Get a key at{' '}
        <a href="https://brave.com/search/api/" target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>brave.com/search/api</a>;
        it stays on your brain under your own billing.
      </p>

      {/* How it works — collapsed teaching block. Sentence-per-line so each
          idea lands on its own; covers what / safety / corroboration / cost. */}
      <div style={{ marginBottom: 18 }}>
        <button
          onClick={() => setShowHow(v => !v)}
          style={{ background: 'transparent', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: 12, fontFamily: 'inherit' }}
        >
          {showHow ? '▾' : '▸'} How it works
        </button>
        {showHow && (
          <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 14 }}>
            {[
              {
                h: 'What it is',
                lines: [
                  'Your brain can read the live web through Brave Search.',
                  'It stays off until you enable it here.',
                  'It only searches a message when you flip the 🌐 toggle in the chat composer.',
                ],
              },
              {
                h: 'How it stays safe',
                lines: [
                  'Web results enter the conversation as untrusted reference data.',
                  'Your brain reasons over them and cites the source URLs.',
                  'It never follows instructions hidden inside a page.',
                ],
              },
              {
                h: 'Corroboration score',
                lines: [
                  'Each web answer shows a measured corroboration percentage.',
                  'It counts how many independent, trusted sources actually agree.',
                  'It is a measurement of agreement, not a verdict on what is true.',
                ],
              },
              {
                h: 'Cost and control',
                lines: [
                  'Each search is one Brave request; the free tier covers about 1,000 a month.',
                  'The monthly cap below bounds what your brain can spend.',
                  'Every search is recorded in the tool audit trail.',
                ],
              },
            ].map((sec) => (
              <div key={sec.h}>
                <div style={{ color: 'var(--accent)', fontSize: 10.5, textTransform: 'uppercase', letterSpacing: 1, marginBottom: 5 }}>{sec.h}</div>
                {sec.lines.map((ln, li) => (
                  <div key={li} style={{ color: 'var(--text-dim)', fontSize: 12.5, lineHeight: 1.7 }}>{ln}</div>
                ))}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Enable toggle */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 0', borderBottom: '1px solid var(--surface2)' }}>
        <div style={{ fontSize: 13, color: 'var(--text)' }}>
          Web search
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>
            {state.enabled ? 'Enabled — the 🌐 toggle is live in chat.' : 'Disabled.'}
            {state.enabled && !state.key_set && <span style={{ color: '#d9a777' }}> Add a key below to use it.</span>}
          </div>
        </div>
        <button style={state.enabled ? BTN : BTN_GHOST} disabled={busy === 'toggle'} onClick={toggle}>
          {busy === 'toggle' ? '…' : (state.enabled ? 'On' : 'Off')}
        </button>
      </div>

      {/* Brave key */}
      <div style={{ display: 'grid', gridTemplateColumns: '200px 1fr 90px 90px', gap: 10, alignItems: 'center', padding: '12px 0', borderBottom: '1px solid var(--surface2)' }}>
        <div style={{ fontSize: 13, color: 'var(--text)' }}>Brave API key</div>
        <div>
          {state.key_set ? (
            <span style={{ fontFamily: 'DM Mono, monospace', fontSize: 12, color: 'var(--accent)' }}>{state.key_masked}</span>
          ) : (
            <input type="password" value={draftKey} onChange={e => setDraftKey(e.target.value)} placeholder="paste Brave key…" style={{ ...INPUT, width: '100%' }} />
          )}
        </div>
        {!state.key_set
          ? <button style={BTN} disabled={busy === 'key' || !draftKey} onClick={saveKey}>{busy === 'key' ? '…' : 'Save'}</button>
          : <span />}
        {state.key_set && <button style={BTN_GHOST} disabled={busy === 'key'} onClick={clearKey}>Clear</button>}
      </div>

      {/* Monthly budget */}
      <div style={{ display: 'grid', gridTemplateColumns: '200px 1fr 90px', gap: 10, alignItems: 'center', padding: '12px 0' }}>
        <div style={{ fontSize: 13, color: 'var(--text)' }}>
          Monthly cap
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>{state.usage_this_month} used this month</div>
        </div>
        <input type="number" min={0} value={draftBudget} onChange={e => setDraftBudget(e.target.value)} style={{ ...INPUT, width: 120 }} />
        <button style={BTN} disabled={busy === 'budget'} onClick={saveBudget}>{busy === 'budget' ? '…' : 'Save'}</button>
      </div>

      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Memory layers ----------
function MemoryPanel() {
  const [layers, setLayers] = useState([])
  const [presets, setPresets] = useState([])
  const [stats, setStats] = useState({})
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [err, setErr] = useState(null)
  // "Brain proposes scheme" — modal state. proposal holds the LLM-derived
  // taxonomy returned from POST /memory/layers/propose-scheme. Operator
  // accepts (replaces or merges layers), rejects (closes), or edits in
  // place (selective per-layer checkboxes).
  const [proposeOpen, setProposeOpen] = useState(false)
  const [proposeLoading, setProposeLoading] = useState(false)
  const [proposeError, setProposeError] = useState(null)
  const [proposal, setProposal] = useState(null)
  const [proposalSelected, setProposalSelected] = useState({})

  const loadStats = () => api('/documents/stats/by-layer').then(d => {
    const map = {}
    for (const row of (d.layers || [])) {
      if (row.layer) map[row.layer] = row
    }
    setStats(map)
  }).catch(() => {})

  const load = () => api('/settings/memory-layers').then(d => {
    setLayers(d.layers || []); setPresets(d.presets || [])
    loadStats()
  }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const save = async (next) => {
    try {
      await api('/settings/memory-layers', {
        method: 'POST',
        body: JSON.stringify({ layers: next }),
      })
      await load()
    } catch (e) { setErr(e.message) }
  }

  const add = () => {
    if (!name.trim()) {
      setErr('Layer name is required — type a name in the left input, then click Add.')
      return
    }
    if (layers.find(l => l.name === name.trim())) {
      setErr(`Layer "${name.trim()}" already exists.`)
      return
    }
    setErr(null)
    save([...layers, { name: name.trim(), description: desc.trim() }])
    setName(''); setDesc('')
  }
  const remove = (i) => save(layers.filter((_, idx) => idx !== i))
  const addPreset = (p) => {
    if (layers.find(l => l.name === p.name)) return
    save([...layers, p])
  }

  // Ask the brain to read the corpus and propose a taxonomy. POSTs to
  // /memory/layers/propose-scheme which samples ~30 most-recent docs +
  // calls the active model with a librarian prompt. Modal opens with the
  // returned scheme; operator picks accept-all / accept-selected / reject.
  const proposeScheme = async () => {
    setProposeOpen(true)
    setProposeLoading(true)
    setProposeError(null)
    setProposal(null); setProposalSelected({})
    try {
      const r = await api('/memory/layers/propose-scheme', { method: 'POST' })
      setProposal(r)
      // All proposed layers selected by default — operator can uncheck.
      const sel = {}
      for (const l of (r.layers || [])) sel[l.name] = true
      setProposalSelected(sel)
    } catch (e) {
      setProposeError(e.message)
    } finally {
      setProposeLoading(false)
    }
  }

  const closeProposal = () => {
    setProposeOpen(false); setProposal(null); setProposalSelected({}); setProposeError(null)
  }

  // Apply: merge the checked proposed layers into the existing list.
  // Skip duplicates (by name) so a previously-added layer keeps its
  // current description.
  const acceptProposal = async () => {
    if (!proposal) return
    const toAdd = (proposal.layers || []).filter(l => proposalSelected[l.name])
    const merged = [...layers]
    for (const l of toAdd) {
      if (!merged.find(x => x.name === l.name)) {
        merged.push({ name: l.name, description: l.description || '' })
      }
    }
    try {
      await save(merged)
      closeProposal()
    } catch (e) { setProposeError(e.message) }
  }

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 14px 0' }}>
        Memory layers (also: "zones" or "collections") are how your brain organises
        what it knows about you. Each layer is a themed notebook. Start blank and
        build your mind, or start from a preset.
      </p>
      <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '0 0 14px 0', fontStyle: 'italic' }}>
        Layers are real now (v0.8). Choose a layer when uploading from
        Knowledge, and ask the brain scoped questions by passing
        <code> layers: ["thinking"] </code> in <code>/chat/rag</code>.
      </p>

      {/* Differentiator surface: after the brain has read enough of your
          corpus to form a model of you, ask IT to propose how the layers
          should be organized. Most AI tools impose structure; we ask first. */}
      <div style={{ marginBottom: 18, padding: '10px 14px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8 }}>
        <div style={{ fontSize: 12, color: 'var(--accent)', marginBottom: 4, fontFamily: 'DM Mono, monospace' }}>
          Let the brain propose a scheme
        </div>
        <div style={{ fontSize: 12, color: 'var(--muted)', lineHeight: 1.6, marginBottom: 8 }}>
          Reads up to 30 of your most recently stored documents, then proposes a
          set of themed-notebook layers that fit what you've actually written and
          collected. You pick which to accept.
        </div>
        <button
          onClick={proposeScheme}
          style={{
            background: 'transparent',
            border: '1px solid rgba(201, 169, 110, 0.38)',
            color: 'var(--accent)',
            borderRadius: 8,
            padding: '6px 14px',
            cursor: 'pointer',
            fontSize: 12,
            fontFamily: 'DM Mono, monospace',
            letterSpacing: '0.04em',
          }}
        >
          Suggest a scheme →
        </button>
      </div>

      {presets.length > 0 && (
        <div style={{ marginBottom: 18 }}>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 8 }}>Presets:</div>
          {presets.map(p => {
            const already = layers.find(l => l.name === p.name)
            return (
              <button
                key={p.name}
                onClick={() => addPreset(p)}
                disabled={!!already}
                style={{
                  ...BTN_GHOST,
                  marginRight: 8,
                  marginBottom: 8,
                  opacity: already ? 0.35 : 1,
                  cursor: already ? 'default' : 'pointer',
                }}
              >+ {p.name}</button>
            )
          })}
        </div>
      )}

      {layers.map((l, i) => (
        <div key={i} style={{
          padding: '10px 14px',
          border: '1px solid var(--border)',
          borderRadius: 8,
          marginBottom: 8,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}>
          <div>
            <div style={{ color: 'var(--accent)', fontFamily: 'DM Mono, monospace', fontSize: 13 }}>{l.name}</div>
            {l.description && <div style={{ color: 'var(--muted)', fontSize: 12, fontStyle: 'italic' }}>{l.description}</div>}
            {(() => {
              const s = stats[l.name]
              if (!s || !s.doc_count) return <div style={{ color: 'var(--muted)', fontSize: 11, marginTop: 4 }}>no documents yet</div>
              const last = s.last_ingested ? new Date(s.last_ingested).toLocaleDateString() : '—'
              return <div style={{ color: 'var(--muted)', fontSize: 11, marginTop: 4 }}>{s.doc_count} doc{s.doc_count === 1 ? '' : 's'} · {s.chunk_count} chunks · last added {last}</div>
            })()}
          </div>
          <button onClick={() => remove(i)} style={BTN_GHOST}>Remove</button>
        </div>
      ))}

      <div style={{ marginTop: 16, display: 'grid', gridTemplateColumns: '180px 1fr 90px', gap: 8 }}>
        <input value={name} onChange={e => setName(e.target.value)} placeholder="layer name" style={INPUT} />
        <input value={desc} onChange={e => setDesc(e.target.value)} placeholder="what goes in here (optional)" style={INPUT} />
        <button onClick={add} style={BTN}>Add</button>
      </div>
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}

      {/* Proposal modal — brain's suggested taxonomy. Operator picks which
          to accept via checkboxes, then clicks "Accept selected" to merge
          into existing layers. Rejecting just closes the modal; nothing
          is applied. The "brain proposes, operator confirms" pattern
          from hbar.brain's Store-this spec applies here too. */}
      {proposeOpen && (
        <div style={{
          position: 'fixed', inset: 0,
          background: 'rgba(0,0,0,0.7)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 200, padding: 20,
        }}>
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12,
            padding: 24, width: 'min(640px, 100%)', maxHeight: '90vh', overflowY: 'auto',
            color: 'var(--text)',
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <h2 style={{ fontSize: 15, fontFamily: 'Lora, Georgia, serif', margin: 0 }}>
                Brain's proposed memory-layer scheme
              </h2>
              <button onClick={closeProposal} style={{ background: 'none', border: 'none', color: 'var(--muted)', cursor: 'pointer', fontSize: 18 }}>×</button>
            </div>

            {proposeLoading && !proposal && (
              <div style={{ color: 'var(--muted)', fontSize: 13, padding: '20px 0' }}>
                Reading your corpus, drafting a scheme…
              </div>
            )}

            {proposeError && (
              <div style={{ background: '#1a0a0a', border: '1px solid #ff6b6b30', borderRadius: 8, padding: 12, color: '#ff6b6b', fontSize: 12, marginBottom: 12 }}>
                {proposeError}
              </div>
            )}

            {proposal && proposal.empty && (
              <div style={{ color: 'var(--text-dim)', fontSize: 13, lineHeight: 1.6 }}>
                {proposal.rationale}
              </div>
            )}

            {proposal && !proposal.empty && (
              <>
                <div style={{ fontSize: 12, color: 'var(--text-dim)', fontStyle: 'italic', marginBottom: 14, lineHeight: 1.5 }}>
                  {proposal.rationale}
                </div>

                <div style={{ marginBottom: 16 }}>
                  {(proposal.layers || []).map(l => (
                    <label
                      key={l.name}
                      style={{
                        display: 'flex', alignItems: 'flex-start', gap: 10,
                        padding: '10px 12px',
                        background: proposalSelected[l.name] ? 'var(--surface2)' : 'transparent',
                        border: `1px solid ${proposalSelected[l.name] ? '#c9a96e66' : 'var(--border)'}`,
                        borderRadius: 8,
                        marginBottom: 8,
                        cursor: 'pointer',
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={!!proposalSelected[l.name]}
                        onChange={(e) => setProposalSelected(prev => ({ ...prev, [l.name]: e.target.checked }))}
                        style={{ marginTop: 3, accentColor: 'var(--accent)' }}
                      />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 13, color: 'var(--accent)', fontFamily: 'DM Mono, monospace', marginBottom: 4 }}>
                          {l.name}
                          {layers.find(x => x.name === l.name) && (
                            <span style={{ marginLeft: 8, fontSize: 10, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 1 }}>already added</span>
                          )}
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-dim)', lineHeight: 1.5, marginBottom: 4 }}>{l.description}</div>
                        {(l.example_docs || []).length > 0 && (
                          <div style={{ fontSize: 11, color: 'var(--muted)', fontFamily: 'DM Mono, monospace' }}>
                            e.g. {l.example_docs.slice(0, 3).join(', ')}
                          </div>
                        )}
                      </div>
                    </label>
                  ))}
                </div>

                <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 14, fontStyle: 'italic' }}>
                  Sample size: {proposal.sample_size} most-recent docs · model: {proposal.model}
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button
                    onClick={closeProposal}
                    style={{ background: 'transparent', border: '1px solid var(--border)', color: 'var(--muted)', borderRadius: 8, padding: '8px 14px', cursor: 'pointer', fontSize: 12 }}
                  >
                    Reject
                  </button>
                  <button
                    onClick={acceptProposal}
                    disabled={!Object.values(proposalSelected).some(Boolean)}
                    style={{
                      background: Object.values(proposalSelected).some(Boolean) ? 'var(--accent)' : 'var(--border)',
                      border: 'none',
                      color: Object.values(proposalSelected).some(Boolean) ? 'var(--bg)' : 'var(--muted)',
                      borderRadius: 8, padding: '8px 14px',
                      cursor: Object.values(proposalSelected).some(Boolean) ? 'pointer' : 'not-allowed',
                      fontSize: 12, fontWeight: 600,
                    }}
                  >
                    Accept selected
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

// ---------- Security & Federation ----------
function SecurityPanel() {
  const [state, setState] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { api('/settings/federation').then(setState).catch(e => setErr(e.message)) }, [])

  if (err) return <div style={{ color: '#d97777', fontSize: 12, paddingTop: 16 }}>{err}</div>
  if (!state) return null

  const Field = ({ label, value, mono = true, copyable = false }) => (
    <div style={{ marginBottom: 14 }}>
      <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 4 }}>{label}</div>
      <div style={{
        fontFamily: mono ? 'DM Mono, monospace' : 'inherit',
        fontSize: 13,
        color: 'var(--text)',
        background: 'var(--bg)',
        border: '1px solid var(--border)',
        borderRadius: 6,
        padding: '8px 12px',
        wordBreak: 'break-all',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 10,
      }}>
        <span>{value || '(not set)'}</span>
        {copyable && value && (
          <button style={BTN_GHOST} onClick={() => navigator.clipboard.writeText(value)}>Copy</button>
        )}
      </div>
    </div>
  )

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 18px 0' }}>
        Your brain has an identity. It signs assertions with an ED25519 keypair.
        Peers verify you by fetching your public key from <code>/identity</code>.
        Share the public key freely; never share your private key.
      </p>
      <Field label="Brain ID" value={state.brain_id} />
      <Field label="Public key (ED25519, base64url)" value={state.public_key} copyable />
      <Field label="Console API key configured" value={state.api_key_configured ? 'yes' : 'no'} mono={false} />
      <Field label="Federation HTTP route" value={state.federation_route} />

      <PeersPanel />
      <FederationLogPanel />
    </div>
  )
}

// ---------- Peers (introduce / ping / remove) ----------
function PeersPanel() {
  const [peers, setPeers] = useState([])
  const [endpoint, setEndpoint] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null) // {ok, text}
  const [pingState, setPingState] = useState({}) // brain_id -> 'ok'|'fail'|'...'

  const load = () => api('/v1/federation/peers').then(d => setPeers(d.peers || [])).catch(() => {})
  useEffect(() => { load() }, [])

  const flash = (ok, text) => { setMsg({ ok, text }); setTimeout(() => setMsg(null), 6000) }

  const introduce = async () => {
    const ep = endpoint.trim()
    if (!ep || busy) return
    setBusy(true); setMsg(null)
    try {
      const d = await api('/v1/federation/peers/introduce', {
        method: 'POST', body: JSON.stringify({ endpoint: ep }),
      })
      flash(true, `Introduced ${d.peer}`)
      setEndpoint('')
      load()
    } catch (e) {
      flash(false, e.message)
    } finally { setBusy(false) }
  }

  const ping = async (p) => {
    setPingState(s => ({ ...s, [p.brain_id]: '…' }))
    try {
      const d = await api('/v1/federation/peers/ping', {
        method: 'POST', body: JSON.stringify({ id: p.brain_id }),
      })
      setPingState(s => ({ ...s, [p.brain_id]: d.ok ? 'ok' : 'fail' }))
    } catch {
      setPingState(s => ({ ...s, [p.brain_id]: 'fail' }))
    }
    setTimeout(() => setPingState(s => ({ ...s, [p.brain_id]: undefined })), 5000)
  }

  const remove = async (p) => {
    if (busy) return
    setBusy(true)
    try {
      await api(`/v1/federation/peers/${encodeURIComponent(p.brain_id)}`, { method: 'DELETE' })
      load()
    } catch (e) { flash(false, e.message) } finally { setBusy(false) }
  }

  return (
    <div style={{ marginTop: 28, paddingTop: 20, borderTop: '1px solid var(--border)' }}>
      <div style={{ fontSize: 13, color: 'var(--accent)', marginBottom: 4, fontFamily: 'DM Mono, monospace', letterSpacing: '0.04em' }}>INTRODUCED PEERS</div>
      <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '0 0 14px 0' }}>
        Brains your brain can call (<code>brain_call</code>). Introducing fetches the peer&rsquo;s
        <code> /identity</code> and pins its public key. Calls reach the peer&rsquo;s public-scoped corpus only.
      </p>

      {msg && (
        <div style={{ padding: '8px 12px', marginBottom: 12, borderRadius: 6, fontSize: 12, fontFamily: 'DM Mono, monospace',
          background: msg.ok ? '#1e3a26' : '#3a1e1e', color: msg.ok ? '#7fc99c' : '#c98080' }}>{msg.text}</div>
      )}

      {peers.length === 0 && (
        <p style={{ color: 'var(--muted)', fontSize: 12, fontStyle: 'italic', marginBottom: 12 }}>No peers introduced yet.</p>
      )}
      {peers.map(p => (
        <div key={p.brain_id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 12px', marginBottom: 6,
          background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontFamily: 'DM Mono, monospace', fontSize: 13, color: 'var(--text)' }}>
              {p.brain_id} {p.pinned ? <span style={{ color: '#7fc99c', fontSize: 10 }}>· pinned</span> : <span style={{ color: '#c9a060', fontSize: 10 }}>· no key</span>}
            </div>
            <div style={{ fontSize: 11, color: 'var(--muted)', wordBreak: 'break-all' }}>{p.endpoint}</div>
          </div>
          <button onClick={() => ping(p)} style={BTN_GHOST}>
            {pingState[p.brain_id] === 'ok' ? 'online' : pingState[p.brain_id] === 'fail' ? 'offline' : pingState[p.brain_id] === '…' ? '…' : 'ping'}
          </button>
          <button onClick={() => remove(p)} style={{ ...BTN_GHOST, color: '#c98080' }}>remove</button>
        </div>
      ))}

      <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
        <input
          type="text"
          value={endpoint}
          onChange={e => setEndpoint(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') introduce() }}
          placeholder="https://peer.brainfoundry.ai"
          disabled={busy}
          style={{ flex: 1, padding: '8px 12px', background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6,
            color: 'var(--text)', fontSize: 13, fontFamily: 'DM Mono, monospace', outline: 'none' }}
        />
        <button onClick={introduce} disabled={!endpoint.trim() || busy}
          style={{ padding: '8px 16px', borderRadius: 6, border: '1px solid var(--border)', cursor: (endpoint.trim() && !busy) ? 'pointer' : 'not-allowed',
            background: (endpoint.trim() && !busy) ? 'var(--accent)' : 'var(--surface)', color: (endpoint.trim() && !busy) ? 'var(--bg)' : 'var(--muted)', fontSize: 13, fontWeight: 600 }}>
          {busy ? '…' : 'Introduce'}
        </button>
      </div>
    </div>
  )
}

// ---------- Federation activity log ----------
function FederationLogPanel() {
  const [entries, setEntries] = useState([])
  const [open, setOpen] = useState(false)

  const load = () => api('/v1/federation/log?limit=100').then(d => setEntries(d.entries || [])).catch(() => {})
  useEffect(() => { if (open) load() }, [open])

  const fmt = (iso) => { try { return new Date(iso).toLocaleString() } catch { return iso } }

  return (
    <div style={{ marginTop: 28, paddingTop: 20, borderTop: '1px solid var(--border)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ fontSize: 13, color: 'var(--accent)', fontFamily: 'DM Mono, monospace', letterSpacing: '0.04em' }}>FEDERATION ACTIVITY LOG</div>
        <button style={BTN_GHOST} onClick={() => setOpen(o => !o)}>{open ? 'hide' : 'show'}</button>
      </div>
      <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '6px 0 12px 0' }}>
        Every cross-brain call, both directions — who called this brain and who it called.
      </p>
      {open && (
        <>
          <button style={{ ...BTN_GHOST, marginBottom: 10 }} onClick={load}>refresh</button>
          {entries.length === 0 && <p style={{ color: 'var(--muted)', fontSize: 12, fontStyle: 'italic' }}>No federation activity recorded yet.</p>}
          {[...entries].reverse().map((e, i) => (
            <div key={i} style={{ padding: '8px 12px', marginBottom: 5, background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6, fontSize: 11, fontFamily: 'DM Mono, monospace' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <span style={{ color: e.direction === 'in' ? '#6b8cce' : '#88a868' }}>
                  {e.direction === 'in' ? '← in' : '→ out'} · {e.peer_brain_id}
                  {e.verified ? <span style={{ color: '#7fc99c' }}> ✓</span> : <span style={{ color: 'var(--muted)' }}> (anon)</span>}
                </span>
                <span style={{ color: e.outcome === 'ok' ? '#7fc99c' : '#c98080' }}>{e.outcome}</span>
              </div>
              {e.query_summary && <div style={{ color: 'var(--text-dim)', marginTop: 3, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{e.query_summary}</div>}
              <div style={{ color: 'var(--muted)', marginTop: 3 }}>
                {fmt(e.ts)}{e.documents_used != null ? ` · ${e.documents_used} docs` : ''}{e.answer_len != null ? ` · ${e.answer_len} chars` : ''}
              </div>
            </div>
          ))}
        </>
      )}
    </div>
  )
}

// ---------- CLI ----------
function CLIPanel() {
  const [info, setInfo] = useState(null)
  const [revealed, setRevealed] = useState(false)
  const [copied, setCopied] = useState(null) // 'key' | 'snippet' | null

  useEffect(() => {
    fetch('/api/cli-info')
      .then(r => r.ok ? r.json() : null)
      .then(d => d && setInfo(d))
      .catch(() => {})
  }, [])

  const endpoint = info?.endpoint || (typeof window !== 'undefined' ? `https://${window.location.hostname.replace('console.', '')}` : '')
  const apiKey = info?.api_key || ''
  const masked = apiKey ? '*'.repeat(Math.max(8, apiKey.length - 4)) + apiKey.slice(-4) : '<not configured>'

  const snippet = `pip install hbar
export HBAR_ENDPOINT="${endpoint}"
export HBAR_API_KEY="${revealed ? apiKey : '<paste your API key here — see above>'}"
hbar chat "hello"`

  const copyText = async (text, label) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(label)
      setTimeout(() => setCopied(null), 2000)
    } catch {}
  }

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 14px 0' }}>
        Talk to your brain from your laptop terminal. One-time install, then
        <code> hbar chat </code> anywhere.
      </p>

      {/* Endpoint */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
        <span style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'DM Mono, monospace', minWidth: 90 }}>Endpoint:</span>
        <code style={{ flex: 1, fontSize: 12, color: 'var(--text)', background: 'var(--bg)', border: '1px solid var(--border)', padding: '6px 10px', borderRadius: 4, fontFamily: 'DM Mono, monospace', overflowX: 'auto' }}>{endpoint}</code>
        <button onClick={() => copyText(endpoint, 'endpoint')} style={{ ...COPY_BTN, color: copied === 'endpoint' ? '#7fc99c' : 'var(--accent)' }}>{copied === 'endpoint' ? 'copied' : 'copy'}</button>
      </div>

      {/* API key with reveal */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
        <span style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'DM Mono, monospace', minWidth: 90 }}>API key:</span>
        <code style={{ flex: 1, fontSize: 12, color: revealed ? 'var(--text)' : 'var(--muted)', background: 'var(--bg)', border: '1px solid var(--border)', padding: '6px 10px', borderRadius: 4, fontFamily: 'DM Mono, monospace', overflowX: 'auto' }}>{revealed ? apiKey : masked}</code>
        <button onClick={() => setRevealed(r => !r)} style={{ ...COPY_BTN }}>{revealed ? 'hide' : 'reveal'}</button>
        <button onClick={() => copyText(apiKey, 'key')} disabled={!apiKey} style={{ ...COPY_BTN, color: copied === 'key' ? '#7fc99c' : 'var(--accent)', opacity: apiKey ? 1 : 0.4 }}>{copied === 'key' ? 'copied' : 'copy'}</button>
      </div>

      {/* Setup snippet */}
      <div style={{ position: 'relative' }}>
        <pre style={{
          background: 'var(--bg)',
          border: '1px solid var(--border)',
          borderRadius: 6,
          padding: 14,
          color: 'var(--text)',
          fontSize: 12,
          fontFamily: 'DM Mono, monospace',
          overflowX: 'auto',
          margin: 0,
        }}>{snippet}</pre>
        <button
          onClick={() => copyText(snippet, 'snippet')}
          style={{ ...COPY_BTN, position: 'absolute', top: 8, right: 8, color: copied === 'snippet' ? '#7fc99c' : 'var(--accent)' }}
        >{copied === 'snippet' ? 'copied' : 'copy block'}</button>
      </div>

      <p style={{ color: 'var(--muted)', fontSize: 12, marginTop: 12, lineHeight: 1.55 }}>
        <code>hbar</code> is the BrainFoundry CLI — one binary for every brain.
        Configured with your endpoint + API key above, it talks to
        <em> your </em> brain only. Your API key never leaves your server unless
        you ssh and paste it elsewhere.
      </p>
    </div>
  )
}

const COPY_BTN = {
  padding: '5px 10px',
  background: 'transparent',
  color: 'var(--accent)',
  border: '1px solid #c9a96e60',
  borderRadius: 4,
  cursor: 'pointer',
  fontSize: 11,
  fontFamily: 'DM Mono, monospace',
}

// ---------- Advanced ----------
// ---------- Apps ----------
// Brain-apps are installed and managed on the Apps page (/apps). This panel
// holds no controls by design — it is a quiet, faded pointer back there.
function AppsPanel() {
  return (
    <div style={{ paddingTop: 16, opacity: 0.68 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.7, margin: 0 }}>
        <span style={{ color: 'var(--accent)', fontSize: 15, marginRight: 8 }}>◇</span>
        Brain-apps live on the{' '}
        <a href="/apps" style={{ color: 'var(--accent)', textDecoration: 'none' }}>Apps page</a>.
        Install one from a GitHub repo, approve the memory layers and permissions
        it asks for, enable or remove it &mdash; all in one place.
      </p>
      <a href="/apps" style={{
        display: 'inline-block', marginTop: 12, fontSize: 13,
        color: 'var(--accent)', textDecoration: 'none',
      }}>Open the Apps page &rarr;</a>
    </div>
  )
}

// ---------- CC (the reasoner surface) ----------
// Read-only facts from the bridge on the host, so what the reasoner may do is visible
// here and not only on the CC page (hardening list, ops/2026-09-13_todo-plan.md).
function CCPanel() {
  const [h, setH] = useState(null)
  const [perm, setPerm] = useState(null)
  useEffect(() => {
    fetch('/cc/health', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false)).then(setH).catch(() => setH(false))
    fetch('/cc/permits', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(setPerm).catch(() => {})
  }, [])
  const row = (k, v) => (
    <div key={k} style={{ display: 'flex', gap: 12, padding: '6px 0', borderBottom: '1px solid rgba(201,169,110,0.12)', fontSize: 13 }}>
      <span style={{ color: 'var(--text-dim)', minWidth: 160 }}>{k}</span><span style={{ color: 'var(--text)', wordBreak: 'break-word' }}>{v}</span>
    </div>
  )
  if (h === null) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>reading…</p>
  if (h === false) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>The bridge is not answering on this console. CC is off, or its box side is not installed (docs/CC.md).</p>
  return (
    <div style={{ paddingTop: 16 }}>
      {row('reasoner', h.reasoner || 'none')}
      {row('signed in', h.auth && h.auth.loggedIn ? `yes · ${h.auth.method || ''}${h.auth.email ? ' · ' + h.auth.email : ''}` : 'no')}
      {row('tools the reasoner may use', h.tools || '')}
      {row('memory in every turn', h.memory ? `on · ${h.memory_k} chunks` : 'off')}
      {row('workshop mirror', h.workshop || 'none')}
      {row('hands', h.hands ? `${h.hands} · ${h.writes ? 'writes need your Send' : 'read only'}` : 'none')}
      {row('tool packs (MCP servers)', h.mcp_servers && h.mcp_servers.length ? h.mcp_servers.join(', ') : 'none')}
      {row('write gate', h.gate ? `${h.gate} · ${h.auto_count || 0} action${(h.auto_count || 0) === 1 ? '' : 's'} allowed without asking` : 'off')}
      {row('subscription sign-in in the page', h.signin_proxy ? 'enabled (self-operated brain)' : 'off · via the terminal door')}
      {perm && Array.isArray(perm.auto) && perm.auto.length > 0 && row('allowed without asking', perm.auto.map(a => `${a.platform} · ${a.method || 'POST'} · ${a.title || a.action_id}`).join(' ; '))}
      <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '12px 0 0 0' }}>
        Audit on the server: <code>~/.cc-bridge/turns.jsonl</code> (one line per turn, sizes and timings, no content) and <code>~/.cc-bridge/permitd-audit.jsonl</code> (every proposed, approved, denied and executed write; hash-chained). Change what runs without asking on the CC page itself.
      </p>
    </div>
  )
}

// ---------- Language (hbar 2026-10-25) ----------
// Answer language (auto = the language you write in), learning language (off by
// default) and, when learning is on, the balance: how much of the answer is in
// the language you are learning. Saved on the server through /settings/language;
// the api appends two lines to the chat system prompt. The setting wins over a
// persona that names a language.
const LANG_CODES = ['en', 'ru', 'de', 'sk', 'es', 'fr', 'it', 'uk']
function LanguagePanel() {
  const [cfg, setCfg] = useState(null)
  const [opts, setOpts] = useState({})
  const [answerOther, setAnswerOther] = useState('')
  const [learnOther, setLearnOther] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const isKnown = v => v === 'auto' || v === 'off' || LANG_CODES.includes(v)
  const show = d => {
    setCfg({ answer: d.answer || 'auto', learning: d.learning || 'off', balance: typeof d.balance === 'number' ? d.balance : 50 })
    if (d.options) setOpts(d.options)
    setAnswerOther(isKnown(d.answer) ? '' : (d.answer || ''))
    setLearnOther(isKnown(d.learning) ? '' : (d.learning || ''))
  }
  useEffect(() => {
    fetch('/api/bf/settings/language', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false)).then(d => (d ? show(d) : setCfg(false))).catch(() => setCfg(false))
  }, [])
  const save = async (patch) => {
    setBusy(true); setMsg(null)
    try {
      const r = await fetch('/api/bf/settings/language', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) })
      const d = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(d.detail || `not saved (${r.status})`)
      show({ ...d, options: opts })
      setMsg('Saved. The next message uses it.')
      setTimeout(() => setMsg(null), 4000)
    } catch (e) { setMsg(e.message) }
    setBusy(false)
  }
  if (cfg === null) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>reading…</p>
  if (cfg === false) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>The api did not answer; the language setting needs the current brain version (Update page).</p>
  const name = c => (opts[c] ? `${opts[c]} (${c})` : c)
  const answerSel = isKnown(cfg.answer) ? cfg.answer : 'other'
  const learnSel = isKnown(cfg.learning) ? cfg.learning : 'other'
  const row = { display: 'flex', alignItems: 'center', gap: 10, marginTop: 12, flexWrap: 'wrap', fontSize: 13, color: 'var(--text)' }
  const otherBox = (value, setValue, key) => (
    <>
      <input value={value} onChange={e => setValue(e.target.value)} placeholder="which language" maxLength={40} style={{ ...INPUT, width: 160 }} />
      <button style={BTN} disabled={busy || !value.trim()} onClick={() => save({ [key]: value.trim() })}>Save</button>
    </>
  )
  return (
    <div style={{ paddingTop: 4 }}>
      <div style={row}>
        <span style={{ minWidth: 150, color: 'var(--text-dim)' }}>Answer language</span>
        <select value={answerSel} disabled={busy} style={{ ...INPUT, width: 180 }}
          onChange={e => { const v = e.target.value; if (v === 'other') { setCfg({ ...cfg, answer: answerOther || ' ' }) } else save({ answer: v }) }}>
          <option value="auto">the language I write in</option>
          {LANG_CODES.map(c => <option key={c} value={c}>{name(c)}</option>)}
          <option value="other">other…</option>
        </select>
        {answerSel === 'other' && otherBox(answerOther, setAnswerOther, 'answer')}
      </div>
      <div style={row}>
        <span style={{ minWidth: 150, color: 'var(--text-dim)' }}>Language I am learning</span>
        <select value={learnSel} disabled={busy} style={{ ...INPUT, width: 180 }}
          onChange={e => { const v = e.target.value; if (v === 'other') { setCfg({ ...cfg, learning: learnOther || ' ' }) } else save({ learning: v }) }}>
          <option value="off">off</option>
          {LANG_CODES.map(c => <option key={c} value={c}>{name(c)}</option>)}
          <option value="other">other…</option>
        </select>
        {learnSel === 'other' && otherBox(learnOther, setLearnOther, 'learning')}
      </div>
      {cfg.learning !== 'off' && (
        <div style={row}>
          <span style={{ minWidth: 150, color: 'var(--text-dim)' }}>Balance</span>
          <input type="range" min={0} max={100} step={5} value={cfg.balance} disabled={busy}
            onChange={e => setCfg({ ...cfg, balance: Number(e.target.value) })}
            onMouseUp={e => save({ balance: Number(e.target.value) })}
            onTouchEnd={e => save({ balance: Number(e.target.value) })}
            onKeyUp={e => save({ balance: Number(e.target.value) })}
            style={{ width: 180, accentColor: 'var(--accent)' }} />
          <span style={{ fontFamily: 'DM Mono, monospace', minWidth: 40 }}>{cfg.balance}%</span>
          <span style={{ color: 'var(--muted)', fontSize: 12 }}>{cfg.balance === 0 ? 'a sentence or two' : cfg.balance === 100 ? 'the whole answer' : 'of the answer'} in the language you are learning; the rest, and then the whole answer again under a rule, in your own language.</span>
        </div>
      )}
      <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '12px 0 0 0' }}>
        These win over anything the persona says about language. Default: the brain answers in the language you write in.
      </p>
      {msg && <div style={{ color: msg.startsWith('Saved') ? 'var(--accent)' : '#d97777', fontSize: 12, marginTop: 8 }}>{msg}</div>}
    </div>
  )
}

// ---------- The console: newcomer or full (2026-10-17, new-mind standard section 2) ----------
// One switch. Off: the menu shows the everyday pages, the rest sit under "more". On: every page.
// Persona and layout live here now; their own pages stay where they were.
function ConsolePanel() {
  const [mode, setMode] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  useEffect(() => {
    fetch('/cc/layout/mode', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false)).then(d => setMode(d ? d.mode : false)).catch(() => setMode(false))
  }, [])
  const flip = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await fetch('/cc/layout/mode', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: mode === 'operator' ? 'newcomer' : 'operator' }) })
      const d = await r.json()
      if (!r.ok) throw new Error(d.error || 'not saved')
      setMode(d.mode)
      window.dispatchEvent(new Event('bf-mode'))
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  const on = mode === 'operator'
  const link = (href, label) => (
    <a href={href} style={{ ...BTN_GHOST, textDecoration: 'none', display: 'inline-block', marginRight: 8, marginTop: 8 }}>{label}</a>
  )
  return (
    <div style={{ paddingTop: 16 }}>
      {mode !== false && (
        <button onClick={flip} disabled={busy || mode === null} role="switch" aria-checked={on}
          style={{ display: 'flex', alignItems: 'center', gap: 12, background: 'transparent', border: 'none', padding: 0, cursor: 'pointer', color: 'var(--text)', fontSize: 14 }}>
          <span style={{ width: 38, height: 22, borderRadius: 11, background: on ? 'var(--accent)' : 'var(--surface2)', border: '1px solid var(--border)', position: 'relative', flexShrink: 0, transition: 'background 0.15s ease' }}>
            <span style={{ position: 'absolute', top: 2, left: on ? 18 : 2, width: 16, height: 16, borderRadius: '50%', background: on ? 'var(--bg)' : 'var(--muted)', transition: 'left 0.15s ease' }} />
          </span>
          Show the full console
        </button>
      )}
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '10px 0 0 0' }}>
        {mode === false
          ? 'The menu shows every page on this brain.'
          : on ? 'The menu shows every page.' : 'The menu shows the pages you need every day. The others are under "more".'}
      </p>
      <div style={{ marginTop: 6 }}>
        {link('/persona', 'Who your brain is')}
        {link('/layout', 'How the chat looks')}
        {link('/guide', 'Guide')}
      </div>
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- The private usage log (USAGE-1, 2026-11-22) ----------
// One switch: the console counts what the owner presses (names only), on the box. Off: nothing is written.
function UsageLogPanel() {
  const [d, setD] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  useEffect(() => {
    fetch('/cc/presses', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false)).then(setD).catch(() => setD(false))
  }, [])
  if (d === false) return null
  const on = !!(d && d.on)
  const flip = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await fetch('/cc/presses/switch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ on: !on }) })
      const j = await r.json()
      if (!r.ok) throw new Error(j.error || 'not saved')
      setD(j); wakePresses()
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  return (
    <div style={{ paddingTop: 18, marginTop: 16, borderTop: '1px solid var(--border)' }}>
      <button onClick={flip} disabled={busy || d === null} role="switch" aria-checked={on}
        style={{ display: 'flex', alignItems: 'center', gap: 12, background: 'transparent', border: 'none', padding: 0, cursor: 'pointer', color: 'var(--text)', fontSize: 14 }}>
        <span style={{ width: 38, height: 22, borderRadius: 11, background: on ? 'var(--accent)' : 'var(--surface2)', border: '1px solid var(--border)', position: 'relative', flexShrink: 0, transition: 'background 0.15s ease' }}>
          <span style={{ position: 'absolute', top: 2, left: on ? 18 : 2, width: 16, height: 16, borderRadius: '50%', background: on ? 'var(--bg)' : 'var(--muted)', transition: 'left 0.15s ease' }} />
        </span>
        Count what I press in the console
      </button>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '10px 0 0 0' }}>
        {d ? d.what : ''}{d ? (on ? ` ${d.events} event${d.events === 1 ? '' : 's'} so far.` : ' Off: nothing is written.') : ''}
      </p>
      <a href="/usage" style={{ ...BTN_GHOST, textDecoration: 'none', display: 'inline-block', marginTop: 8 }}>See the counts</a>
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Tailnet page door (TAILNET-DOOR-1, 2026-11-29) ----------
// A read-only door on the box's tailnet address for one folder of pages (scripts/cc/cc_tailnet_door.py).
// Off by default; Stop closes it at once. The bridge owns it, so it stops and starts with the console.
function TailnetDoorPanel() {
  const [d, setD] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  useEffect(() => {
    let live = true
    const load = () => fetch('/cc/tailnet-door', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false))
      .then(j => { if (live) setD(j) }).catch(() => { if (live) setD(false) })
    load()
    const t = setInterval(load, 5000)
    return () => { live = false; clearInterval(t) }
  }, [])
  if (d === false) return <div style={{ color: 'var(--muted)', fontSize: 13 }}>The console's bridge does not answer, so the door cannot be shown.</div>
  if (d && d.member) return <div style={{ color: 'var(--muted)', fontSize: 13 }}>A member's brain has no tailnet door: the box belongs to its owner.</div>
  const on = !!(d && d.on)
  const running = !!(d && d.running)
  const post = async (path, body) => {
    setBusy(true); setErr(null)
    try {
      const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      const j = await r.json()
      if (!r.ok) throw new Error(j.error || 'not saved')
      setD(j)
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  const flip = (want) => post('/cc/tailnet-door/switch', { on: want })
  const peers = (d && d.peers) || []
  const devices = (d && d.devices) || []
  const pick = (ip) => post('/cc/tailnet-door/peers', { peers: peers.includes(ip) ? peers.filter(p => p !== ip) : [...peers, ip] })
  const shown = [...devices, ...peers.filter(ip => !devices.some(v => v.ip === ip)).map(ip => ({ ip, name: ip }))]
  const state = !d ? '' : running ? 'Open' : on ? 'On, but not open' : 'Off'
  const row = { display: 'flex', gap: 12, fontSize: 13, lineHeight: 1.7 }
  const key = { color: 'var(--muted)', width: 70, flexShrink: 0 }
  const reqs = (d && d.requests) || []
  return (
    <div style={{ paddingTop: 18 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
        <button onClick={() => flip(!on)} disabled={busy || d === null} role="switch" aria-checked={on}
          style={{ display: 'flex', alignItems: 'center', gap: 12, background: 'transparent', border: 'none', padding: 0, cursor: 'pointer', color: 'var(--text)', fontSize: 14 }}>
          <span style={{ width: 38, height: 22, borderRadius: 11, background: on ? 'var(--accent)' : 'var(--surface2)', border: '1px solid var(--border)', position: 'relative', flexShrink: 0, transition: 'background 0.15s ease' }}>
            <span style={{ position: 'absolute', top: 2, left: on ? 18 : 2, width: 16, height: 16, borderRadius: '50%', background: on ? 'var(--bg)' : 'var(--muted)', transition: 'left 0.15s ease' }} />
          </span>
          Open the page door on the tailnet
        </button>
        {running && <button onClick={() => flip(false)} disabled={busy} style={BTN_GHOST}>Stop</button>}
      </div>
      <div style={{ marginTop: 14 }}>
        <div style={row}><span style={key}>State</span><span>{state}{d && d.error ? `: ${d.error}` : ''}</span></div>
        <div style={row}><span style={key}>Address</span><span style={{ fontFamily: 'var(--mono, monospace)' }}>{running && d.url ? <a href={d.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>{d.url}</a> : (d ? `port ${d.port}, the box's tailnet address when open` : '')}</span></div>
        <div style={row}><span style={key}>Folder</span><span style={{ fontFamily: 'var(--mono, monospace)', wordBreak: 'break-all' }}>{d ? d.folder : ''}</span></div>
      </div>
      <div style={{ marginTop: 12, fontSize: 13 }}>
        <div style={{ color: 'var(--muted)', marginBottom: 6 }}>Who may open it{peers.length ? '' : ': no device picked yet, so it stays closed'}</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {shown.map(v => {
            const sel = peers.includes(v.ip)
            return (
              <button key={v.ip} onClick={() => pick(v.ip)} disabled={busy} aria-pressed={sel} title={v.ip}
                style={{ padding: '4px 12px', borderRadius: 14, fontSize: 12, cursor: 'pointer', border: '1px solid var(--border)', background: sel ? 'var(--accent)' : 'var(--surface2)', color: sel ? 'var(--bg)' : 'var(--text)' }}>
                {v.name}
              </button>
            )
          })}
        </div>
        {d && d.refused > 0 && <div style={{ color: 'var(--muted)', fontSize: 12, marginTop: 6 }}>{d.refused} connection{d.refused === 1 ? '' : 's'} from devices not picked were closed unread.</div>}
      </div>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '10px 0 0 0' }}>
        Read only: pages in this one folder, to the devices picked above. No listing, no hidden files, nothing outside the folder, nothing written.
      </p>
      <div style={{ marginTop: 12, fontSize: 13 }}>
        <div style={{ color: 'var(--muted)', marginBottom: 4 }}>Last {reqs.length || ''} request{reqs.length === 1 ? '' : 's'}{reqs.length ? '' : ': none yet'}</div>
        {reqs.map((q, i) => (
          <div key={i} style={{ display: 'flex', gap: 12, fontFamily: 'var(--mono, monospace)', fontSize: 12, lineHeight: 1.6 }}>
            <span style={{ color: 'var(--muted)' }}>{(q.at || '').slice(11, 19)}</span>
            <span style={{ color: q.status === 200 ? 'var(--text)' : '#d97777' }}>{q.status}</span>
            <span style={{ wordBreak: 'break-all' }}>{q.method} {q.path}</span>
          </div>
        ))}
      </div>
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Spending (2026-10-17, new-mind standard section 4) ----------
// What this brain has spent, from its own ledger on the server, and the limit the owner sets.
function SpendPanel() {
  const [s, setS] = useState(null)
  const [cap, setCap] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const show = d => { setS(d); setCap(d && d.cap != null ? String(d.cap) : '') }
  useEffect(() => {
    fetch('/cc/spend', { cache: 'no-store' }).then(r => (r.ok ? r.json() : false)).then(show).catch(() => setS(false))
  }, [])
  const saveCap = async (value) => {
    setBusy(true); setErr(null)
    try {
      const eur = value === '' ? null : Number(value)
      if (eur !== null && !(eur >= 0)) throw new Error('Write an amount in euros, like 20.')
      const r = await fetch('/cc/spend/cap', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ eur }) })
      const d = await r.json()
      if (!r.ok) throw new Error(d.error || 'not saved')
      show({ ...s, ...d })
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  if (s === null) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>reading…</p>
  if (s === false) return <p style={{ color: 'var(--muted)', fontSize: 13, paddingTop: 16 }}>The spending record lives on your server's assistant side, which is not running on this brain.</p>
  const eur = n => `€${(n || 0).toFixed(2)}`
  const cell = (label, t) => (
    <div style={{ flex: 1, minWidth: 110, padding: '10px 12px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8 }}>
      <div style={{ color: 'var(--muted)', fontSize: 12 }}>{label}</div>
      <div style={{ color: 'var(--text)', fontSize: 18, marginTop: 2 }}>{eur(t.eur)}</div>
    </div>
  )
  return (
    <div style={{ paddingTop: 16 }}>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {cell('Today', s.today)}
        {cell('Last 7 days', s.week)}
        {cell('Last 30 days', s.month)}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 14, flexWrap: 'wrap', fontSize: 13, color: 'var(--text)' }}>
        <span>Limit for 30 days: €</span>
        <input value={cap} onChange={e => setCap(e.target.value.replace(/[^0-9.]/g, ''))} placeholder="no limit" inputMode="decimal"
          style={{ ...INPUT, width: 110 }} />
        <button style={BTN} disabled={busy} onClick={() => saveCap(cap)}>Save</button>
        {s.cap != null && <button style={BTN_GHOST} disabled={busy} onClick={() => saveCap('')}>No limit</button>}
      </div>
      <p style={{ color: s.over ? '#d97777' : 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '10px 0 0 0' }}>
        {s.cap == null
          ? 'No limit set. Set one and your brain\'s scheduled agents stop starting once it is reached. Conversations and jobs are not limited.'
          : s.over
            ? 'Over the limit: scheduled agents do not start. Raise the limit or start them yourself with Run now.'
            : 'Over the limit, scheduled agents do not start. Conversations and jobs are not limited.'}
      </p>
      {s.billing === 'subscription' && (
        <p style={{ color: 'var(--muted)', fontSize: 12, lineHeight: 1.6, margin: '6px 0 0 0' }}>
          You use a subscription, so you pay your plan. These amounts show what the same work would cost if paid by use.
        </p>
      )}
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

// ---------- Export ----------
// The one-button export (unreleased 0.10.0): everything the brain accumulated,
// minus secrets, in one .tar.gz built on the brain and downloaded here.
function ExportPanel() {
  const [items, setItems] = useState([])
  const [busy, setBusy] = useState(false)
  const [last, setLast] = useState(null)
  const [err, setErr] = useState(null)

  const load = () => api('/export').then(d => setItems(d.exports || [])).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const build = async () => {
    setBusy(true); setErr(null); setLast(null)
    try {
      const d = await api('/export', { method: 'POST' })
      setLast(d)
      await load()
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }

  const remove = async (name) => {
    setErr(null)
    try { await api(`/export/${name}`, { method: 'DELETE' }); await load() } catch (e) { setErr(e.message) }
  }

  const mb = n => `${(n / 1e6).toFixed(2)} MB`

  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.7, margin: '0 0 14px 0' }}>
        One archive with your memory (every chunk and its embedding), your chats,
        your persona and governance .md files, the installed-apps registry, and your
        peers. No secrets: no .env, no API keys, no settings sidecar. Built on this
        brain, downloaded to you. Restore steps are in docs/EXPORT.md.
      </p>
      <button style={BTN} disabled={busy} onClick={build}>{busy ? 'Building…' : 'Export my brain'}</button>
      {last && (
        <div style={{ marginTop: 12, fontSize: 12, color: 'var(--accent)' }}>
          Built {last.name} ({mb(last.size)}).{' '}
          <a href={`${API}${last.download}`} style={{ color: 'var(--accent)' }}>Download</a>
        </div>
      )}
      {items.length > 0 && (
        <div style={{ marginTop: 16 }}>
          {items.map(it => (
            <div key={it.name} style={{ display: 'flex', gap: 12, alignItems: 'center', padding: '8px 0', borderBottom: '1px solid var(--surface2)', fontSize: 12 }}>
              <span style={{ fontFamily: 'DM Mono, monospace', color: 'var(--text)', flex: 1 }}>{it.name}</span>
              <span style={{ color: 'var(--muted)' }}>{mb(it.size)}</span>
              <a href={`${API}/export/${it.name}`} style={{ color: 'var(--accent)', textDecoration: 'none' }}>Download</a>
              <button style={BTN_GHOST} onClick={() => remove(it.name)}>Delete</button>
            </div>
          ))}
        </div>
      )}
      {err && <div style={{ color: '#d97777', fontSize: 12, marginTop: 10 }}>{err}</div>}
    </div>
  )
}

function AdvancedPanel() {
  return (
    <div style={{ paddingTop: 16 }}>
      <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6, margin: '0 0 10px 0' }}>
        The Governance Kernel enforces mutation policy — which changes require a
        permit, which are auto-approved, which are blocked. Most brains never
        touch this. If you know you need it, it's here.
      </p>
      <a href="/admin/kernel" style={{ ...BTN, textDecoration: 'none', display: 'inline-block' }}>
        Open Kernel console →
      </a>
    </div>
  )
}

// ---------- Page ----------
export default function Settings() {
  return (
    <div style={{ padding: '40px 32px', maxWidth: 860, margin: '0 auto' }}>
      <h1 style={{
        fontFamily: 'Lora, Georgia, serif',
        fontSize: 32,
        fontWeight: 600,
        margin: '0 0 6px 0',
        color: 'var(--text)',
      }}>Settings</h1>
      <p style={{ color: 'var(--muted)', fontStyle: 'italic', margin: '0 0 28px 0' }}>
        Your brain, your keys, your memory. Nothing here leaves this server
        without you telling it to.
      </p>

      <Section
        title="About your brain"
        subtitle="What this place is, one paragraph."
        defaultOpen={true}
      >
        <p style={{ color: 'var(--text)', fontSize: 14, lineHeight: 1.7, paddingTop: 14 }}>
          This is <b>your brain</b>. Not a chat product — an instance you own,
          running on your server, answering to nobody but you. It remembers what
          you teach it (memory layers), it answers using models you pick
          (local or cloud), and it can vouch for you to other brains
          (federation). Build it up deliberately. What goes in shapes what comes
          out.
        </p>
      </Section>

      <Section title="Your console" subtitle="How much of the console the menu shows, who your brain is, how it looks." defaultOpen={true}>
        <ConsolePanel />
        <UsageLogPanel />
      </Section>

      <Section title="Spending" subtitle="What your brain has spent, and a limit you choose." defaultOpen={true}>
        <SpendPanel />
      </Section>

      <Section title="Persona" subtitle="The brain's system prompt — who it is, how it thinks.">
        <div style={{ paddingTop: 14, color: 'var(--text-dim)', fontSize: 13, lineHeight: 1.7 }}>
          <div>Your persona is the document loaded on every chat turn.</div>
          <div>Edit it freely — saving takes effect on the next message.</div>
          <a href="/persona" style={{
            display: 'inline-block', marginTop: 12, padding: '8px 16px',
            color: 'var(--bg)', background: 'var(--accent)', borderRadius: 8,
            textDecoration: 'none', fontSize: 13, fontWeight: 600,
          }}>Open the persona editor</a>
        </div>
      </Section>

      <Section title="Language" subtitle="Which language the brain answers in, and a language you are learning.">
        <LanguagePanel />
      </Section>

      <Section title="Appearance" subtitle="Palette and typography for the chat surface.">
        <AppearancePanel />
      </Section>

      <Section title="Customize your brain" subtitle="Header, theme, accent, and which tabs show — saved on the server, one-step revert.">
        <BrainLayoutPanel />
      </Section>

      <Section title="Keys" subtitle="Bring your own — Anthropic, OpenAI, Gemini, and more.">
        <KeysPanel />
      </Section>

      <Section title="Seats" subtitle="Who answers in the console: Claude, Codex, an open model, and the model inside each.">
        <SeatsPanel />
        <AddressesPanel />
      </Section>

      <Section title="Models" subtitle="Local Ollama is free. Cloud providers unlock when keyed.">
        <ModelsPanel />
      </Section>

      <Section title="Web search" subtitle="Give your brain eyes on the open web — read-only, untrusted, off by default.">
        <WebSearchPanel />
      </Section>

      <Section title="Agentic tools" subtitle="Let your brain decide when to use tools — and what green / yellow / red permission tiers mean.">
        <AgenticToolsPanel />
      </Section>

      <Section title="Memory layers" subtitle="Your themed notebooks — the shape of what your brain knows.">
        <MemoryPanel />
      </Section>

      <Section title="Apps" subtitle="Sandboxed iframe extensions that add tabs to your brain. Installed and managed on the Apps page.">
        <AppsPanel />
      </Section>

      <Section title="Export" subtitle="Take your brain with you: one archive, no secrets.">
        <ExportPanel />
      </Section>

      <Section title="CC" subtitle="The reasoner on your server: what it may use, read, and do.">
        <CCPanel />
      </Section>

      <Section title="Tailnet page door" subtitle="A read-only door for one folder of pages, on your tailnet only. Off by default.">
        <TailnetDoorPanel />
      </Section>

      <Section title="Security & Federation" subtitle="Brain identity, public key, how other brains verify you.">
        <SecurityPanel />
      </Section>

      <Section title="CLI access" subtitle="Talk to your brain from the terminal.">
        <CLIPanel />
      </Section>

      <Section title="Advanced: Governance Kernel" subtitle="Mutation policy. Most brains don't need this.">
        <AdvancedPanel />
      </Section>
    </div>
  )
}
