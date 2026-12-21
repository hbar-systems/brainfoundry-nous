// The switchboard (SEAT-SWITCH-1, 2026-12-21): who answers this thread, and on which model, one press from the composer.
//
// hbar 2026-12-21, verbatim: "it's not that easy to switch seats in my opinion to an open model or even codex next to it
// and other details, for example if I type in "/model" and provide you with one. I don't think it's so easy to switch
// to some specific."
//
// At rest: one small pill in the composer row, the seat and the model ("Claude · Fable"). Pressed: every seat the bridge
// knows (GET /cc/seats) as a row of plain chips, one per model; one press on a chip switches this thread and closes.
// A seat that cannot answer yet (no sign-in, no endpoint) is faded, with the one step that would enable it and the place
// it is taken (opened in the pane). `/model` alone opens the same list; `/model <name>` matches loosely on the bridge.
// The gate is not here: each seat keeps the posture and the cards the bridge gives it, whichever model it runs.
import { useEffect, useState } from 'react'

const C = { ink: 'var(--text)', dim: 'var(--muted)', gold: 'var(--accent)', card: 'var(--surface2)', line: 'var(--border)', bg: 'var(--surface)' }
const mono = { fontFamily: 'var(--font-mono, monospace)' }
export const SEAT_WORD = { claude: 'Claude', codex: 'Codex', local: 'Open model' }

// The pill's words: the seat, then the model's label from the catalog (or the seat's default model when none is held).
export function seatLabel(seat, model, cat) {
  const s = ((cat && cat.seats) || []).find(x => x.seat === seat)
  const id = model || (s && s.default_model) || ''
  const m = s && s.models.find(x => x.id === id)
  const name = SEAT_WORD[seat] || seat || 'Claude'
  return `${name} · ${id ? (m ? m.label : id) : 'default'}`
}

export function loadSeats(thread) {
  return fetch('/cc/seats' + (thread && !String(thread).startsWith('new') ? `?thread=${encodeURIComponent(thread)}` : ''), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null)).catch(() => null)
}

function ModelChip({ on, off, onClick, title, children }) {
  return (
    <a role="button" data-seatchip="1" aria-pressed={on ? 'true' : 'false'} aria-disabled={off ? 'true' : undefined} onClick={off ? undefined : onClick} title={title}
      style={{ ...mono, fontSize: '12px', padding: '4px 10px', borderRadius: '12px', whiteSpace: 'nowrap', cursor: off ? 'default' : 'pointer',
               border: `1px solid ${on ? C.gold : C.line}`, color: on ? C.gold : C.ink, backgroundColor: on ? C.card : 'transparent' }}>{children}</a>
  )
}

// At rest (the composer row): the seats as one small segmented row. The seat answering now shows its model and opens
// the model list on a press; every other seat is its name alone and switches this thread on ONE press (on the model the
// thread holds for that seat, else the seat's default). A seat that cannot answer is faded; its press opens the list,
// where its one enabling step is. `small` (a narrow pane): the current seat alone.
const DOT = { claude: C.gold, codex: '#8fb3c9', local: '#9fbf8f' }
// EFFICIENCY-2 (2026-12-21): on Claude, one more word beside the seat switches the thread between the top model (Fable)
// and the model new threads start on, in ONE press: "Fable" when another model answers, the new-thread model's name
// when Fable does. Not in a narrow pane (the list has it).
export function quickModel(seat, model, cat) {
  const s = ((cat && cat.seats) || []).find(x => x.seat === 'claude')
  if (seat !== 'claude' || !s || !s.usable || !s.top) return null
  const now = model || s.default_model || ''
  const back = s.new_model || 'opus'
  const id = now === s.top ? (back === s.top ? null : back) : s.top
  if (!id) return null
  const m = (s.models || []).find(x => x.id === id)
  return { id, label: m ? m.label : id }
}

