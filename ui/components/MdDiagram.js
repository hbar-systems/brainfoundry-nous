import React, { useMemo, useRef, useState } from 'react'
import { mdGraph, layout, neighbours, sectionText } from '../lib/mdgraph'

// One note as a relationship diagram (MD-DIAGRAM-1, 2026-11-28): the Files pane's third look at a markdown file,
// beside "view" (the outline) and "source". The note sits in the middle; its headings hold their sub-headings;
// files, memories and links it names hang off the section that names them; a term two sections share joins them.
// Hover lights a node's neighbours, a press opens its card (the section's words, what it names, open the file),
// drag moves the picture, the wheel zooms. The console's skin (its variables), no fixed palette, no emoji.
const mono = { fontFamily: "var(--font-mono, 'JetBrains Mono', ui-monospace, monospace)" }
const T = { ink: 'var(--text)', dim: 'var(--text-dim)', faint: 'var(--muted)', line: 'var(--border)', card: 'var(--surface)', gold: 'var(--accent)', bg: 'var(--bg)' }
const W = 1000, H = 680
const KINDS = [['heading', 'headings'], ['file', 'files'], ['memory', 'memories'], ['url', 'links'], ['term', 'terms']]
const chip = (on) => ({ ...mono, fontSize: '11px', letterSpacing: '0.04em', padding: '3px 10px', borderRadius: '999px', cursor: 'pointer', userSelect: 'none', border: `1px solid ${on ? T.gold : T.line}`, color: on ? T.ink : T.faint, background: 'transparent' })

function radius(n) {
  if (n.kind === 'doc') return 16
  if (n.kind === 'heading') return Math.max(6, 12 - 2 * (n.level - 1))
  if (n.kind === 'term') return 3 + Math.min(n.sections.length, 4) * 1.2
  return 5
}

function Shape({ n, r, lit }) {
  const sw = lit ? 2 : 1
  if (n.kind === 'doc') return <circle r={r} strokeWidth={sw} style={{ fill: T.gold, stroke: T.gold }} />
  if (n.kind === 'heading') return <circle r={r} fillOpacity={Math.max(0.25, 0.9 - 0.18 * (n.level - 1))} strokeWidth={sw} style={{ fill: T.gold, stroke: T.gold }} />
  if (n.kind === 'file') return <rect x={-r} y={-r} width={2 * r} height={2 * r} rx={1.5} strokeOpacity={0.7} strokeWidth={sw} style={{ fill: T.bg, stroke: T.ink }} />
  if (n.kind === 'memory') return <circle r={r + 1} strokeWidth={sw + 0.5} style={{ fill: T.bg, stroke: T.gold }} />
  if (n.kind === 'url') return <rect x={-r} y={-r} width={2 * r} height={2 * r} rx={1.5} strokeDasharray="2 2" strokeWidth={sw} style={{ fill: T.bg, stroke: T.dim }} />
  return <circle r={r} style={{ fill: T.dim }} />
}

