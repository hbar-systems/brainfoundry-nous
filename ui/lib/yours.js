// Yours to do (PRESS-TALK-1, 2026-12-03). hbar, verbatim: "things pop up that I gotta do and I can hide them ...
// telegram I can't interact". A small dock in a corner of /talk and /wall: what waits on him, as small cards, each
// with its full link and one press to do it or send its word; a hide per card and for the dock, both remembered in
// this browser; a count on the folded dock. Pure functions, no DOM: tests/test_cc_presstalk.py runs them under node;
// ui/components/YoursDock.js draws them.
//
// Sources (all existing doors, read only; the presses use doors that exist too):
//   GET /cc/permits      pending cards (writes gated by his Allow)   -> kind card: allow / deny
//   GET /cc/dashboard    live.words, the steward's waiting words     -> kind word: send the word as is
//   GET /cc/actions      jobs whose report asks him (options)        -> kind job:  one press per option, or done
//                        next rows that wait on his word             -> kind next: take
//   GET /api/bf/tasks    his own tasks due by the end of today       -> kind task: done
//
//   items(src, origin, now)   one list, the order above, each { key, kind, text, sub, link, acts: [{ id, label, word? }] }
//   shown(list, hidden)       the cards not hidden
//   hide(hidden, key)         the hidden keys with this one (kept to the last 400)
//   prune(hidden, list)       the hidden keys still on the list (a gone item's key is dropped)
//   badge(list, hidden)       the count on the folded dock
//   STORE                     the localStorage keys: hidden cards, the dock folded

const STORE = { hidden: 'cc.yours.hidden', off: 'cc.yours.off' }
const HANDS_RE = /\b(on (his|hbar'?s?|my|your|the owner'?s?) word|his hands|hbar (word|decides|rules)|only (he|hbar) can|needs you)\b/i

const one = (s, n) => String(s == null ? '' : s).replace(/\s+/g, ' ').trim().slice(0, n)

function abs(origin, route) {
  const o = String(origin || '').replace(/\/+$/, '')
  return o + route
}

function endOfDay(now) {
  const d = new Date(now)
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1).getTime()
}

function items(src, origin, now) {
  const s = src || {}
  const out = []
  for (const p of s.permits || []) {
    if (!p || !p.id) continue
    out.push({ key: 'c' + p.id, kind: 'card', text: one(p.summary || 'a card waits for your Allow', 200), sub: one([p.platform, p.method].filter(Boolean).join(' '), 60),
               link: abs(origin, '/permits'), acts: [{ id: 'allow', label: 'allow' }, { id: 'deny', label: 'deny' }], raw: p })
  }
  for (const w of s.words || []) {
    if (!w || !w.word) continue
    out.push({ key: 'w' + one(w.word, 200), kind: 'word', text: one(w.what || w.repo, 200), sub: one(w.repo, 120),
               link: abs(origin, '/cc/files/raw?path=' + encodeURIComponent('ops/steward/queue.md')),
               acts: [{ id: 'send', label: 'send "' + one(w.word, 80) + '"', word: one(w.word, 200) }], raw: w })
  }
  const a = s.actions || {}
  for (const j of a.jobs || []) {
    if (!j || !j.id) continue
    const opts = (j.options || []).map(o => one(o, 120)).filter(Boolean).slice(0, 4)
    out.push({ key: 'j' + j.id, kind: 'job', text: one(j.title || j.id, 200), sub: one(j.line || j.status, 200), link: abs(origin, '/tasks'),
               acts: opts.length ? opts.map(o => ({ id: 'rule', label: o, word: o })) : [{ id: 'done', label: 'done' }], raw: j })
  }
  for (const n of a.next || []) {
    if (!n || !n.id || !HANDS_RE.test((n.what || '') + ' ' + (n.why || ''))) continue
    out.push({ key: 'n' + n.id, kind: 'next', text: one(n.what, 200), sub: one(n.why, 200), link: abs(origin, '/tasks'),
               acts: [{ id: 'take', label: 'take' }], raw: n })
  }
  const end = endOfDay(now == null ? Date.now() : now)
  for (const t of s.tasks || []) {
    if (!t || t.done || t.id == null || !t.due) continue
    const due = Date.parse(t.due)
    if (isNaN(due) || due >= end) continue
    out.push({ key: 't' + t.id, kind: 'task', text: one(t.text, 200), sub: due < (now == null ? Date.now() : now) ? 'past due' : 'today', link: abs(origin, '/tasks'),
               acts: [{ id: 'done', label: 'done' }], raw: t })
  }
  return out
}

const shown = (list, hidden) => { const h = new Set(hidden || []); return (list || []).filter(x => !h.has(x.key)) }
const hide = (hidden, key) => [...(hidden || []).filter(k => k !== key), key].slice(-400)
const prune = (hidden, list) => { const have = new Set((list || []).map(x => x.key)); return (hidden || []).filter(k => have.has(k)) }
const badge = (list, hidden) => shown(list, hidden).length

function readHidden(store) {
  try { const v = JSON.parse(store.getItem(STORE.hidden) || '[]'); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : [] } catch { return [] }
}
function readOff(store) { try { return store.getItem(STORE.off) === '1' } catch { return false } }

module.exports = { STORE, items, shown, hide, prune, badge, readHidden, readOff }
