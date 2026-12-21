// The "/" list (SEATS-2, 2026-12-21): what the seat answering this thread offers, from the composer.
//
// hbar 2026-12-21, verbatim: "most of the stuff already exists since we're using Claude code and we layer the UI on top
// of it. Essentially, we should surface Claude code to terminal offers such that it can be offered now here through the
// UI similarly what is offered in codex and similarly in the ui of the apps of both?"
//
// Typing "/" opens the list (GET /cc/commands?thread=&seat=, scripts/cc/cc_commands.py): searchable as you type, a line
// of what each does, only what this seat supports. Arrow keys move, Tab or Enter takes one, Esc closes. The words at
// rest beside the seat (context used, effort, plan, running work) come from the same answer.
import { useCallback, useEffect, useState } from 'react'

const C = { ink: 'var(--text)', dim: 'var(--muted)', gold: 'var(--accent)', card: 'var(--surface2)', line: 'var(--border)' }
const mono = { fontFamily: 'var(--font-mono, monospace)' }

// the bridge's order (cc_commands.search): the command's start, then anywhere in its name, then its line or its words
export function filterCommands(items, q) {
  const s = String(q || '').toLowerCase().replace(/^\//, '').trim()
  if (!s) return items.slice()
  const a = items.filter(x => x.c.slice(1).startsWith(s))
  const b = items.filter(x => !a.includes(x) && x.c.includes(s))
  const c = items.filter(x => !a.includes(x) && !b.includes(x) && (x.d.toLowerCase().includes(s) || String(x.words || '').includes(s)))
  return [...a, ...b, ...c]
}

// The typed word the list searches with: "/" and what follows, while no space has been typed. null: the list is shut.
export function slashQuery(draft) {
  const d = String(draft || '')
  return d.startsWith('/') && !/\s/.test(d) ? d : null
}

export function useCommands({ thread, seat, fallback, tick }) {
  const [data, setData] = useState(null)
  const load = useCallback(() => {
    const q = new URLSearchParams()
    if (thread && !String(thread).startsWith('new')) q.set('thread', thread)
    if (seat) q.set('seat', seat)
    return fetch('/cc/commands?' + q.toString(), { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null)).then(d => { if (d && Array.isArray(d.items)) setData(d) }).catch(() => {})
  }, [thread, seat])
  useEffect(() => { load() }, [load, tick])
  const items = (data && data.seat === seat && data.items) || (fallback || []).map(x => ({ ...x, kind: x.kind || 'console' }))
  return { items, rest: (data && data.seat === seat && data.rest) || [], reload: load }
}

const KIND = { seat: 'seat', thread: 'thread', skill: 'skill' }

export function SlashList({ items, sel, onPick, onHover, seatName }) {
  if (!items.length) return null
  return (
    <div data-slashlist="1" role="listbox" aria-label={`what ${seatName} offers`} data-corner-obstacle="slashlist"
      style={{ ...mono, marginTop: '12px', border: `1px solid ${C.line}`, borderRadius: '10px', backgroundColor: C.card, padding: '6px 0', fontSize: '12px',
               maxHeight: 'min(320px, 45vh)', overflowY: 'auto' }}>
      {items.map((s, i) => (
        <div key={s.c} role="option" aria-selected={i === sel ? 'true' : 'false'} data-cmd={s.c}
          onMouseDown={e => { e.preventDefault(); onPick(s) }} onMouseEnter={() => onHover && onHover(i)}
          ref={el => { if (el && i === sel && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' }) }}
          style={{ display: 'flex', gap: '12px', padding: '5px 12px', cursor: 'pointer', color: C.ink, alignItems: 'baseline',
                   backgroundColor: i === sel ? 'var(--surface)' : 'transparent', borderLeft: `2px solid ${i === sel ? C.gold : 'transparent'}` }}>
          <span style={{ color: C.gold, minWidth: '92px', flex: '0 0 auto' }}>{s.c}</span>
          <span style={{ color: C.dim, flex: '1 1 auto', minWidth: 0 }}>{s.d}</span>
          {KIND[s.kind] ? <span style={{ color: C.dim, opacity: 0.6, fontSize: '10px', flex: '0 0 auto' }}>{KIND[s.kind]}</span> : null}
        </div>
      ))}
      <div style={{ padding: '4px 12px 0', color: C.dim, opacity: 0.7, fontSize: '11px' }}>↑↓ move · Tab or Enter takes · Esc closes · only what {seatName} can do</div>
    </div>
  )
}

// The few words at rest beside the seat: "12% context · effort high · plan · 2 running". Nothing when there is nothing.
export function RestWords({ words, onPress }) {
  if (!words || !words.length) return null
  return (
    <a data-restwords="1" onClick={onPress} title="press for the list of what this seat offers"
      style={{ ...mono, fontSize: '11px', color: C.dim, alignSelf: 'center', marginLeft: '10px', whiteSpace: 'nowrap', cursor: 'pointer', overflow: 'hidden', textOverflow: 'ellipsis' }}>
      {words.join(' · ')}
    </a>
  )
}
