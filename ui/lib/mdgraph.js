// One markdown note as a relationship diagram (MD-DIAGRAM-1, SEQ-1106-ec263a, 2026-11-28; memo 2026-10-11 #16:
// "md is input, visual is output, inside the console"). Pure functions, no React: the note's headings, the files,
// memories ([[name]]) and web links it names, and its terms (bold phrases, IDs like WORKERS-1, names that recur
// across sections) become nodes; a heading holds its sub-headings, a section points at what it names. A term that
// two sections share is the bridge between them, which is the relationship the outline view cannot show.
// ui/components/MdDiagram.js draws it; tests/test_cc_bridge.py runs this under node.
const { parseMd, extractRefs } = require('./mdview')

const STOP = new Set(('A An And Are As At Be But By Do For From Has Have He His I If In Into Is It Its No Not Of On Or ' +
  'Our She So That The Their Then There These They This To Was We What When Where Which Who Why Will With You Your ' +
  'Every Each One Two Three All Any Never Always Only Also Now Here Done Next Today Yes See How Use New Old').split(' '))
const ID = /\b[A-Z][A-Z0-9]{1,}-\d+[a-z]?\b/g
const WIKI = /\[\[([^\]|#\n]{1,80})(?:\|[^\]\n]*)?\]\]/g
const BOLD = /(\*\*|__)([^*_\n]{2,48}?)\1/g

function clean(s) { return String(s || '').replace(/\[\[([^\]|]+)(?:\|([^\]]*))?\]\]/g, (m, a, b) => b || a).replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[`*]/g, '').replace(/__/g, '').replace(/\s+/g, ' ').trim() }
function short(s, n) { s = clean(s); return s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s }
function hostOf(u) { const m = /^https?:\/\/([^/?#]+)/i.exec(u); return m ? m[1].replace(/^www\./, '') : u }
// a named file as the Files pane opens it (MdView's rule): a bare name sits beside the note, a path with a folder is
// taken as written; a command in a code span ("python3 scripts/jobs.py") keeps only its path-like word
function fileTarget(t, base) {
  let s = String(t || '').trim()
  if (/\s/.test(s)) { const w = s.split(/\s+/).filter(x => /[\w-]\.[A-Za-z][A-Za-z0-9]{0,5}$/.test(x) && !/^-/.test(x)); if (!w.length) return null; s = w[w.length - 1] }
  s = s.replace(/[),.;:]+$/, '')
  if (!s) return null
  return s.startsWith('/') || s.includes('/') || !base ? s : `${base}/${s}`
}
function stripFences(t) {
  const out = []; let fence = false
  for (const ln of String(t || '').split('\n')) { if (/^\s*(```|~~~)/.test(ln)) { fence = !fence; continue } if (!fence) out.push(ln) }
  return out.join('\n')
}

// a section's own text (title + blocks, not its children)
function ownText(sec) {
  const parts = [sec.title || '']
  for (const b of sec.blocks || []) {
    if (b.type === 'md') parts.push(b.text)
    else if (b.type === 'table') { parts.push(b.head.join(' | ')); b.rows.forEach(r => parts.push(r.join(' | '))) }
    else if (b.type === 'tasks') b.items.forEach(it => parts.push(it.text))
  }
  return parts.join('\n')
}

