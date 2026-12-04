// The corners of the console (CORNERS-1, 2026-12-03). hbar, with a screenshot of /systems where the "1 answer ready"
// chip sat on the wall/columns switch: "these issues in corners should never happen across the system".
//
// One registry for every small fixed element that lives in a corner of the window (the answers chip, Ask hbar and
// its panel, the "yours to do" dock, the radio strip, the new-version toast, the chat's mind panel and focus exit).
// An element joins a corner with an order (low = nearest the corner); one layout pass places every member so that:
//   - no two members ever meet (each goes past the ones placed before it: a stack, with a gap);
//   - none covers a control of the page (buttons, text boxes, links, also inside same-origin panes): it climbs over
//     them, at most 60 percent of the window (CHIP-1's rule for Ask hbar, 2026-11-27, now for every member), else it
//     goes to the mirror corner of the same edge (above or under what is there); a member that can grow is first
//     shrunk to the free room in its own corner; with no place left anywhere it keeps its own corner;
//   - all sit inside the window, under the nav, off the phone's safe-area insets (env(safe-area-inset-*));
//   - each gets --corner-room (px from its start to the far limit), the max-height a growing member uses.
//
// Use:  const ref = useCorner('bl', { order: 0, name: 'answers' }); <a ref={ref} ...>   (no left/right/top/bottom
// in the element's own style: the registry writes those and position:fixed). Options: order, name, after (the name
// of a member it belongs to: it goes to that member's corner, right after it), grow (it has a scrolling part that
// takes max-height from var(--corner-room): it may be placed shrunk, never under 120 px, before it moves), min (least distance from the window
// edge, px; a page header under it), phoneMin (the same under 600 px), active (false: out of the registry, the
// element places itself, e.g. while the radio is dragged). Members carry data-corner=<corner>, data-corner-name and
// data-corner-at=<l|r><top|bottom> (where it sits now); a layout that moved a member fires window 'cc-corners'.
// tests/browser/test_corners.py fails a page where two fixed boxes meet or a member covers a control.
//
// Obstacles (CORNERS-2, 2026-12-04; hbar, the "1 answer ready" chip on the text he was typing on /talk: "i thought we
// would take care of corner items?"): a page's bottom bar (the composer, a wall's line) carries data-corner-obstacle.
// An obstacle is hard, like a placed member: no member ever lands on it, also in the fallbacks that ignore the page's
// controls; climbing over it does not count against the 60 percent; its size is watched, so a composer that grows as
// he types (or that he drags taller) lifts the stack at once. A member with no place clear of members and obstacles
// anywhere is hidden (data-corner-crowded) until there is room again, never put on the bar.
import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'

export const CORNERS = ['tl', 'tr', 'bl', 'br']
export const GAP = 8
export const EDGE = 12
const TOP_GAP = 10
const CLIMB = 0.6
const GROW_MIN = 120                 // a member that can grow is never squeezed below this
const OBSTACLE = '[data-corner-obstacle]'
const INTERACTIVE = 'button, textarea, input, select, a[href], a[onclick], [role="button"], [contenteditable="true"]'

const members = new Map()           // el -> {el, corner, order, name, after, min, phoneMin, seq}
let seq = 0
let raf = 0
let wired = false
let ro = null                         // one ResizeObserver: members and obstacles

const useIso = typeof window === 'undefined' ? useEffect : useLayoutEffect

function overlaps(a, b) {
  return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom
}

// Every visible control of the page and of its same-origin panes, in window coordinates; corner members skipped.
export function controlRects(doc = document) {
  const out = []
  const walk = (d, dx, dy, depth) => {
    let list = []
    try { list = d.querySelectorAll(INTERACTIVE + ', iframe') } catch (e) { return }
    for (const e of list) {
      if (e.closest && e.closest('[data-corner]')) continue
      const r = e.getBoundingClientRect()
      if (r.width < 1 || r.height < 1) continue
      const view = d.defaultView
      const cs = view && view.getComputedStyle ? view.getComputedStyle(e) : null
      if (cs && (cs.visibility === 'hidden' || cs.display === 'none' || cs.pointerEvents === 'none')) continue
      if (e.tagName === 'IFRAME') {
        if (depth > 1) continue
        let inner = null
        try { inner = e.contentDocument } catch (err) { inner = null }
        if (inner) walk(inner, dx + r.left + e.clientLeft, dy + r.top + e.clientTop, depth + 1)
        continue
      }
      out.push({ left: r.left + dx, top: r.top + dy, right: r.right + dx, bottom: r.bottom + dy })
    }
  }
  walk(doc, 0, 0, 0)
  return out
}

// Every visible obstacle of the page (not inside panes: a pane's composer is the pane's business), watched for size.
export function obstacleRects(doc = document) {
  const out = []
  let list = []
  try { list = doc.querySelectorAll(OBSTACLE) } catch (e) { return out }
  for (const e of list) {
    if (e.closest && e.closest('[data-corner]')) continue
    const r = e.getBoundingClientRect()
    if (r.width < 1 || r.height < 1) continue
    const cs = window.getComputedStyle ? window.getComputedStyle(e) : null
    if (cs && (cs.visibility === 'hidden' || cs.display === 'none')) continue
    if (ro) { try { ro.observe(e) } catch (err) {} }
    out.push({ left: r.left, top: r.top, right: r.right, bottom: r.bottom, ob: true })
  }
  return out
}

