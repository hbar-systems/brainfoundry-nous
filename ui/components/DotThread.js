// The companion's pin on the home ("our Dot", FIRST-RUN-2 item 6, 2026-12-22; docs/DOT.md). One named standing
// thread that writes first: at rest the name and Open; on a day with findings, each one's title and fault, and on
// press its fix with Copy, Make it a task and Make it a proposal. Nothing on a quiet day: silence is the rule.
// The name is the brain's until the person renames it here. State: GET /cc/dot; presses: POST /cc/dot/act, /cc/dot/name.
// Words and rules: ui/lib/dot.js.
import { useEffect, useState } from 'react'
import css from 'styled-jsx/css'
import { dotWords, dotStep, cleanName } from '../lib/dot'

const get = () => fetch('/cc/dot', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null)
const post = (u, body) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  .then(async r => ({ ok: r.ok, j: await r.json().catch(() => ({})) })).catch(() => ({ ok: false, j: {} }))

function Mark() {
  // the companion's mark: a filled dot inside a thin ring, in the card's ink
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true" style={{ flexShrink: 0 }}>
      <circle cx="11" cy="11" r="9.5" stroke="currentColor" strokeWidth="1.2" opacity="0.55" />
      <circle cx="11" cy="11" r="4.2" fill="currentColor" />
    </svg>
  )
}