// recurring capitalised names inside sentences (not the first word of one); counted per section
function properNames(text) {
  const found = []
  const t = stripFences(text).replace(/`[^`]*`/g, ' ').replace(/\]\([^)]*\)/g, ']').replace(/https?:\/\/\S+/g, ' ')
  const re = /(^|[.!?:;]\s+|\n\s*(?:[-*+]|\d+\.)?\s*|\s)([A-Z][a-z][A-Za-z0-9]{2,}(?:\s+[A-Z][a-z][A-Za-z0-9]{2,}){0,2})/g
  let m
  while ((m = re.exec(t))) {
    const lead = m[1]
    if (lead !== ' ' && lead !== '\t') continue // sentence or line start: an ordinary capital
    if (STOP.has(m[2].split(/\s+/)[0])) continue
    found.push(m[2])
  }
  return found
}

// md -> { title, nodes: [{ id, kind, label, full, level, target, sections }], edges: [{ a, b, kind }] }
// kind: doc | heading | file | memory | url | term. opts: { path, maxTerms (24), maxNodes (160) }
function mdGraph(md, opts = {}) {
  const parsed = parseMd(md)
  const path = opts.path || ''
  const base = path.lastIndexOf('/') > 0 ? path.slice(0, path.lastIndexOf('/')) : ''
  const fname = (path.split('/').pop() || 'note').replace(/\.(md|markdown)$/i, '')
  const metaName = parsed.meta && /^name:\s*(.+)$/m.exec(parsed.meta)
  const tops = parsed.root.children
  const soleH1 = tops.length === 1 && tops[0].level === 1 ? tops[0] : null
  const title = clean(soleH1 ? soleH1.title : (metaName ? metaName[1] : fname))

  const nodes = [], byId = {}, edges = [], ekeys = new Set()
  const add = (n) => { if (!byId[n.id]) { n.sections = []; byId[n.id] = n; nodes.push(n) } return byId[n.id] }
  const link = (a, b, kind) => { if (a === b) return; const k = a + '>' + b; if (ekeys.has(k)) return; ekeys.add(k); edges.push({ a, b, kind }) }
  const resolve = (t) => (t.startsWith('/') ? t : (base ? `${base}/${t}` : t))

  add({ id: 'doc', kind: 'doc', label: short(title, 40), full: title, level: 0, target: path || null })
  const secs = [] // [sec, nodeId, parentId]
  const walk = (sec, parent) => {
    const id = sec === soleH1 ? 'doc' : sec.id
    if (id !== 'doc') { add({ id, kind: 'heading', label: short(sec.title, 34), full: clean(sec.title), level: sec.level, target: null }); link(parent, id, 'holds') }
    secs.push([sec, id])
    sec.children.forEach(c => walk(c, id))
  }
  secs.push([parsed.root, 'doc'])
  tops.forEach(s => walk(s, 'doc'))

  // what each section names
  const termHits = {} // key -> { label, bold, secs: Set, n }
  const hit = (key, label, sid, bold) => { const h = termHits[key] || (termHits[key] = { label, bold: false, secs: new Set(), n: 0 }); h.secs.add(sid); h.n++; if (bold) h.bold = true }
  for (const [sec, sid] of secs) {
    const text = ownText(sec)
    if (!text.trim()) continue
    for (const r of extractRefs(text)) {
      if (r.kind === 'url') { const n = add({ id: 'u:' + r.target, kind: 'url', label: short(r.label !== r.target ? r.label : hostOf(r.target), 28), full: r.target, level: 9, target: r.target }); n.sections.push(sid); link(sid, n.id, 'names') }
      else { const t = fileTarget(r.target, base); if (!t) continue; const n = add({ id: 'f:' + t, kind: 'file', label: short(t.split('/').pop(), 28), full: t, level: 9, target: t }); n.sections.push(sid); link(sid, n.id, 'names') }
    }
    const body = stripFences(text)
    let m
    WIKI.lastIndex = 0
    while ((m = WIKI.exec(body))) {
      const name = m[1].trim(); const t = resolve(/\.(md|markdown)$/i.test(name) ? name : name + '.md')
      const n = add({ id: 'm:' + name, kind: 'memory', label: short(name.replace(/^(feedback|project|reference|user)_/, ''), 28), full: name, level: 9, target: t })
      n.sections.push(sid); link(sid, n.id, 'names')
    }
    const plain = body.replace(/`[^`]*`/g, ' ')
    BOLD.lastIndex = 0
    while ((m = BOLD.exec(plain))) { const w = m[2].trim(); if (!w || /[:.]$/.test(w) || w.split(/\s+/).length > 5) continue; hit(w.toLowerCase(), w, sid, true) }
    ID.lastIndex = 0
    while ((m = ID.exec(plain))) hit(m[0], m[0], sid, true)
    for (const w of properNames(text)) hit(w.toLowerCase(), w, sid, false)
  }
  // a term earns a node when bold or an ID (said on purpose), or when it recurs in two sections
  const maxTerms = opts.maxTerms == null ? 24 : opts.maxTerms
  const terms = Object.entries(termHits)
    .filter(([k, h]) => h.bold || h.secs.size >= 2)
    .filter(([k, h]) => !nodes.some(n => n.kind === 'heading' && n.full.toLowerCase() === k))
    .sort((x, y) => (y[1].secs.size - x[1].secs.size) || (y[1].n - x[1].n) || x[1].label.localeCompare(y[1].label))
    .slice(0, maxTerms)
  for (const [k, h] of terms) {
    const n = add({ id: 't:' + k, kind: 'term', label: short(h.label, 26), full: h.label, level: 9, target: null, count: h.n })
    for (const sid of h.secs) { n.sections.push(sid); link(sid, n.id, 'mentions') }
  }
  // too many nodes: drop the deepest headings' leaves first (their references fold into the parent)
  const maxNodes = opts.maxNodes || 160
  if (nodes.length > maxNodes) return prune({ title, nodes, edges }, maxNodes)
  return { title, nodes, edges }
}