function visible(el) {
  if (!el || !el.isConnected) return false
  return el.offsetWidth > 0 || el.offsetHeight > 0
}

// The phone's safe-area insets in px (0 elsewhere), read through one hidden probe.
let probe = null
function insets() {
  if (!probe) {
    probe = document.createElement('div')
    probe.setAttribute('aria-hidden', 'true')
    probe.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none;width:0;height:0;' +
      'padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)'
    document.body.appendChild(probe)
  }
  const cs = window.getComputedStyle(probe)
  return { t: parseFloat(cs.paddingTop) || 0, r: parseFloat(cs.paddingRight) || 0, b: parseFloat(cs.paddingBottom) || 0, l: parseFloat(cs.paddingLeft) || 0 }
}

function navBottom() {
  const nav = document.querySelector('nav.bf-nav')
  if (!nav) return 0
  const r = nav.getBoundingClientRect()
  return r.height > 0 && r.bottom > 0 ? Math.round(r.bottom) : 0
}

const MIRROR = { tl: 'tr', tr: 'tl', bl: 'br', br: 'bl' }

function minOf(m, vw) {
  return vw < 600 && m.phoneMin != null ? m.phoneMin : (m.min || 0)
}

function put(m, corner, d, ins, room) {
  const s = m.el.style
  const left = corner[1] === 'l', top = corner[0] === 't'
  const want = {
    position: 'fixed',
    left: left ? (EDGE + ins.l) + 'px' : 'auto', right: left ? 'auto' : (EDGE + ins.r) + 'px',
    top: top ? d + 'px' : 'auto', bottom: top ? 'auto' : d + 'px',
  }
  let changed = false
  for (const k in want) if (s[k] !== want[k]) { s[k] = want[k]; changed = true }
  const rm = Math.max(80, Math.floor(room)) + 'px'
  if (s.getPropertyValue('--corner-room') !== rm) s.setProperty('--corner-room', rm)
  const at = (left ? 'l' : 'r') + (top ? 'top' : 'bottom')
  if (m.el.dataset.cornerAt !== at) m.el.dataset.cornerAt = at
  return changed
}

// One pass over every member, nearest-the-corner first (order, then arrival). Each takes the first place, counted
// from its corner's edge, that meets no member placed before it (a hard rule) and no control of the page (climbing
// over them, at most CLIMB of the window), in its own corner, else the mirror corner of the same edge; failing
// that, the first place that meets no member, ignoring the page. Every member gets --corner-room: the px from where
// it starts to the far limit (the nav for the bottom corners, the window's edge for the top ones), which a member
// that can grow (a dock's list, a panel) uses as its max-height, so it shrinks before it would meet anything.
export function layout() {
  if (typeof window === 'undefined' || !members.size) return
  const vw = window.innerWidth
  const vh = window.innerHeight
  const ins = insets()
  const nb = navBottom()
  const base = { tl: (nb || ins.t) + (nb ? TOP_GAP : EDGE), bl: EDGE + ins.b }
  base.tr = base.tl; base.br = base.bl
  const far = { t: vh - EDGE - ins.b, b: vh - (nb ? nb + GAP : EDGE + ins.t) }   // the furthest a member may reach
  const list = Array.from(members.values()).filter(m => visible(m.el)).sort((a, b) => (a.order - b.order) || (a.seq - b.seq))
  const controls = list.length ? controlRects() : []
  const placed = obstacleRects()     // hard from the start: no member lands on a page's bottom bar
  const cursor = { ...base }
  const where = {}
  const rectAt = (c, d, w, h) => {
    const left = c[1] === 'l' ? EDGE + ins.l : vw - EDGE - ins.r - w
    const top = c[0] === 't' ? d : vh - d - h
    return { left, right: left + w, top, bottom: top + h }
  }
  const pad = (r) => ({ left: r.left - 4, right: r.right + 4, top: r.top - 4, bottom: r.bottom + 4 })
  const hitsOf = (me, page) => placed.filter(r => overlaps(pad(me), r)).concat(page ? controls.filter(r => overlaps(pad(me), r)) : [])
  // the free px from d toward the far side in a column w wide: up to the first placed member (or control) or the limit
  const roomAt = (c, d, w, page) => {
    const limit = c[0] === 't' ? far.t : far.b
    let room = limit - d
    const col = rectAt(c, d, w, Math.max(1, limit - d))
    for (const r of hitsOf(col, page)) {
      const dist = (c[0] === 't' ? r.top - d : (vh - r.bottom) - d) - GAP
      if (dist >= 0) room = Math.min(room, dist)
    }
    return room
  }
  // the first distance from the edge where a w x h box fits, or null
  const tryAt = (m, c, page, w, h) => {
    const limit = c[0] === 't' ? far.t : far.b
    let d = Math.max(cursor[c], minOf(m, vw))
    let free = 0                     // px climbed over obstacles only: not counted against CLIMB
    for (let i = 0; i < 32; i++) {
      if (d + h > limit) return null
      const hits = hitsOf(rectAt(c, d, w, h), page)
      if (!hits.length) return d
      const next = c[0] === 't' ? Math.ceil(Math.max(...hits.map(r => r.bottom)) + GAP) : Math.ceil(vh - Math.min(...hits.map(r => r.top)) + GAP)
      if (next <= d) return null
      if (hits.every(r => r.ob)) free += next - d
      else if (page && next - base[c] - free > vh * CLIMB) return null
      d = next
    }
    return null
  }
  let moved = false
  for (const m of list) {
    const w = m.el.offsetWidth, h = m.el.offsetHeight
    const own = m.after && where[m.after] ? where[m.after] : m.corner
    const sides = m.after && where[m.after] ? [own] : [own, MIRROR[own]]
    // its own corner at full size, then (a member that can grow) shrunk to its free room there, then the mirror
    // corner the same way; all of that with the page's controls respected first, then without them
    const tries = []
    for (const page of [true, false]) {
      for (const c of sides) {
        tries.push([c, page, h])
        if (m.grow && h > GROW_MIN) tries.push([c, page, GROW_MIN])
      }
    }
    let c = own, d = null, page = false
    for (const [cc, pg, hh] of tries) { d = tryAt(m, cc, pg, w, hh); if (d !== null) { c = cc; page = pg; break } }
    let crowded = false
    if (d === null) {                                                              // no place at all: its own corner,
      c = own; d = Math.max(cursor[c], minOf(m, vw))                               // hidden if that is on a bar
      crowded = hitsOf(rectAt(c, d, w, m.grow ? Math.min(h, GROW_MIN) : h), false).some(r => r.ob)
    }
    if (crowded !== (m.el.dataset.cornerCrowded === '1')) {
      if (crowded) { m.el.dataset.cornerCrowded = '1'; m.el.style.visibility = 'hidden' }
      else { delete m.el.dataset.cornerCrowded; m.el.style.visibility = '' }
      moved = true
    }
    if (crowded) continue
    const room = roomAt(c, d, w, page)
    moved = put(m, c, d, ins, room) || moved
    const hEff = m.grow ? Math.min(h, Math.max(GROW_MIN, room)) : h
    placed.push(rectAt(c, d, w, hEff))
    cursor[c] = d + hEff + GAP
    if (m.name) where[m.name] = c
  }
  // a member that moved may carry something placed over it (the radio's player square): say so
  if (moved) { try { window.dispatchEvent(new Event('cc-corners')) } catch (e) {} }
}

