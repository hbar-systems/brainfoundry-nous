// Fetch on my computer (MUSIC-GO-1, 2026-12-21): one field and one press on the home, inside the Bring in this
// computer card (and on its own when the move-in cards are folded). The press queues the link
// (POST /music/courier/fetch); the courier on the member's computer downloads it and the file lands in their
// music inbox with a quality card. No courier yet: the same press shows the one line to install it, once
// (POST /music/courier/pair), and the fetch waits for it. Words and steps: ui/lib/fetchOnComputer.js.
// It renders inside .mi (MoveInCards), so it wears the move-in cards' own classes.
import { useEffect, useState } from 'react'
import { fetchStep, courierLine, looksLikeLink, fetchWords } from '../lib/fetchOnComputer'

const API = '/api/bf'
const clock = (s) => { try { return new Date(s * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) } catch { return '' } }

export default function FetchOnComputer({ lang = 'en', alone = false }) {
  const F = fetchWords(lang)
  const [st, setSt] = useState(null)          // GET /music/courier/status
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [pair, setPair] = useState(null)      // { code, expires_at } once the press found no courier
  const [copied, setCopied] = useState(false)
  const [gone, setGone] = useState(false)
  const base = typeof window === 'undefined' ? '' : `${window.location.origin}${API}`
  const status = async () => {
    const j = await fetch(`${API}/music/courier/status`, { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null)
    if (j) setSt(j)
    return j
  }
  useEffect(() => { status() }, [])
  const step = fetchStep(st)
  const active = !!(st && (st.requests || []).some(r => r.state === 'queued' || r.state === 'claimed'))
  useEffect(() => {
    if (!(active || pair)) return undefined
    const t = setInterval(async () => {
      const j = await status()
      if (j && j.installed && pair) setPair(null)
    }, 4000)
    return () => clearInterval(t)
  }, [active, !!pair])  // eslint-disable-line react-hooks/exhaustive-deps
  const makeLine = async () => {
    const r = await fetch(`${API}/music/courier/pair`, { method: 'POST' }).catch(() => null)
    const j = r && r.ok ? await r.json().catch(() => null) : null
    if (j && j.code) { setPair({ code: j.code, expires_at: j.expires_at }); setCopied(false) } else setErr(F.failed)
  }
  const press = async () => {
    setErr(null)
    if (!looksLikeLink(url)) { setErr(F.notLink); return }
    setBusy(true)
    try {
      const r = await fetch(`${API}/music/courier/fetch`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: url.trim() }) })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setErr(j.detail || F.failed); return }
      setUrl('')
      if (!j.installed && !pair) await makeLine()
      await status()
    } catch { setErr(F.failed) } finally { setBusy(false) }
  }
  const disconnect = async () => {
    const r = await fetch(`${API}/music/courier/revoke`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => null)
    if (r && r.ok) { setGone(true); status() } else setErr(F.failed)
  }
  const line = pair ? courierLine(base, pair.code) : ''
  const rows = ((st && st.requests) || []).slice(0, 5)
  return (
    <div className={`mi-fetch${alone ? ' mi-fetch-alone' : ''}`}>
      <h3 className="mi-fetch-title">{F.title}</h3>
      <p className="mi-sub">{F.sub}</p>
      <form className="mi-fetch-row" onSubmit={(e) => { e.preventDefault(); press() }}>
        <input className="mi-fetch-input" type="url" inputMode="url" autoComplete="off" spellCheck={false}
          placeholder={F.placeholder} value={url} onChange={(e) => setUrl(e.target.value)} aria-label={F.title} />
        <button type="submit" className="mi-btn mi-primary" disabled={busy || !url.trim()}>{busy ? F.sending : F.press}</button>
      </form>
      {err && <p className="mi-note mi-bad" role="alert">{err}</p>}
      {pair && (
        <div className="mi-line">
          <p className="mi-sub">{F.installHead}</p>
          <pre className="mi-cmd">{line}</pre>
          <p className="mi-note mi-dim">{F.installWhy}</p>
          <p className="mi-note mi-dim">{F.installMac}</p>
          <p className="mi-note mi-dim">{F.installOnce(clock(pair.expires_at))} {F.winNot}</p>
          <div className="mi-actions">
            <button type="button" className="mi-btn mi-primary" onClick={async () => { try { await navigator.clipboard.writeText(line); setCopied(true) } catch { setCopied(false) } }}>{copied ? F.copied : F.copy}</button>
            <button type="button" className="mi-btn" onClick={makeLine}>{F.installNew}</button>
          </div>
        </div>
      )}
      {!pair && step === 'asleep' && active && <p className="mi-note">{F.asleep}</p>}
      {rows.length > 0 && (
        <ul className="mi-fetch-list" aria-label={F.recent}>
          {rows.map(r => (
            <li key={r.id} className="mi-note mi-dim">
              <span className={`mi-fetch-state mi-fetch-${r.state}`}>{F.states[r.state] || r.state}</span>{' '}
              <span className="mi-fetch-url">{r.url}</span>
              <span className="mi-fetch-say">{r.say}</span>
            </li>
          ))}
        </ul>
      )}
      {step !== 'install' && step !== 'loading' && !gone && (
        <p className="mi-note mi-dim">{step === 'ready' ? F.ready : ''} <button type="button" className="mi-link" onClick={disconnect}>{F.disconnect}</button></p>
      )}
      {gone && <p className="mi-note mi-dim">{F.disconnected}</p>}
      <style jsx>{`
        .mi-fetch { margin: 22px 0 0; padding: 18px 0 0; border-top: 1px solid var(--border); }
        .mi-fetch-alone { margin: 0; padding: 0; border-top: 0; }
        .mi-fetch-title { margin: 0 0 0 42px; font-family: var(--font-display); font-weight: 600; font-size: 20px; color: var(--text); }
        .mi-fetch-row { display: flex; flex-wrap: wrap; gap: 12px; margin: 14px 0 0 42px; }
        .mi-fetch-input { flex: 1 1 280px; min-height: 52px; box-sizing: border-box; padding: 0 16px; border-radius: 12px; font: inherit; font-size: 17px;
          color: var(--text); background: color-mix(in srgb, var(--bg) 70%, transparent); border: 1px solid var(--border); outline: none;
          transition: border-color 150ms ease-out; }
        .mi-fetch-input:focus-visible { border-color: var(--accent); }
        .mi-fetch-list { list-style: none; margin: 10px 0 0; padding: 0; }
        .mi-fetch-list li { display: grid; gap: 2px; margin-top: 8px; }
        .mi-fetch-state { font-weight: 600; color: var(--accent); }
        .mi-fetch-done { color: #9cbf8a; }
        .mi-fetch-failed, .mi-fetch-expired { color: #d99a8a; }
        .mi-fetch-url { overflow-wrap: anywhere; }
        .mi-fetch-say { font-size: 15px; overflow-wrap: anywhere; }
        @media (max-width: 560px) {
          .mi-fetch-title, .mi-fetch-row { margin-left: 0; }
        }
      `}</style>
    </div>
  )
}