function prune(g, max) {
  const keep = g.nodes.slice().sort((a, b) => rank(a) - rank(b)).slice(0, max)
  const ok = new Set(keep.map(n => n.id))
  return { title: g.title, nodes: g.nodes.filter(n => ok.has(n.id)), edges: g.edges.filter(e => ok.has(e.a) && ok.has(e.b)), pruned: g.nodes.length - ok.size }
}
function rank(n) { return n.kind === 'doc' ? 0 : n.kind === 'heading' ? n.level : n.kind === 'term' ? 8 - Math.min(n.sections.length, 4) : 7 }

function neighbours(g, id) {
  const out = new Set()
  for (const e of g.edges) { if (e.a === id) out.add(e.b); else if (e.b === id) out.add(e.a) }
  return out
}

// A small deterministic force layout (no library, no randomness): seeded on rings by distance from the note,
// then springs on edges, repulsion between all pairs, a pull to the centre. Returns { id: [x, y] } inside w x h.
function layout(g, w = 1000, h = 700, iters = 260) {
  const n = g.nodes.length, idx = {}
  g.nodes.forEach((v, i) => { idx[v.id] = i })
  const depth = new Array(n).fill(-1), order = []
  if (n) { depth[0] = 0; order.push(0) }
  const adj = g.nodes.map(() => [])
  for (const e of g.edges) { const a = idx[e.a], b = idx[e.b]; if (a == null || b == null) continue; adj[a].push(b); adj[b].push(a) }
  for (let q = 0; q < order.length; q++) for (const j of adj[order[q]]) if (depth[j] < 0) { depth[j] = depth[order[q]] + 1; order.push(j) }
  g.nodes.forEach((v, i) => { if (depth[i] < 0) { depth[i] = 3; order.push(i) } })
  const ring = {}
  order.forEach(i => { (ring[depth[i]] = ring[depth[i]] || []).push(i) })
  const R = Math.min(w, h) * 0.42, maxD = Math.max(1, ...Object.keys(ring).map(Number))
  const x = new Float64Array(n), y = new Float64Array(n)
  for (const d of Object.keys(ring)) {
    const list = ring[d], r = (Number(d) / maxD) * R
    list.forEach((i, k) => { const a = (k / list.length) * Math.PI * 2 + Number(d) * 0.7; x[i] = Math.cos(a) * r; y[i] = Math.sin(a) * r })
  }
  const area = w * h, kk = Math.sqrt(area / Math.max(n, 1)) * 0.62
  let temp = Math.min(w, h) / 8
  const dx = new Float64Array(n), dy = new Float64Array(n)
  for (let it = 0; it < iters; it++) {
    dx.fill(0); dy.fill(0)
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      let ex = x[i] - x[j], ey = y[i] - y[j]; let d2 = ex * ex + ey * ey
      if (d2 < 0.01) { ex = 0.1 * ((i % 3) - 1 || 1); ey = 0.1; d2 = 0.02 }
      const f = (kk * kk) / d2
      dx[i] += ex * f; dy[i] += ey * f; dx[j] -= ex * f; dy[j] -= ey * f
    }
    for (const e of g.edges) {
      const a = idx[e.a], b = idx[e.b]; if (a == null || b == null) continue
      const ex = x[a] - x[b], ey = y[a] - y[b], d = Math.sqrt(ex * ex + ey * ey) || 0.01
      const want = e.kind === 'holds' ? kk * 0.9 : kk * 0.7
      const f = (d - want) / d * 0.5
      dx[a] -= ex * f; dy[a] -= ey * f; dx[b] += ex * f; dy[b] += ey * f
    }
    for (let i = 0; i < n; i++) {
      dx[i] -= x[i] * 0.02; dy[i] -= y[i] * 0.02
      if (i === 0) continue // the note stays at the centre
      const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) || 1, s = Math.min(d, temp) / d
      x[i] += dx[i] * s; y[i] += dy[i] * s
    }
    temp *= 0.985
  }
  if (n) { x[0] = 0; y[0] = 0 }
  // fit into the box with a margin for labels, the note kept at the centre
  let ax = 1, ay = 1
  for (let i = 0; i < n; i++) { ax = Math.max(ax, Math.abs(x[i])); ay = Math.max(ay, Math.abs(y[i])) }
  const mx = 90, my = 40, s = Math.min((w / 2 - mx) / ax, (h / 2 - my) / ay, 3), pos = {}
  const px = g.nodes.map((v, i) => w / 2 + x[i] * s), py = g.nodes.map((v, i) => h / 2 + y[i] * s)
  declutter(g, px, py, w, h)
  g.nodes.forEach((v, i) => { pos[v.id] = [Math.round(px[i] * 10) / 10, Math.round(py[i] * 10) / 10] })
  return pos
}