export function schedule() {
  if (typeof window === 'undefined' || raf) return
  raf = window.requestAnimationFrame(() => { raf = 0; layout() })
}

function wire() {
  if (wired || typeof window === 'undefined') return
  wired = true
  window.addEventListener('resize', schedule)
  window.addEventListener('orientationchange', schedule)
  // the page's controls move without telling anyone (a pane opens, a composer grows): look again now and then
  setInterval(() => { if (members.size && document.visibilityState === 'visible') schedule() }, 1500)
  if (typeof ResizeObserver !== 'undefined') ro = new ResizeObserver(schedule)
}

export function register(el, opts) {
  wire()
  const m = { el, corner: opts.corner, order: Number(opts.order) || 0, name: opts.name || '', after: opts.after || '', grow: !!opts.grow, min: opts.min, phoneMin: opts.phoneMin, seq: ++seq }
  members.set(el, m)
  el.dataset.corner = m.corner
  if (m.name) el.dataset.cornerName = m.name
  if (ro) ro.observe(el)
  layout()
  return () => {
    if (members.get(el) !== m) return
    members.delete(el)
    if (ro) ro.unobserve(el)
    delete el.dataset.corner
    delete el.dataset.cornerAt
    if (el.dataset.cornerCrowded) { delete el.dataset.cornerCrowded; el.style.visibility = '' }
    schedule()
  }
}

// For tests and the page check: who is where.
export function snapshot() {
  return Array.from(members.values()).map(m => ({ name: m.name, corner: m.corner, order: m.order, shown: visible(m.el) }))
}

export function useCorner(corner, opts = {}) {
  const st = useRef({ el: null, off: null, o: null })
  const o = { corner, order: opts.order || 0, name: opts.name || '', after: opts.after || '', grow: !!opts.grow, min: opts.min, phoneMin: opts.phoneMin, active: opts.active !== false && CORNERS.includes(corner) }
  st.current.o = o
  const sync = useCallback(() => {
    const s = st.current
    if (s.off) { s.off(); s.off = null }
    if (s.el && s.o.active) s.off = register(s.el, s.o)
  }, [])
  useIso(() => { sync() }, [o.corner, o.order, o.name, o.after, o.grow, o.min, o.phoneMin, o.active])
  useEffect(() => () => { const s = st.current; if (s.off) { s.off(); s.off = null } }, [])
  return useCallback((el) => {
    const s = st.current
    if (el === s.el) return
    s.el = el
    sync()
  }, [sync])
}
