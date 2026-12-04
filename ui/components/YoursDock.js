import React, { useEffect, useRef, useState } from 'react'
import { STORE, items as yourItems, shown, hide, prune, badge, readHidden, readOff } from '../lib/yours'
import { useCorner } from '../lib/corners'

// The "yours to do" dock (PRESS-TALK-1, 2026-12-03). hbar, verbatim: "things pop up that I gotta do and I can hide
// them ... telegram I can't interact". What waits on him (cards, the steward's words, job reports that ask, next rows
// on his word, his tasks due today) as small cards in a corner of /talk and /wall: the words, the full link, one
// press to do it or send its word, an x to hide that card. The dock folds to a count ("yours 5"); folded or open
// and the hidden cards are kept in this browser (ui/lib/yours.js STORE). A phone opens folded until he opens it.
// Reads every 30 s while the tab is visible; nothing is sent unless he presses.
//   onWord(text)  where a word goes: the chat sends it into its thread, the wall into the central thread
//   top           the dock's distance from the top of the window (the page's header sits above it)
//   phoneTop      the distance from the top on a phone (under 600 px), where the page's own header leaves room
//   bottom        instead of top: anchored to the bottom corner, the cards open upward (the wall's switches hold its top corner)
// CORNERS-1 (2026-12-03): the dock is a member of the top-right or bottom-right corner stack (ui/lib/corners.js); top
// and phoneTop are its least distance from the window's top, bottom its least distance from the bottom; the stack
// keeps it off Ask hbar and the other corner members.

const POLL_MS = 30000
const CSS = `
.yd{position:fixed;z-index:40;font-family:var(--font-body, inherit);color:var(--text);max-width:calc(100vw - 24px)}
.yd *{box-sizing:border-box}
.yd .yd-pill{display:inline-flex;align-items:center;gap:7px;float:right;border:1px solid var(--border);background:var(--surface);color:var(--text-dim);border-radius:14px;padding:4px 11px;font-size:12px;cursor:pointer;font-family:inherit}
.yd .yd-pill b{color:var(--bg);background:var(--accent);border-radius:9px;padding:0 6px;font-weight:600;font-size:11px;min-width:18px;text-align:center}
.yd .yd-pill.zero b{background:var(--border);color:var(--text-dim)}
.yd.up{display:flex;flex-direction:column-reverse;align-items:flex-end}
.yd.up .yd-list{padding:0 0 8px}
.yd .yd-list{clear:both;width:300px;max-width:100%;max-height:min(62vh,560px,calc(var(--corner-room, 100vh) - 40px));overflow-y:auto;padding:8px 0 0;display:flex;flex-direction:column;gap:8px}
.yd .yd-card{position:relative;background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:10px;padding:8px 26px 8px 10px;font-size:12.5px;line-height:1.4;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.yd .yd-kind{font-size:9.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
.yd .yd-text{color:var(--text);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.yd .yd-sub{color:var(--text-dim);font-size:11.5px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.yd .yd-link{display:block;color:var(--muted);font-size:10.5px;font-family:var(--font-mono, ui-monospace, monospace);overflow-wrap:anywhere;margin:3px 0 5px;text-decoration:none}
.yd .yd-link:hover{color:var(--accent)}
.yd .yd-acts{display:flex;flex-wrap:wrap;gap:5px}
.yd .yd-act{border:1px solid var(--accent);color:var(--accent);background:transparent;border-radius:11px;padding:2px 9px;font-size:11.5px;cursor:pointer;font-family:inherit;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.yd .yd-act.quiet{border-color:var(--border);color:var(--text-dim)}
.yd .yd-act:disabled{opacity:.4;cursor:default}
.yd .yd-x{position:absolute;top:4px;right:4px;width:22px;height:22px;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:15px;line-height:1;border-radius:6px}
.yd .yd-x:hover{color:var(--text)}
.yd .yd-said{color:var(--accent);font-size:11.5px;margin-top:4px}
.yd .yd-foot{display:flex;justify-content:space-between;gap:8px;font-size:11px;color:var(--muted);padding:0 2px}
.yd .yd-foot a{color:var(--muted);cursor:pointer;text-decoration:underline}
@media (max-width:600px){.yd .yd-list{width:calc(100vw - 24px)}}
`
const KIND = { card: 'card waiting', word: 'your word', job: 'a report asks', next: 'on your word', task: 'task' }

async function getJson(url) {
  try {
    const r = await fetch(url, { cache: 'no-store' })
    if (!r.ok) return { ok: false }
    return { ok: true, d: await r.json() }
  } catch { return { ok: false } }
}
async function post(url, body) {
  try {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
    const d = await r.json().catch(() => ({}))
    return r.ok && d.ok !== false ? { ok: true, line: d.line || d.note || '' } : { ok: false, line: d.error || ('the bridge answered ' + r.status) }
  } catch { return { ok: false, line: 'the bridge did not answer' } }
}