// the box a node and its label take on screen (MdDiagram's sizes: headings 13px serif, the rest 11px mono)
function labelBox(v) {
  const r = v.kind === 'doc' ? 16 : v.kind === 'heading' ? Math.max(6, 12 - 2 * (v.level - 1)) : 6
  const cw = v.kind === 'doc' ? 8.2 : v.kind === 'heading' ? 7.2 : 6.7
  return { l: r + 2, r: r + 5 + String(v.label || '').length * cw, t: v.kind === 'doc' ? 16 : 10, b: v.kind === 'doc' ? 16 : 10 }
}
// push apart nodes whose label boxes overlap, mostly up and down, the note fixed, everything kept inside w x h
function declutter(g, px, py, w, h, rounds = 160) {
  const n = g.nodes.length, box = g.nodes.map(labelBox)
  for (let it = 0; it < rounds; it++) {
    let moved = false
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const a = box[i], b = box[j]
      const ox = Math.min(px[i] + a.r, px[j] + b.r) - Math.max(px[i] - a.l, px[j] - b.l)
      const oy = Math.min(py[i] + a.b, py[j] + b.b) - Math.max(py[i] - a.t, py[j] - b.t)
      if (ox <= 0 || oy <= 0) continue
      moved = true
      const wi = i === 0 ? 0 : j === 0 ? 1 : 0.5, wj = 1 - wi
      if (oy <= ox * 1.5) { const d = (oy + 1) * (py[i] <= py[j] ? -1 : 1); py[i] += d * wi; py[j] -= d * wj }
      else { const d = (ox + 1) * (px[i] <= px[j] ? -1 : 1); px[i] += d * wi; px[j] -= d * wj }
    }
    for (let i = 1; i < n; i++) {
      const b = box[i]
      px[i] = Math.min(Math.max(px[i], b.l + 4), w - b.r - 4)
      py[i] = Math.min(Math.max(py[i], b.t + 4), h - b.b - 4)
    }
    if (!moved) break
  }
}

// the plain text of one section for the side card (its own blocks only), at most n characters
function sectionText(md, sid, n = 420) {
  const parsed = parseMd(md)
  let found = null
  if (sid === 'doc') { const t = parsed.root.children; sid = t.length === 1 && t[0].level === 1 ? t[0].id : 's0' }
  const walk = (s) => { if (found) return; if (s.id === sid) { found = s; return } s.children.forEach(walk) }
  walk(parsed.root)
  if (!found) return ''
  const t = clean(stripFences(ownText(found).split('\n').slice(found.title ? 1 : 0).join('\n')).replace(/^\s*[-*+]\s+/gm, ''))
  return t.length > n ? t.slice(0, n - 1).trimEnd() + '…' : t
}

module.exports = { mdGraph, layout, neighbours, sectionText, properNames, clean, fileTarget }