export default function DotThread({ lang = 'en', initial = null, onOpen }) {
  const W = dotWords(lang)
  const [v, setV] = useState(initial)
  const [openId, setOpenId] = useState(null)
  const [renaming, setRenaming] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(null)
  const [copied, setCopied] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { if (!initial) get().then(setV) }, [])
  const step = dotStep(v)
  if (step === 'off') return null
  const today = (v && v.today) || []

  const keepName = async () => {
    const n = cleanName(draft)
    if (!n) return
    setBusy('name'); setErr('')
    const { ok, j } = await post('/cc/dot/name', { name: n })
    if (ok) { setV(x => ({ ...x, name: j.name })); setRenaming(false) } else setErr(W.failed)
    setBusy(null)
  }
  const act = async (f, how) => {
    setBusy(f.id + how); setErr('')
    const { ok, j } = await post('/cc/dot/act', { id: f.id, as: how })
    if (ok) {
      setV(x => ({ ...x, today: (x.today || []).map(y => (y.id === f.id ? { ...y, state: how } : y)) }))
      if (how === 'proposal' && j.thread && onOpen) onOpen(j.thread)
    } else setErr(j.error || W.failed)
    setBusy(null)
  }
  const copy = async (f) => {
    try { await navigator.clipboard.writeText(f.fix); setCopied(f.id) } catch { setCopied(null) }
  }

  return (
    <section className="dt" aria-label={`${W.label}: ${(v && v.name) || ''}`} data-dot={step}>
      <div className="dt-head">
        <span className="dt-mark"><Mark /></span>
        {renaming ? (
          <span className="dt-rename">
            <input className="dt-input" value={draft} maxLength={40} autoFocus aria-label={W.nameHint} placeholder={W.nameHint}
              onChange={e => setDraft(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') keepName(); if (e.key === 'Escape') setRenaming(false) }} />
            <button type="button" className="dt-btn dt-primary" disabled={!cleanName(draft) || busy === 'name'} onClick={keepName}>{W.keep}</button>
            <button type="button" className="dt-link" onClick={() => setRenaming(false)}>{W.cancel}</button>
          </span>
        ) : (
          <>
            <button type="button" className="dt-name" title={W.rename} onClick={() => { setDraft((v && v.name) || ''); setRenaming(true) }}>{(v && v.name) || ''}</button>
            {step === 'today' && <span className="dt-count">{W.today(today.length)}</span>}
            {v && v.thread && onOpen && <button type="button" className="dt-btn dt-open" onClick={() => onOpen(v.thread)}>{W.open}</button>}
          </>
        )}
      </div>
      {step === 'first' && <p className="dt-dim">{W.first}</p>}
      {step === 'today' && (
        <ul className="dt-list">
          {today.map((f, i) => {
            const open = openId === f.id
            return (
              <li key={f.id} className={`dt-item${open ? ' dt-item-open' : ''}`}>
                <button type="button" className="dt-row" aria-expanded={open} onClick={() => setOpenId(open ? null : f.id)}>
                  <span className="dt-n">{i + 1}</span>
                  <span className="dt-text">
                    <span className="dt-title">{f.title}</span>
                    <span className="dt-fault">{f.fault}</span>
                  </span>
                  <span className="dt-from">{W.from[f.source] || f.source}</span>
                </button>
                {open && (
                  <div className="dt-body">
                    {f.where && <p className="dt-dim dt-where">{f.where}</p>}
                    <p className="dt-label">{W.fix}</p>
                    <pre className="dt-fix">{f.fix}</pre>
                    <div className="dt-actions">
                      <button type="button" className="dt-btn dt-primary" onClick={() => copy(f)}>{copied === f.id ? W.copied : W.copy}</button>
                      {f.state === 'task' ? <span className="dt-done">{W.asTask}</span>
                        : <button type="button" className="dt-btn" disabled={!!busy} onClick={() => act(f, 'task')}>{W.task}</button>}
                      {f.state === 'proposal' ? <span className="dt-done">{W.asProposal}</span>
                        : <button type="button" className="dt-btn" disabled={!!busy} onClick={() => act(f, 'proposal')}>{W.proposal}</button>}
                    </div>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {err && <p className="dt-bad" role="alert">{err}</p>}
      <style jsx>{styles}</style>
    </section>
  )
}

const styles = css`
  .dt { margin: 4px 0 22px; padding: 16px 20px; border-radius: 18px; background: var(--surface); border: 1px solid var(--border); color: var(--text); }
  .dt-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; min-height: 44px; }
  .dt-mark { display: inline-flex; color: var(--accent); }
  .dt-name { font: inherit; font-family: var(--font-display); font-weight: 400; font-size: 21px; letter-spacing: 0.01em; color: var(--text); background: none; border: 0; padding: 4px 2px; cursor: text; border-radius: 6px; overflow-wrap: anywhere; }
  .dt-name:hover { background: color-mix(in srgb, var(--text) 6%, transparent); }
  .dt-count { font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--text-dim, var(--muted)); }
  .dt-open { margin-left: auto; }
  .dt-dim { margin: 8px 0 0 34px; font-size: 16px; line-height: 1.5; color: var(--text-dim, var(--muted)); max-width: 40em; }
  .dt-list { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 8px; }
  .dt-item { border-radius: 14px; border: 1px solid transparent; transition: border-color 150ms ease-out, background-color 150ms ease-out; }
  .dt-item-open { border-color: var(--border); background: color-mix(in srgb, var(--bg) 45%, transparent); }
  .dt-row { width: 100%; display: flex; align-items: baseline; gap: 12px; text-align: left; font: inherit; padding: 10px 12px; border-radius: 14px; cursor: pointer; color: var(--text); background: transparent; border: 0; }
  .dt-row:hover { background: color-mix(in srgb, var(--text) 5%, transparent); }
  .dt-n { flex-shrink: 0; width: 22px; font-family: var(--font-mono, ui-monospace, monospace); font-size: 13px; color: var(--accent); }
  .dt-text { flex: 1; min-width: 0; display: grid; gap: 3px; }
  .dt-title { font-size: 17px; line-height: 1.35; overflow-wrap: anywhere; }
  .dt-fault { font-size: 15px; line-height: 1.45; color: var(--text-dim, var(--muted)); overflow-wrap: anywhere; }
  .dt-from { flex-shrink: 0; font-family: var(--font-mono, ui-monospace, monospace); font-size: 11px; letter-spacing: 0.1em; text-transform: uppercase; color: var(--text-dim, var(--muted)); }
  .dt-body { padding: 0 14px 14px 46px; }
  .dt-where { margin: 0 0 8px; font-family: var(--font-mono, ui-monospace, monospace); font-size: 13px; overflow-wrap: anywhere; }
  .dt-label { margin: 6px 0 6px; font-family: var(--font-mono, ui-monospace, monospace); font-size: 11px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--text-dim, var(--muted)); }
  .dt-fix { margin: 0; padding: 12px 14px; border-radius: 10px; background: var(--bg); border: 1px solid var(--border); color: var(--text); font-family: var(--font-mono, ui-monospace, monospace); font-size: 14px; line-height: 1.5; white-space: pre-wrap; overflow-wrap: anywhere; }
  .dt-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; }
  .dt-btn { font: inherit; font-size: 16px; line-height: 1.2; min-height: 44px; padding: 0 18px; border-radius: 12px; cursor: pointer; color: var(--text); background: transparent;
    border: 1px solid color-mix(in srgb, var(--border) 50%, var(--text) 30%); transition: background-color 150ms ease-out, transform 120ms ease-out; }
  .dt-btn:hover:not(:disabled) { background: color-mix(in srgb, var(--text) 7%, transparent); }
  .dt-btn:active:not(:disabled) { transform: scale(0.98); }
  .dt-btn:disabled { opacity: 0.6; cursor: default; }
  .dt-primary { background: var(--accent); color: var(--bg); border-color: var(--accent); font-weight: 600; }
  .dt-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 88%, var(--text) 12%); }
  .dt-done { font-size: 15px; color: var(--text-dim, var(--muted)); }
  .dt-link { font: inherit; font-size: 15px; background: none; border: 0; padding: 0; cursor: pointer; color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
  .dt-rename { display: flex; flex: 1; flex-wrap: wrap; gap: 10px; align-items: center; }
  .dt-input { flex: 1 1 180px; min-width: 0; font: inherit; font-size: 18px; min-height: 44px; padding: 0 14px; border-radius: 10px; color: var(--text); background: var(--bg); border: 1px solid var(--accent); outline: none; }
  .dt-bad { margin: 10px 0 0; font-size: 15px; color: #d98c7a; }
  .dt-name:focus-visible, .dt-row:focus-visible, .dt-btn:focus-visible, .dt-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  @media (max-width: 560px) {
    .dt { padding: 12px 14px; border-radius: 16px; }
    .dt-name { font-size: 19px; }
    .dt-count { order: 3; flex-basis: 100%; margin: -6px 0 0 34px; }
    .dt-from { display: none; }
    .dt-body { padding: 0 10px 12px 10px; }
    .dt-actions .dt-btn { width: 100%; }
    .dt-dim { margin-left: 0; }
  }
  @media (prefers-reduced-motion: reduce) { .dt-btn, .dt-item { transition: none; } .dt-btn:active:not(:disabled) { transform: none; } }
`