export default function YoursDock({ onWord, top = 58, phoneTop = null, bottom = null }) {
  const [list, setList] = useState(null)
  const corner = useCorner(bottom != null ? 'br' : 'tr', { order: 10, name: 'yours', grow: true, min: bottom != null ? Number(bottom) || 0 : top, phoneMin: bottom != null ? undefined : (phoneTop != null ? Number(phoneTop) || 0 : undefined) })
  const [hidden, setHidden] = useState([])
  const [off, setOff] = useState(true)
  const [all, setAll] = useState(false)
  const [said, setSaid] = useState({})      // key -> words after a press
  const [busy, setBusy] = useState('')
  const store = () => { try { return window.localStorage } catch { return null } }
  useEffect(() => {
    const st = store()
    setHidden(st ? readHidden(st) : [])
    let o = st ? st.getItem(STORE.off) : null
    setOff(o === null ? (typeof window !== 'undefined' && window.innerWidth < 600) : readOff(st))
  }, [])
  const load = async () => {
    const [pm, db, ac, tk] = await Promise.all([getJson('/cc/permits'), getJson('/cc/dashboard'), getJson('/cc/actions'), getJson('/api/bf/tasks')])
    const src = {
      permits: pm.ok ? pm.d.pending : [], words: db.ok && db.d.live ? db.d.live.words : [],
      actions: ac.ok ? ac.d : {}, tasks: tk.ok ? tk.d.tasks : [],
    }
    const l = yourItems(src, window.location.origin, Date.now())
    setList(l)
    // a hidden key whose item is gone is dropped, only when every source answered (a failed read hides nothing new)
    if (pm.ok && db.ok && ac.ok && tk.ok) setHidden(h => { const n = prune(h, l); if (n.length !== h.length) keepHidden(n); return n })
  }
  const loadRef = useRef(load); loadRef.current = load
  useEffect(() => {
    loadRef.current()
    const iv = setInterval(() => { if (!document.hidden) loadRef.current() }, POLL_MS)
    const again = () => loadRef.current()
    window.addEventListener('cc-yours-reload', again)
    return () => { clearInterval(iv); window.removeEventListener('cc-yours-reload', again) }
  }, [])
  const keepHidden = (h) => { const st = store(); try { st && st.setItem(STORE.hidden, JSON.stringify(h)) } catch {} }
  const setFold = (v) => { setOff(v); const st = store(); try { st && st.setItem(STORE.off, v ? '1' : '0') } catch {} }
  const onHide = (key) => setHidden(h => { const n = hide(h, key); keepHidden(n); return n })
  const tell = (key, line) => setSaid(s => ({ ...s, [key]: line }))
  const act = async (it, a) => {
    if (busy) return
    setBusy(it.key)
    let r = { ok: true, line: '' }
    if (it.kind === 'word') { if (onWord) onWord(a.word); r.line = 'sent: ' + a.word }
    else if (it.kind === 'card') { r = await post('/cc/permits/' + (a.id === 'allow' ? 'approve' : 'deny'), { id: it.raw.id }); if (r.ok) r.line = a.id === 'allow' ? 'allowed' : 'denied'; try { window.dispatchEvent(new CustomEvent('cc-permits-changed')) } catch {} }
    else if (it.kind === 'job') r = await post('/cc/actions/job', a.id === 'rule' ? { id: it.raw.id, act: 'rule', choice: a.word } : { id: it.raw.id, act: 'done' })
    else if (it.kind === 'next') r = await post('/cc/actions/next', { id: it.raw.id, act: 'take' })
    else if (it.kind === 'task') r = await post('/api/bf/tasks/' + encodeURIComponent(it.raw.id) + '/complete?done=true', {})
    tell(it.key, r.ok ? (r.line || 'done') : r.line)
    setBusy('')
    if (r.ok && it.kind !== 'word') setTimeout(() => loadRef.current(), 1200)
  }
  if (list === null) return null
  const vis = shown(list, hidden)
  const n = badge(list, hidden)
  const SHOW = 6
  const cards = all ? vis : vis.slice(0, SHOW)
  return (
    <div ref={corner} className={'yd' + (bottom != null ? ' up' : '')} data-nopick="1" data-yours="1">
      <style dangerouslySetInnerHTML={{ __html: CSS }} />
      <button className={'yd-pill' + (n ? '' : ' zero')} onClick={() => setFold(!off)} aria-expanded={!off}
        aria-label={off ? `yours to do: ${n}, press to show` : 'yours to do: press to hide the dock'}>
        yours to do <b>{n}</b>{off ? '' : ' ⌃'}
      </button>
      {!off && (
        <div className="yd-list" role="list">
          {!vis.length ? <div className="yd-foot"><span>nothing waits on you{hidden.length ? ` (${hidden.length} hidden)` : ''}</span>{hidden.length ? <a onClick={() => { setHidden([]); keepHidden([]) }}>show hidden</a> : null}</div> : null}
          {cards.map(it => (
            <div key={it.key} className="yd-card" role="listitem" data-kind={it.kind}>
              <button className="yd-x" onClick={() => onHide(it.key)} aria-label="hide this card" title="hide this card">{'×'}</button>
              <div className="yd-kind">{KIND[it.kind] || it.kind}</div>
              <div className="yd-text">{it.text}</div>
              {it.sub ? <div className="yd-sub">{it.sub}</div> : null}
              <a className="yd-link" href={it.link} target="_blank" rel="noreferrer">{it.link}</a>
              <div className="yd-acts">
                {it.acts.map((a, k) => (
                  <button key={k} className={'yd-act' + (a.id === 'deny' || a.id === 'done' && it.kind === 'job' ? ' quiet' : '')} disabled={busy === it.key}
                    onClick={() => act(it, a)} title={a.word || a.label}>{a.label}</button>
                ))}
              </div>
              {said[it.key] ? <div className="yd-said" role="status">{said[it.key]}</div> : null}
            </div>
          ))}
          {vis.length > SHOW || hidden.length ? (
            <div className="yd-foot">
              {vis.length > SHOW ? <a onClick={() => setAll(!all)}>{all ? 'fewer' : `${vis.length - SHOW} more`}</a> : <span />}
              {hidden.length ? <a onClick={() => { setHidden([]); keepHidden([]) }}>show {hidden.length} hidden</a> : null}
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}
