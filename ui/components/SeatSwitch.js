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
//
// SEATS-3 (2026-12-21), hbar on the row "● Codex · GPT-6.1-Sol ▴ | Claude | Open": "why does this have GPT six but Claude
// doesn't have the model ... not just the seat that you're changing ... but the actual model is there too". So every
// seat shows its model at rest (the one this thread holds there, else the seat's default; a seat that cannot answer
// shows its missing step in a word), and pressing a seat opens that seat's own list: each model the seat itself lists
// (the Claude CLI's aliases and older ids, the Codex CLI's catalog, the address's models) with one line on what it is
// for. One press on a model switches seat and model together. A model the account refused is faded with the reason.
import { useEffect, useState } from 'react'

const C = { ink: 'var(--text)', dim: 'var(--muted)', gold: 'var(--accent)', card: 'var(--surface2)', line: 'var(--border)', bg: 'var(--surface)' }
const mono = { fontFamily: 'var(--font-mono, monospace)' }
export const SEAT_WORD = { claude: 'Claude', codex: 'Codex', local: 'Any model' }

// The pill's words: the seat, then the model's label from the catalog (or the seat's default model when none is held).
export function seatLabel(seat, model, cat) {
  const s = ((cat && cat.seats) || []).find(x => x.seat === seat)
  const id = model || (s && s.default_model) || ''
  const m = s && s.models.find(x => x.id === id)
  const name = SEAT_WORD[seat] || seat || 'Claude'
  return `${name} · ${id ? (m ? m.label : id) : 'default'}`
}

// At rest, a seat's words: 'Claude · Fable', 'Codex · GPT-6.1-Sol', 'Any · qwen3-30b', or its missing step ('Any · set up').
const SHORT = { claude: 'Claude', codex: 'Codex', local: 'Any' }
export function restLabel(s, held, tight) {
  const name = SHORT[s.seat] || s.seat
  const dot = tight ? ' ' : ' · '
  if (!s.usable) return `${name}${dot}${s.why === 'not signed in' ? 'sign in' : s.why === 'not installed on this box' ? 'install' : 'set up'}`
  const id = held || s.default_model || ''
  const m = (s.models || []).find(x => x.id === id)
  const lab = m ? m.label : id
  return id ? `${name}${dot}${lab}` : `${name}${dot}default`
}

// a phone-wide window: the row at rest drops its separators and arrows so every seat's model still fits
function useTight() {
  const q = '(max-width: 560px)'
  const [tight, setTight] = useState(() => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(q).matches)
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined
    const mq = window.matchMedia(q)
    const on = () => setTight(mq.matches)
    on()
    mq.addEventListener ? mq.addEventListener('change', on) : mq.addListener(on)
    return () => { mq.removeEventListener ? mq.removeEventListener('change', on) : mq.removeListener(on) }
  }, [])
  return tight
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

