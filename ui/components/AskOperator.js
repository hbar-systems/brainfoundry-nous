// "Ask <operator> to ..." as a press (ASK-OPERATOR-1, 2026-12-22, hbar on the private brain tile: "ask hbar to
// turn it on should be the link/tunnel to the msg hbar"). A member is never told to go find the operator: the
// sentence is a button that sends the ask and says it was sent.
//   kind   one of the bridge's fixed kinds (scripts/cc/cc_ask_operator.py KINDS); no free text is sent
//   words  { ask: 'Ask {name} to turn it on', asked: 'Asked. You will see it here when it is on.',
//            owner: 'the owner of this box', sending: 'Sending' }
// The name comes from the brain's help config (BRAIN_HELP_NAME, data/help.json "name", or the helper brain's
// own disclosed name), never from this file; with none, `owner` stands in. The ask is kept by the bridge, so
// "Asked" survives a reload; it goes away by itself when the thing is on (the page then shows it).
import { useEffect, useState } from 'react'

export default function AskOperator({ kind, words, className = '' }) {
  const [st, setSt] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  useEffect(() => {
    let live = true
    fetch('/cc/ask-operator', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (live) setSt(d && typeof d === 'object' ? d : {}) })
      .catch(() => { if (live) setSt({}) })
    return () => { live = false }
  }, [])

  const name = (st && st.name) || words.owner
  const mine = st && st.asks && st.asks[kind]

  async function press() {
    setBusy(true); setErr(null)
    try {
      const r = await fetch('/cc/ask-operator', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind }) })
      const d = await r.json().catch(() => ({}))
      if (r.ok && d.ok) setSt(s => ({ ...(s || {}), asks: { ...((s && s.asks) || {}), [kind]: d.ask } }))
      else setErr(d.error || 'not sent')
    } catch { setErr('the bridge did not answer') }
    setBusy(false)
  }

  if (mine) return <p className={`ao-asked ${className}`} data-ask-operator={kind} data-asked="1" role="status">{words.asked}</p>
  return (
    <span className={`ao ${className}`}>
      <button type="button" className="ao-btn" disabled={busy || !st} onClick={press} data-ask-operator={kind}>
        {busy ? words.sending : words.ask.replace('{name}', name)}
      </button>
      {err && <span className="ao-err" role="alert">{err}</span>}
      <style jsx>{`
        .ao { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
        .ao-btn { display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 18px; border-radius: 12px;
          font: inherit; font-size: 16px; cursor: pointer; background: transparent; color: var(--text); border: 1px solid var(--text); }
        .ao-btn:hover { background: var(--text); color: var(--bg); }
        .ao-btn:disabled { opacity: 0.6; cursor: default; }
        .ao-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
        .ao-err { font-size: 14px; color: #d08a7a; }
        @media (max-width: 640px) { .ao, .ao-btn { width: 100%; } }
      `}</style>
    </span>
  )
}