export function SeatPill({ seat, model, cat, open, onToggle, onSeat, onModel, small }) {
  const seats = (cat && cat.seats) || [{ seat: 'claude', usable: true }, { seat: 'codex', usable: true }, { seat: 'local', usable: false }]
  const short = { claude: 'Claude', codex: 'Codex', local: 'Open' }
  const seg = (s, i) => {
    const here = s.seat === seat
    if (small && !here) return null
    const base = { ...mono, fontSize: small ? '11px' : '12px', padding: small ? '3px 8px' : '5px 10px', cursor: 'pointer', whiteSpace: 'nowrap', userSelect: 'none',
                   display: 'inline-flex', alignItems: 'center', gap: '6px', borderLeft: i && !small ? `1px solid ${C.line}` : 'none' }
    if (here) {
      return (
        <a key={s.seat} role="button" data-seatpill="1" data-seg={s.seat} aria-expanded={open ? 'true' : 'false'} onClick={() => onToggle()}
          title="answering this thread; press for its models and the other seats (or type /model)"
          style={{ ...base, color: open ? C.gold : C.ink, maxWidth: small ? '150px' : '220px', overflow: 'hidden' }}>
          <span style={{ width: '7px', height: '7px', borderRadius: '50%', flex: '0 0 auto', backgroundColor: DOT[s.seat] || C.gold }} />
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{seatLabel(seat, model, cat)}</span>
          <span aria-hidden="true" style={{ fontSize: '9px', color: C.dim }}>{open ? '▾' : '▴'}</span>
        </a>
      )
    }
    return (
      <a key={s.seat} role="button" data-seg={s.seat} data-usable={s.usable ? '1' : '0'} onClick={() => (s.usable ? onSeat(s.seat) : onToggle(s.seat))}
        title={s.usable ? `switch this thread to ${SEAT_WORD[s.seat]}` : `${SEAT_WORD[s.seat]}: ${s.why || 'not set up'}; press for the one step that turns it on`}
        style={{ ...base, color: C.dim, opacity: s.usable ? 1 : 0.45 }}>{short[s.seat] || s.seat}</a>
    )
  }
  const q = !small && onModel ? quickModel(seat, model, cat) : null
  const quick = q ? (
    <a key="quick" role="button" data-seg="quick" data-model={q.id} onClick={() => onModel('claude', q.id)}
      title={`answer this thread on ${q.label} from the next message (one press; /model ${q.id} does the same)`}
      style={{ ...mono, fontSize: '12px', padding: '5px 10px', cursor: 'pointer', whiteSpace: 'nowrap', userSelect: 'none', color: C.dim,
               display: 'inline-flex', alignItems: 'center', borderLeft: `1px solid ${C.line}` }}>{q.label}</a>
  ) : null
  const segs = seats.map(seg)
  const at = seats.findIndex(s => s.seat === seat)
  if (quick && at >= 0) segs.splice(at + 1, 0, quick)
  return (
    <span data-seatrow="1" data-nopick="1" style={{ display: 'inline-flex', alignItems: 'stretch', border: `1px solid ${open ? C.gold : C.line}`, borderRadius: '14px', overflow: 'hidden' }}>
      {segs}
    </span>
  )
}