// One model in a seat's list: its name (and version), the one line on what it is for, faded with the reason when this
// account cannot use it. One press switches seat and model.
function ModelRow({ m, on, onClick }) {
  const off = m.usable === false
  return (
    <a role="button" data-modelrow={m.id} data-seatchip="1" aria-pressed={on ? 'true' : 'false'} aria-disabled={off ? 'true' : undefined}
      onClick={off ? undefined : onClick} title={off ? `${m.label}: ${m.why || 'not usable here'}` : (m.full || m.id)}
      style={{ display: 'flex', alignItems: 'baseline', gap: '10px', padding: '6px 10px', borderRadius: '10px', cursor: off ? 'default' : 'pointer',
               border: `1px solid ${on ? C.gold : 'transparent'}`, backgroundColor: on ? C.card : 'transparent', opacity: off ? 0.45 : 1, minWidth: 0 }}>
      <span style={{ ...mono, fontSize: '12.5px', color: on ? C.gold : C.ink, whiteSpace: 'nowrap', flex: '0 0 auto' }}>
        {m.label}{m.version ? <span style={{ color: C.dim }}> {m.version}</span> : null}
      </span>
      <span style={{ fontSize: '12px', color: C.dim, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {off ? (m.why || 'not usable here') : (m.line || '')}{m.default && !off ? ' · default' : ''}
      </span>
    </a>
  )
}

// At rest (the composer row): the seats as one small segmented row. The seat answering now shows its model and opens
// the model list on a press; every other seat is its name alone and switches this thread on ONE press (on the model the
// thread holds for that seat, else the seat's default). A seat that cannot answer is faded; its press opens the list,
// where its one enabling step is. `small` (a narrow pane): the current seat alone.
const DOT = { claude: C.gold, codex: '#8fb3c9', local: '#9fbf8f' }
// EFFICIENCY-2 (2026-12-21): on Claude, one more word beside the seat switches the thread between the top model (Fable)
// and the model new threads start on, in ONE press: "Fable" when another model answers, the new-thread model's name
// when Fable does. Not in a narrow pane or a tight row (SEATS-3 keeps every seat's model whole there; the list has it).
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

export function SeatPill({ seat, model, models, cat, open, focus, onToggle, onModel, small }) {
  const seats = (cat && cat.seats) || [{ seat: 'claude', usable: true, models: [] }, { seat: 'codex', usable: true, models: [] }, { seat: 'local', usable: false, models: [] }]
  const tight = useTight() && !small
  const seg = (s, i) => {
    const here = s.seat === seat
    if (small && !here) return null
    const held = here ? model : ((models || {})[s.seat] || '')
    const lit = open && (focus ? focus === s.seat : here)
    const base = { ...mono, fontSize: small || tight ? '11px' : '12px', padding: small ? '3px 8px' : tight ? '5px 7px' : '5px 10px', cursor: 'pointer', whiteSpace: 'nowrap', userSelect: 'none',
                   display: 'inline-flex', alignItems: 'center', gap: '6px', borderLeft: i && !small ? `1px solid ${C.line}` : 'none', minWidth: 0,
                   overflow: 'hidden', flex: here ? '0 1 auto' : '0 2 auto' }
    const words = restLabel(s, held, tight)
    return (
      <a key={s.seat} role="button" data-seg={s.seat} data-usable={s.usable ? '1' : '0'} {...(here ? { 'data-seatpill': '1' } : {})}
        aria-expanded={lit ? 'true' : 'false'} onClick={() => onToggle(s.seat)}
        title={here ? `${words}: answering this thread; press for ${SEAT_WORD[s.seat]}'s models (or type /model)`
          : s.usable ? `${words}: press for ${SEAT_WORD[s.seat]}'s models; one press on a model switches this thread`
          : `${SEAT_WORD[s.seat]}: ${s.why || 'not set up'}; press for the one step that turns it on`}
        style={{ ...base, color: lit ? C.gold : here ? C.ink : C.dim, opacity: s.usable ? 1 : 0.5, maxWidth: small ? '170px' : tight ? 'none' : here ? '230px' : '190px' }}>
        {here ? <span style={{ width: '7px', height: '7px', borderRadius: '50%', flex: '0 0 auto', backgroundColor: DOT[s.seat] || C.gold }} /> : null}
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{words}</span>
        {tight && !here ? null : <span aria-hidden="true" style={{ fontSize: '9px', color: C.dim, flex: '0 0 auto' }}>{lit ? '▾' : '▴'}</span>}
      </a>
    )
  }
  const q = !small && !tight && onModel ? quickModel(seat, model, cat) : null
  const quick = q ? (
    <a key="quick" role="button" data-seg="quick" data-model={q.id} onClick={() => onModel('claude', q.id)}
      title={`answer this thread on ${q.label} from the next message (one press; /model ${q.id} does the same)`}
      style={{ ...mono, fontSize: '12px', padding: '5px 10px', cursor: 'pointer', whiteSpace: 'nowrap', userSelect: 'none', color: C.dim,
               display: 'inline-flex', alignItems: 'center', flex: '0 0 auto', borderLeft: `1px solid ${C.line}` }}>{q.label}</a>
  ) : null
  const segs = seats.map(seg)
  const at = seats.findIndex(s => s.seat === seat)
  if (quick && at >= 0) segs.splice(at + 1, 0, quick)
  return (
    <span data-seatrow="1" data-nopick="1" style={{ display: 'inline-flex', alignItems: 'stretch', border: `1px solid ${open ? C.gold : C.line}`, borderRadius: '14px', overflow: 'hidden', minWidth: 0, maxWidth: '100%' }}>
      {segs}
    </span>
  )
}

// The list (pressed). onPick(seat, model) switches; onOpen(route) opens the place of a step in the pane.
export function SeatBoard({ seat, model, cat, onPick, onOpen, onClose, onRecheck, note, foot, focus, onFocus }) {
  useEffect(() => {
    const k = (e) => { if (e.key === 'Escape') onClose && onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  const [older, setOlder] = useState(false)
  const all = (cat && cat.seats) || null
  // pressed on one seat: that seat's own list (the others one press away at the top); /model alone: every seat
  const seats = all ? (focus ? all.filter(s => s.seat === focus) : all) : null
  return (
    <div data-seatboard="1" data-focus={focus || ''} data-nopick="1" data-corner-obstacle="seatboard" style={{ border: `1px solid ${C.line}`, borderRadius: '12px', backgroundColor: C.bg, padding: '10px 12px', marginTop: '8px',
                                     display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: 'min(420px, 55vh)', overflowY: 'auto' }}>
      {note ? <div role="status" style={{ ...mono, fontSize: '12px', color: C.ink }}>{note}</div> : null}
      {!seats ? <div style={{ ...mono, fontSize: '12px', color: C.dim }}>reading the seats…</div> : seats.map(s => {
        const here = s.seat === seat
        const held = here ? (model || s.default_model || '') : null
        const main = s.models.filter(m => !m.older)
        const old = s.models.filter(m => m.older)
        return (
          <div key={s.seat} data-seat={s.seat} data-usable={s.usable ? '1' : '0'} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'baseline', flexWrap: 'wrap' }}>
              <span style={{ fontSize: '13px', color: here ? C.gold : C.ink, opacity: s.usable ? 1 : 0.5 }}>{s.label}</span>
              <span style={{ ...mono, fontSize: '10px', color: C.dim, letterSpacing: '0.06em', opacity: s.usable ? 1 : 0.5 }}>{s.mode === 'gated' ? 'writes pass your Allow' : s.mode === 'read-only' ? 'reads only' : s.mode}</span>
              {focus && all ? (
                <span style={{ marginLeft: 'auto', display: 'inline-flex', gap: '10px' }}>
                  {all.filter(o => o.seat !== s.seat).map(o => (
                    <a key={o.seat} data-seattab={o.seat} onClick={() => onFocus && onFocus(o.seat)} title={`${o.label}'s models`}
                      style={{ ...mono, fontSize: '11px', color: C.dim, cursor: 'pointer', opacity: o.usable ? 1 : 0.5 }}>{o.label} ›</a>
                  ))}
                </span>
              ) : null}
            </div>
            {s.usable ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1px' }}>
                {main.length === 0 ? (
                  <ModelRow m={{ id: '', label: 'default', line: `${s.label} on its own default model` }} on={here} onClick={() => onPick(s.seat, '')} />
                ) : main.map(m => (
                  <ModelRow key={m.id} m={m} on={here && held === m.id} onClick={() => onPick(s.seat, m.default ? '' : m.id)} />
                ))}
                {old.length ? (
                  <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', alignItems: 'center', padding: '4px 10px 0' }}>
                    <a data-older="1" onClick={() => setOlder(!older)} style={{ ...mono, fontSize: '11px', color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>
                      {older ? 'fewer' : `${old.length} older versions`}</a>
                    {older ? old.map(m => (
                      <ModelChip key={m.id} on={here && held === m.id} off={m.usable === false} onClick={() => onPick(s.seat, m.id)}
                        title={m.usable === false ? `${m.id}: ${m.why || 'not usable here'}` : m.id}>{m.label}</ModelChip>
                    )) : null}
                  </div>
                ) : null}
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
export function useSeatSwitch({ seat, model, models, thread, onPick, onOpen, small, open: openProp, setOpen: setOpenProp, note, foot }) {
  const [openSelf, setOpenSelf] = useState(false)
  const open = openProp !== undefined ? openProp : openSelf
  const setOpen = setOpenProp || setOpenSelf
  const [cat, setCat] = useState(null)
  const [focus, setFocus] = useState(null)
  useEffect(() => { loadSeats(thread).then(d => d && setCat(d)) }, [thread])
  useEffect(() => { if (open) loadSeats(thread).then(d => d && setCat(d)); else setFocus(null) }, [open, thread])
  // a press on a seat opens that seat's list; a second press on the same seat closes it
  const toggle = (f) => {
    if (open && (focus === f || (!focus && f === seat))) { setOpen(false); return }
    setFocus(f || null); setOpen(true)
  }
  return { pill: <SeatPill seat={seat} model={model} models={models} cat={cat} open={open} focus={focus} onToggle={toggle} small={small}
                         onModel={(s, m) => { onPick(s, m); setOpen(false) }} />,
           board: open ? <SeatBoard seat={seat} model={model} cat={cat} note={note} foot={foot} focus={focus} onFocus={setFocus} onClose={() => setOpen(false)}
                              onPick={(s, m) => { onPick(s, m); setOpen(false) }} onOpen={onOpen}
                              onRecheck={() => fetch('/cc/seats?fresh=1', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => d && setCat(d)).catch(() => {})} /> : null,
           cat, setFocus }
}