export default function MdDiagram({ text, path, open }) {
  const g = useMemo(() => mdGraph(text, { path }), [text, path])
  const pos = useMemo(() => layout(g, W, H), [g])
  const byId = useMemo(() => Object.fromEntries(g.nodes.map(n => [n.id, n])), [g])
  const [hide, setHide] = useState(() => new Set())
  const [hover, setHover] = useState(null)
  const [sel, setSel] = useState(null)
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const drag = useRef(null)
  const svgRef = useRef(null)

  const shown = (n) => n.kind === 'doc' || !hide.has(n.kind)
  const focus = sel || hover
  const near = useMemo(() => (focus ? neighbours(g, focus) : null), [g, focus])
  const many = g.nodes.length > 70
  const count = (k) => g.nodes.filter(n => n.kind === k).length

  const toSvg = (e) => { const r = svgRef.current.getBoundingClientRect(); return [(e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height)] }
  const onWheel = (e) => {
    const [px, py] = toSvg(e); const f = e.deltaY < 0 ? 1.12 : 1 / 1.12
    setView(v => { const k = Math.min(4, Math.max(0.4, v.k * f)); const s = k / v.k; return { k, x: px - (px - v.x) * s, y: py - (py - v.y) * s } })
  }
  const onDown = (e) => { if (e.button !== 0) return; drag.current = { at: toSvg(e), v: view, moved: false } }
  const onMove = (e) => {
    const d = drag.current; if (!d) return
    const [px, py] = toSvg(e); const ddx = px - d.at[0], ddy = py - d.at[1]
    if (Math.abs(ddx) + Math.abs(ddy) > 3) d.moved = true
    if (d.moved) setView({ ...d.v, x: d.v.x + ddx, y: d.v.y + ddy })
  }
  const onUp = () => { const d = drag.current; drag.current = null; if (d && !d.moved) setSel(null) }
  const press = (e, id) => { e.stopPropagation(); if (drag.current && drag.current.moved) return; drag.current = null; setSel(s => (s === id ? null : id)) }

  const cur = sel ? byId[sel] : null
  const curNear = cur ? [...neighbours(g, cur.id)].map(i => byId[i]).filter(Boolean) : []
  const words = cur && (cur.kind === 'heading' || cur.kind === 'doc') ? sectionText(text, cur.id) : ''
  const openTarget = (n) => { if (n.kind === 'url') window.open(n.target, '_blank', 'noopener'); else if (n.target && n.kind !== 'doc') open(n.target) }

  return (
    <div style={{ color: T.ink, display: 'flex', flexDirection: 'column', gap: '8px' }} data-md-diagram>
      <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
        <span style={{ ...mono, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: T.faint, marginRight: '4px' }}>
          diagram · {g.nodes.length} nodes · {g.edges.length} lines{g.pruned ? ` · ${g.pruned} smaller left out` : ''}
        </span>
        {KINDS.filter(([k]) => count(k) > 0).map(([k, word]) => (
          <span key={k} role="button" aria-pressed={!hide.has(k)} style={chip(!hide.has(k))} title={hide.has(k) ? `show the ${word}` : `hide the ${word}`}
            onClick={() => setHide(h => { const x = new Set(h); if (x.has(k)) x.delete(k); else x.add(k); return x })}>{count(k)} {word}</span>
        ))}
        {(view.k !== 1 || view.x !== 0 || view.y !== 0) && <span role="button" style={chip(false)} onClick={() => setView({ x: 0, y: 0, k: 1 })}>fit</span>}
      </div>
      <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`relationship diagram of ${g.title}`}
          onWheel={onWheel} onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={() => { drag.current = null; setHover(null) }}
          style={{ flex: '3 1 520px', minWidth: 0, width: '100%', height: 'auto', maxHeight: '74vh', border: `1px solid ${T.line}`, borderRadius: '8px', background: T.bg, cursor: drag.current ? 'grabbing' : 'grab', touchAction: 'none', userSelect: 'none' }}>
          <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
            {g.edges.map((e, i) => {
              const a = byId[e.a], b = byId[e.b]
              if (!a || !b || !shown(a) || !shown(b)) return null
              const on = focus && (e.a === focus || e.b === focus)
              const [x1, y1] = pos[e.a], [x2, y2] = pos[e.b]
              return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} style={{ stroke: on ? T.gold : T.line }} strokeOpacity={focus && !on ? 0.35 : 1}
                strokeWidth={(e.kind === 'holds' ? 1.4 : 1) / Math.sqrt(view.k)} strokeDasharray={e.kind === 'mentions' ? '3 3' : undefined} />
            })}
            {g.nodes.filter(shown).map(n => {
              const [x, y] = pos[n.id], r = radius(n)
              const lit = focus === n.id || (near && near.has(n.id))
              const dim = focus && !lit
              const label = !many || lit || n.kind === 'doc' || (n.kind === 'heading' && n.level <= 2) || view.k > 1.6
              return (
                <g key={n.id} transform={`translate(${x} ${y})`} opacity={dim ? 0.3 : 1} style={{ cursor: 'pointer' }}
                  onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(h => (h === n.id ? null : h))} onMouseDown={e => e.stopPropagation()} onClick={e => press(e, n.id)}>
                  <title>{n.full}</title>
                  <Shape n={n} r={r} lit={lit} />
                  {label && <text x={r + 5} y={4} fontSize={(n.kind === 'doc' ? 15 : n.kind === 'heading' ? 13 : 11) / Math.sqrt(view.k)}
                    style={{ fill: n.kind === 'term' ? T.dim : T.ink, ...(n.kind === 'heading' || n.kind === 'doc' ? { fontFamily: 'var(--font-display, var(--font-body, sans-serif))', fontWeight: 300 } : mono), paintOrder: 'stroke', stroke: T.bg, strokeWidth: 3, strokeLinejoin: 'round' }}>{n.label}</text>}
                </g>
              )
            })}
          </g>
        </svg>
        <div style={{ flex: '1 1 240px', minWidth: 0, maxWidth: '100%', border: `1px solid ${T.line}`, borderRadius: '8px', padding: '12px 14px', background: T.card, fontSize: '14px' }}>
          {!cur && (
            <div style={{ color: T.dim, lineHeight: 1.6, fontWeight: 300 }}>
              <div style={{ fontSize: '16px', color: T.ink, marginBottom: '6px' }}>{g.title}</div>
              Press a node to see what it holds and what it names. Filled circles are headings, squares are files, rings are memories, dashed squares are web links, small dots are terms; a dotted line joins a term to each section that uses it.
            </div>
          )}
          {cur && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <span style={{ ...mono, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: T.faint }}>{cur.kind === 'doc' ? 'the note' : cur.kind}</span>
              <div style={{ fontSize: '16px', lineHeight: 1.4, overflowWrap: 'anywhere' }}>{cur.full}</div>
              {words && <div style={{ color: T.dim, lineHeight: 1.6, fontWeight: 300, fontSize: '13.5px', overflowWrap: 'anywhere' }}>{words}</div>}
              {cur.target && cur.kind !== 'doc' && (
                <a onClick={() => openTarget(cur)} style={{ ...mono, fontSize: '12px', color: T.gold, textDecoration: 'underline', cursor: 'pointer', overflowWrap: 'anywhere' }}>
                  {cur.kind === 'url' ? cur.target : `open ${cur.target}`}
                </a>
              )}
              {curNear.length > 0 && (
                <div>
                  <div style={{ ...mono, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: T.faint, margin: '4px 0' }}>{cur.kind === 'term' || cur.kind === 'file' || cur.kind === 'memory' || cur.kind === 'url' ? 'named in' : 'joined to'} · {curNear.length}</div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                    {curNear.slice(0, 40).map(m => <span key={m.id} role="button" onClick={() => setSel(m.id)} title={m.full}
                      style={{ ...chip(false), color: m.kind === 'heading' || m.kind === 'doc' ? T.ink : T.dim, maxWidth: '220px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{m.label}</span>)}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
