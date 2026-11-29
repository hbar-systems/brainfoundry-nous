import React, { useEffect, useRef, useState } from 'react'
import { isCut } from '../lib/wall'

// A cut line unfolds (WALL-LINE-1, 2026-11-29). hbar, on the science body's line cut after two lines ("Next: task
// 19b8e23149a9: do: start paper trading 12-08..."): "it would be nice to click on this and see the next full
// description".
//
// <Unfold as="p" className="wo-now" item={unfoldOf(...)} onTalk onRoute onRead>{the line}</Unfold>
// The line keeps its clamp. Only when it is actually cut (measured: scrollHeight over clientHeight, again on resize)
// it becomes a press, with a quiet dotted underline as its only sign; an uncut line shows nothing and does what it did
// before (a line that reads the thread still reads it). The press unfolds the whole item in place, 180 ms: its text,
// then id, system and when (due, or how old), one link (opens beside on this console, else a new tab) and one "talk"
// mark that puts the id into the system's box below and folds (nothing is sent until he presses there). Esc, a second
// press (on the unfolded text, which lies where the line was) or a press outside folds it. On a laptop the unfolded view lies over the line, so the box below never moves
// and keeps its draft; on a phone it takes the line's place and may push the box down. Nothing navigates.

export const UNFOLD_CSS = `
.wu{position:relative;min-width:0;max-width:100%;display:flex;flex-direction:column;align-items:inherit}
.wu-cut{cursor:pointer;text-decoration:underline dotted rgba(255,255,255,.28);text-underline-offset:3px}
.wu-cut:hover{color:var(--oink,var(--wink,#ecebe6))}
.wu-full{position:absolute;left:50%;top:-6px;transform:translateX(-50%);z-index:8;width:max(100%,260px);max-width:min(360px,calc(100vw - 24px));
  max-height:min(52vh,420px);overflow:auto;padding:10px 12px 9px;border-radius:12px;background:#0b0b0c;border:1px solid rgba(255,255,255,.1);
  box-shadow:0 10px 30px rgba(0,0,0,.6);text-align:left;animation:wu-in 180ms cubic-bezier(.2,.7,.2,1)}
.wl-c .wu-full{left:0;transform:none;width:max(100%,240px)}
.wu-tx{cursor:pointer;margin:0;font-size:13px;line-height:1.45;color:var(--oink,var(--wink,#ecebe6));overflow-wrap:anywhere;white-space:pre-wrap}
.wu-meta span{white-space:nowrap}
.wu-meta{margin:6px 0 0;font-size:11.5px;color:var(--odim,var(--wdim,#a9a69e));font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.wu-acts{display:flex;gap:14px;align-items:baseline;margin-top:7px;font-size:12px}
.wu-acts a,.wu-acts button{font:inherit;font-size:12px;color:var(--olit,var(--wlit,#c9a96e));background:none;border:0;padding:0;cursor:pointer;text-decoration:none}
.wu-acts a:hover,.wu-acts button:hover{color:var(--oink,var(--wink,#ecebe6))}
.wu-acts .fold{margin-left:auto;color:var(--omute,var(--wmute,#8a877f))}
@keyframes wu-in{from{opacity:0}}
@media(max-width:759px){
  .wu-full{position:static;transform:none;width:100%;max-width:none;max-height:none;margin:0;box-shadow:none}
  .wu.open>.wu-ln{display:none}
}
@media(prefers-reduced-motion:reduce){.wu-full{animation:none}}
`

const sameOrigin = (href) => {
  if (/^\/(?!\/)/.test(href)) return href
  try { const u = new URL(href); return typeof window !== 'undefined' && u.host === window.location.host ? u.pathname + u.search : null } catch { return null }
}

export default function Unfold({ as, className, item, onTalk, onRoute, onRead, children, ...rest }) {
  const el = useRef(null)
  const wrap = useRef(null)
  const [cut, setCut] = useState(false)
  const [open, setOpen] = useState(false)
  const text = (item && item.text) || ''
  useEffect(() => {
    const measure = () => { if (!open) setCut(isCut(el.current)) }
    measure()
    let ro = null
    if (typeof ResizeObserver !== 'undefined' && el.current) { ro = new ResizeObserver(measure); ro.observe(el.current) }
    window.addEventListener('resize', measure)
    return () => { if (ro) ro.disconnect(); window.removeEventListener('resize', measure) }
  }, [text, open])
  useEffect(() => {
    if (!open) return undefined
    // Esc folds this line first; the page's own Esc (leave a card, close a layer) waits for the next one
    const key = (e) => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); setOpen(false) } }
    const out = (e) => { if (wrap.current && !wrap.current.contains(e.target)) setOpen(false) }
    window.addEventListener('keydown', key, true)
    document.addEventListener('pointerdown', out, true)
    return () => { window.removeEventListener('keydown', key, true); document.removeEventListener('pointerdown', out, true) }
  }, [open])
  const Tag = as || 'p'
  const press = (e) => {
    if (cut || open) { e.preventDefault(); setOpen(o => !o); return }
    if (onRead) onRead()
  }
  const keyOn = (e) => { if ((cut || open) && Tag !== 'button' && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); setOpen(o => !o) } }
  const pressable = cut || open || !!onRead
  const lineProps = pressable ? {
    onClick: press, onKeyDown: keyOn,
    ...(Tag === 'button' ? { type: 'button' } : { role: 'button', tabIndex: 0 }),
    ...(cut || open ? { 'aria-expanded': open, title: open ? undefined : 'the whole of it' } : {}),
  } : {}
  const meta = item ? [item.kind && item.id ? `${item.kind} ${item.id}` : item.id, String(item.system || '').replace(/^hbar\./, ''), item.when].filter(Boolean) : []
  const link = item && item.link
  const inside = link ? sameOrigin(link) : null
  return (
    <div ref={wrap} className={'wu' + (open ? ' open' : '')} data-unfold={cut ? 'cut' : 'whole'}>
      <Tag ref={el} className={'wu-ln ' + (className || '') + (cut || open ? ' wu-cut' : '')} {...rest} {...lineProps}>{children}</Tag>
      {open ? (
        <div className="wu-full" role="region" aria-label="the whole line" data-unfolded="1">
          <p className="wu-tx" onClick={() => setOpen(false)}>{text}</p>
          {meta.length ? <p className="wu-meta">{meta.map((m, i) => <React.Fragment key={i}>{i ? ' · ' : ''}<span>{m}</span></React.Fragment>)}</p> : null}
          <div className="wu-acts">
            {link ? (
              <a href={link} target="_blank" rel="noopener noreferrer" data-unfold-link="1"
                onClick={(e) => { if (inside && onRoute) { e.preventDefault(); setOpen(false); onRoute({ route: inside, title: item.label || 'open' }) } }}>
                {item.label || 'open'}</a>
            ) : null}
            {item && item.talk && onTalk ? (
              <button type="button" data-unfold-talk="1" onClick={() => { setOpen(false); onTalk(item.talk) }}
                aria-label={`put ${item.id} into the box`}>talk</button>
            ) : null}
            {onRead ? <button type="button" onClick={() => { setOpen(false); onRead() }}>read the answer</button> : null}
            <button type="button" className="fold" onClick={() => setOpen(false)} aria-label="fold it">fold</button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