// The list (pressed). onPick(seat, model) switches; onOpen(route) opens the place of a step in the pane.
export function SeatBoard({ seat, model, cat, onPick, onOpen, onClose, onRecheck, note, foot, focus }) {
  useEffect(() => {
    const k = (e) => { if (e.key === 'Escape') onClose && onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  // the seat that was pressed comes first, so its step is in view on a phone
  const seats = (cat && cat.seats) ? [...cat.seats].sort((a, b) => (b.seat === focus) - (a.seat === focus)) : null
  return (
    <div data-seatboard="1" data-nopick="1" data-corner-obstacle="seatboard" style={{ border: `1px solid ${C.line}`, borderRadius: '12px', backgroundColor: C.bg, padding: '10px 12px', marginTop: '8px',
                                     display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: 'min(360px, 50vh)', overflowY: 'auto' }}>
      {note ? <div role="status" style={{ ...mono, fontSize: '12px', color: C.ink }}>{note}</div> : null}
      {!seats ? <div style={{ ...mono, fontSize: '12px', color: C.dim }}>reading the seats…</div> : seats.map(s => {
        const here = s.seat === seat
        const held = here ? (model || s.default_model || '') : null
        return (
          <div key={s.seat} data-seat={s.seat} data-usable={s.usable ? '1' : '0'} style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'baseline', flexWrap: 'wrap', opacity: s.usable ? 1 : 0.5 }}>
              <span style={{ fontSize: '13px', color: here ? C.gold : C.ink }}>{s.label}</span>
              <span style={{ ...mono, fontSize: '10px', color: C.dim, letterSpacing: '0.06em' }}>{s.mode === 'gated' ? 'writes pass your Allow' : s.mode === 'read-only' ? 'reads only' : s.mode}</span>
            </div>
            {s.usable ? (
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {s.models.length === 0 ? (
                  <ModelChip on={here} onClick={() => onPick(s.seat, '')} title={`${s.label} on its default model`}>default</ModelChip>
                ) : s.models.map(m => (
                  <ModelChip key={m.id} on={here && held === m.id} off={m.usable === false} onClick={() => onPick(s.seat, m.default ? '' : m.id)}
                    title={m.usable === false ? `${m.id}: not installed at the endpoint` : `${s.label} · ${m.id}${m.default ? ' (this brain\'s default)' : ''}`}>{m.label}</ModelChip>
                ))}
              </div>
            ) : (
              <div style={{ ...mono, fontSize: '11px', color: C.dim, lineHeight: 1.5, wordBreak: 'break-word' }}>
                <span style={{ opacity: 0.7 }}>{s.why}{s.models.length ? ` · ${s.models.map(m => m.label).join(', ')}` : ''}</span>
                <div data-step="1" style={{ color: C.ink, marginTop: '2px', userSelect: 'all' }}>{s.step}</div>
                {s.route ? <a onClick={() => onOpen && onOpen(s.route)} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>open {s.route}</a> : null}
                {onRecheck ? <> · <a onClick={onRecheck} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>recheck</a></> : null}
              </div>
            )}
          </div>
        )
      })}
      {foot || null}
    </div>
  )
}

// The pill and its list together, for a page that holds the choice itself (the console's thread): a hook that returns
// { pill, board, cat } so the page puts the pill in its composer row and the list above it.
export function useSeatSwitch({ seat, model, thread, onPick, onOpen, small, open: openProp, setOpen: setOpenProp, note, foot }) {
  const [openSelf, setOpenSelf] = useState(false)
  const open = openProp !== undefined ? openProp : openSelf
  const setOpen = setOpenProp || setOpenSelf
  const [cat, setCat] = useState(null)
  const [focus, setFocus] = useState(null)
  useEffect(() => { loadSeats(thread).then(d => d && setCat(d)) }, [thread])
  useEffect(() => { if (open) loadSeats(thread).then(d => d && setCat(d)); else setFocus(null) }, [open, thread])
  return { pill: <SeatPill seat={seat} model={model} cat={cat} open={open} onToggle={(f) => { setFocus(f || null); setOpen(f ? true : !open) }} small={small}
                         onSeat={(s) => { onPick(s, undefined); setOpen(false) }} onModel={(s, m) => { onPick(s, m); setOpen(false) }} />,
           board: open ? <SeatBoard seat={seat} model={model} cat={cat} note={note} foot={foot} focus={focus} onClose={() => setOpen(false)}
                              onPick={(s, m) => { onPick(s, m); setOpen(false) }} onOpen={onOpen}
                              onRecheck={() => fetch('/cc/seats?fresh=1', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => d && setCat(d)).catch(() => {})} /> : null,
           cat, setFocus }
}
