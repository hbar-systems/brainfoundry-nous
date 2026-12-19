import Link from 'next/link'
import LangSwitch from './LangSwitch'
import { useRouter } from 'next/router'
import { useEffect, useState } from 'react'
import { HOME_THREADS, ccHomeOf, homeHref as homeOf, menuHref } from '../lib/home'
import { isQuiet, ownerTitle, quietMenu, parseAsks, asksUrl, START_HREF } from '../lib/quietHome'
import { words } from '../lib/consoleText'
import { press, routeName } from '../lib/presses'

// Static fallback nav. Renders pre-fetch and on /apps/list fetch failure so
// the brain stays usable even if the api is unreachable. Keep in sync with
// BUILTIN_TABS in api/apps.py — drift = a visible flicker on first paint.
const FALLBACK_NAV = [
  { id: '_dashboard',  href: '/',           label: 'Dashboard'  },
  { id: '_chat',       href: '/chat',       label: 'Chat'       },
  { id: '_persona',    href: '/persona',    label: 'Persona'    },
  { id: '_knowledge',  href: '/upload',     label: 'Knowledge'  },
  { id: '_apps',       href: '/apps',       label: 'Apps'       },
  { id: '_tasks',      href: '/tasks',      label: 'Tasks'      },
  { id: '_federation', href: '/federation', label: 'Federation' },
  { id: '_research',   href: '/research',   label: 'Research'    },
  { id: '_integrations', href: '/integrations', label: 'Integrations' },
  { id: '_economy',    href: '/economy',    label: 'Economy'    },
  { id: '_trace',      href: '/trace',      label: 'Trace'      },
  { id: '_settings',   href: '/settings',   label: 'Settings'   },
  { id: '_update',     href: '/update',     label: 'Update'     },
  { id: '_future',     href: '/future',     label: 'Future'     },
]

// The /apps/list response shape:
//   { tabs: [{ id, label, route, order, builtin }, ...], apps: [...] }
// Nav renders only `tabs` (built-ins). Installed apps live behind the
// `_apps` hub at /apps which lists them as cards; each is reachable at
// /apps/<id> via ui/pages/apps/[id].js.
function tabsFromApi(apiTabs) {
  // pinned: an installed app the owner pinned in appearance (EXTEND-1, 2026-12-19); shown in every mode
  return apiTabs.map(t => ({ id: t.id, href: t.route, label: t.label, ...(t.pinned ? { pinned: true } : {}) }))
}

// Console mode (2026-10-17, new-mind standard section 2), from the bridge's layout file. "newcomer"
// shows the standard tabs and puts the catalogue behind one "more"; every other tab stays hidden.
// No bridge (a brain without CC) or "operator" means every tab, as before.
function splitByMode(tabs, mode) {
  if (!mode || mode.mode !== 'newcomer' || !mode.tiers) return { shown: tabs, more: [] }
  const std = mode.tiers.standard || []
  const cat = mode.tiers.catalogue || []
  return {
    shown: tabs.filter(t => t.id === '_cc' || t.pinned || std.includes(t.id)),
    more: tabs.filter(t => cat.includes(t.id)),
  }
}

// People (2026-10-17, Standard tier): in the menu in every mode, but only once the brain knows at
// least one peer; until then the Apps page says where it will appear. Placed after Chat.
const PEOPLE_TAB = { id: '_people', href: '/people', label: 'People' }
function withPeople(tabs, hasPeers) {
  if (!hasPeers || tabs.some(t => t.id === PEOPLE_TAB.id)) return tabs
  const at = tabs.findIndex(t => t.id === '_chat')
  const out = [...tabs]
  out.splice(at >= 0 ? at + 1 : Math.min(1, out.length), 0, PEOPLE_TAB)
  return out
}

function isActive(router, tab) {
  // the home (NAV-1): "/" and its second address /talk are the same conversation page
  if (tab.href === HOME_THREADS) return router.pathname === '/' || router.pathname === '/talk'
  if (tab.pinned) return router.pathname === '/apps/[id]' && router.query && `/apps/${router.query.id}` === tab.href
  if (tab.href === '/apps') {
    // The Apps hub is "active" both at /apps (the index) and inside any
    // installed-app iframe shell at /apps/<id>.
    return router.pathname === '/apps' || router.pathname === '/apps/[id]'
  }
  return router.pathname === tab.href
}

// Bounds for the drag-resize handle on the nav's bottom edge. The
// handle mirrors the sidebar/messages resize bars elsewhere in the UI.
// Lower bound buys vertical real estate on small screens; upper bound
// keeps the nav from eating the message column.
const NAV_H_MIN = 36
const NAV_H_MAX = 88

export default function Nav() {
  const router = useRouter()
  const [tabs, setTabs] = useState(FALLBACK_NAV)
  // Owner-set menu header (appearance plane); null => fall back to brand name.
  const [menuTitle, setMenuTitle] = useState(null)
  const [drawer, setDrawer] = useState(false)
  const [mode, setMode] = useState(null)
  const [moreOpen, setMoreOpen] = useState(false)
  const [hasPeers, setHasPeers] = useState(false)
  // The quiet home (PARENTS-HOME-1, 2026-11-15): on a member brain whose layout is quiet, the brand is the
  // owner's name in the console's language and the menu shows five entries; the rest behind one press.
  // quiet: null, or { lang, start, title, startLabel }
  const [quiet, setQuiet] = useState(null)
  const [restOpen, setRestOpen] = useState(false)
  // CC-home mode (D54): "/" is the conversation; the tab bar folds into one drawer.
  const ccHome = ccHomeOf(tabs)
  // The brand link (2026-11-10, Paul landed on the dashboard; NAV-1 2026-11-13): when the brain has
  // CC, the symbol and the name go to the home, the thread page with its thread list open, never to
  // the dashboard or /chat. The menu entry Chat goes to the same home (lib/home.js).
  const homeHref = homeOf(tabs)
  const withHome = (list) => list.map(t => ({ ...t, href: menuHref(t, tabs) }))
  const split = splitByMode(tabs, mode)
  const QW = words(quiet && quiet.lang)
  const qm = quiet ? quietMenu(tabs, quiet.start, { ...QW.menu, ...(quiet.startLabel ? { start: quiet.startLabel } : {}) }) : null
  const shown = qm ? withHome(qm.shown) : withHome(withPeople(split.shown, hasPeers))
  const more = qm ? [] : withHome(split.more)
  const rest = qm ? withHome(withPeople(qm.rest, hasPeers)) : []
  // Pressing home while already on it: the page stays mounted, so it is told to open its thread list.
  const goHome = (e) => {
    if (ccHome && (router.pathname === '/' || router.pathname === '/talk')) {
      e.preventDefault()   // stay on the page (its thread shown, the address as it is); only the list opens
      try { window.dispatchEvent(new Event('bf-home')) } catch {}
    }
  }
  useEffect(() => { setDrawer(false); setMoreOpen(false); setRestOpen(false) }, [router.pathname])

  useEffect(() => {
    let on = true
    const j = (u) => fetch(u, { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null)
    j('/cc/layout').then(async d => {
      if (!on || !d || !isQuiet(d.layout)) return
      const lang = d.lang || 'en'
      const start = d.layout.start || null
      setQuiet({ lang, start, title: null, startLabel: null })
      // the desk's asks.json may name the title and the start page; else the name the brain already holds
      const h = await j('/cc/health')
      const a = h && h.out ? parseAsks(await j(asksUrl(h.out))) : null
      let title = a && a.title
      if (!title) {
        const p = await j('/api/bf/persona')
        const w = await j('/api/bf/onboarding/welcome')
        title = ownerTitle(lang, p && p.persona, w && w.name)
      }
      if (on) setQuiet({ lang, start, title: title || null, startLabel: (a && a.startLabel) || null })
    })
    return () => { on = false }
  }, [])
  // the start page entry: on the home it opens beside the chat in place; elsewhere it goes home and opens there
  const goStart = (e) => {
    setDrawer(false)
    if (router.pathname === '/' || router.pathname === '/talk') {
      e.preventDefault()
      try { window.dispatchEvent(new Event('bf-start')) } catch {}
    }
  }

  useEffect(() => {
    fetch('/api/bf/v1/federation/peers', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => setHasPeers(!!(d && Array.isArray(d.peers) && d.peers.length > 0)))
      .catch(() => setHasPeers(false))
  }, [])

  useEffect(() => {
    const load = () => fetch('/cc/layout/mode', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null)).then(setMode).catch(() => setMode(null))
    load()
    // Settings flips the switch and says so; the nav follows without a reload.
    window.addEventListener('bf-mode', load)
    return () => window.removeEventListener('bf-mode', load)
  }, [])

  const linkStyle = (active, block) => ({
    display: block ? 'block' : undefined, padding: block ? '8px 12px' : '6px 14px', borderRadius: '6px', fontSize: '13px',
    textDecoration: 'none', fontFamily: 'var(--font-body)', color: active ? 'var(--text)' : 'var(--muted)',
    backgroundColor: active ? 'var(--surface2)' : 'transparent', fontWeight: active ? 600 : 400,
  })
  const moreButton = (
    <button onClick={() => setMoreOpen(o => !o)} aria-expanded={moreOpen} className="bf-nav-link"
      style={{ ...linkStyle(more.some(t => isActive(router, t)), ccHome), border: 'none', cursor: 'pointer',
               width: ccHome ? '100%' : undefined, textAlign: 'left' }}>
      more {moreOpen ? '▴' : '▾'}
    </button>
  )
  const moreList = (block) => more.map(t => (
    <Link key={t.id || t.href} href={t.href} className="bf-nav-link" style={linkStyle(isActive(router, t), block)}>{t.label}</Link>
  ))

  useEffect(() => {
    let cancelled = false
    fetch('/api/bf/apps/list')
      .then(r => r.ok ? r.json() : Promise.reject(r.status))
      .then(data => {
        if (cancelled) return
        // The /apps/list response already has hidden/reordered tabs applied
        // server-side from the appearance config, so the Nav reflects them
        // without any client-side filter logic.
        if (data && Array.isArray(data.tabs)) setTabs(tabsFromApi(data.tabs))
        if (data && typeof data.menuTitle === 'string') setMenuTitle(data.menuTitle)
      })
      .catch(() => { /* keep FALLBACK_NAV on any error */ })
    return () => { cancelled = true }
  }, [])

  // Drag-handle: mouse + touch. Both update --nav-h live during the
  // drag so the user sees the layout respond instantly; on release we
  // persist the final pixel value to localStorage. Document-level
  // listeners (not handle-element) so a fast drag past the handle
  // doesn't get lost.
  const startDrag = (clientY, isTouch) => {
    // safe-area-inset-top can be non-zero in PWA standalone mode;
    // subtract it so the effective drag origin lines up with the
    // visible nav baseline.
    const cs = getComputedStyle(document.documentElement)
    const safeTop = parseFloat(cs.getPropertyValue('--safe-area-top') || '0') || 0
    const apply = (y) => {
      const next = Math.max(NAV_H_MIN, Math.min(NAV_H_MAX, Math.round(y - safeTop)))
      document.documentElement.style.setProperty('--nav-h', `${next}px`)
    }
    apply(clientY)
    const moveEvt = isTouch ? 'touchmove' : 'mousemove'
    const endEvt = isTouch ? 'touchend' : 'mouseup'
    const onMove = (e) => {
      const y = isTouch ? (e.touches[0] && e.touches[0].clientY) : e.clientY
      if (y != null) apply(y)
      e.preventDefault()
    }
    const onEnd = () => {
      window.removeEventListener(moveEvt, onMove)
      window.removeEventListener(endEvt, onEnd)
      const cs2 = getComputedStyle(document.documentElement)
      const finalH = parseInt(cs2.getPropertyValue('--nav-h') || '52', 10)
      if (Number.isFinite(finalH)) {
        localStorage.setItem('bf-nav-h', String(finalH))
      }
      document.body.style.userSelect = ''
    }
    document.body.style.userSelect = 'none'
    window.addEventListener(moveEvt, onMove, { passive: false })
    window.addEventListener(endEvt, onEnd)
  }

  // The private usage log (USAGE-1): one listener for every link in the menu; the name is the link's route.
  const navPress = (e) => {
    const a = e.target && e.target.closest ? e.target.closest('a[href]') : null
    if (a) press('nav', routeName(a.getAttribute('href')))
  }

  return (
    <nav className="bf-nav" onClickCapture={navPress} style={{
      backgroundColor: 'var(--bg)',
      borderBottom: '1px solid var(--border)',
      display: 'flex',
      alignItems: 'center',
      height: 'var(--nav-h, 52px)',
      // PWA safe-area: in standalone mode the iOS status bar / dynamic
      // island sits at the top of the viewport. Pad the nav by the
      // OS-reported inset so the nav content drops below it. In browser
      // mode env() resolves to 0 — no impact. content-box override is
      // required because the global * { box-sizing: border-box } would
      // otherwise eat the padding into the 52px height.
      paddingTop: 'env(safe-area-inset-top, 0px)',
      boxSizing: 'content-box',
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      zIndex: 100,
    }}>
      <Link href={homeHref} onClick={goHome} className="bf-brand" aria-label={ccHome ? 'Home: your conversations and threads' : 'Home'}
        title={ccHome ? 'Home: your conversations and threads' : 'Home'} style={{ textDecoration: 'none', display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
        <span style={{ fontSize: '18px', color: 'var(--accent)', fontWeight: 400, lineHeight: 1 }}>{process.env.NEXT_PUBLIC_BRAIN_SYMBOL || 'ℏ'}</span>
        <span className={quiet && quiet.title ? 'bf-brand-name bf-brand-owner' : 'bf-brand-name'} style={{
          fontFamily: 'var(--font-display)',
          fontWeight: 600,
          fontSize: '15px',
          color: 'var(--text)',
          letterSpacing: '0.01em',
        }}>
          {menuTitle || (quiet && quiet.title) || process.env.NEXT_PUBLIC_BRAIN_NAME || 'brain'}
        </span>
      </Link>
      {ccHome ? (
        <div style={{ marginLeft: 'auto', position: 'relative', display: 'flex', alignItems: 'center' }}>
          <LangSwitch />
          <button onClick={() => setDrawer(d => !d)} aria-expanded={drawer} className={quiet ? 'bf-quiet-menu' : undefined}
            style={{ background: drawer ? 'var(--surface2)' : 'transparent', color: 'var(--muted)', border: '1px solid var(--border)',
                     borderRadius: '6px', padding: '5px 12px', fontSize: '12px', cursor: 'pointer', fontFamily: 'var(--font-mono, monospace)', letterSpacing: '0.06em' }}>
            {quiet ? QW.menuButton : 'everything'}
          </button>
          {drawer && (
            <div style={{ position: 'absolute', right: 0, top: 'calc(100% + 8px)', minWidth: '220px', backgroundColor: 'var(--bg)',
                          border: '1px solid var(--border)', borderRadius: '10px', padding: '6px', boxShadow: '0 12px 32px rgba(0,0,0,0.45)', zIndex: 200 }}>
              {shown.filter(t => t.id !== '_cc').map(t => (
                t.href === START_HREF
                  ? <Link key={t.id} href={t.href} onClick={goStart} className="bf-nav-link" style={{ ...linkStyle(false, true), ...(quiet ? { fontSize: '15px' } : {}) }}>{t.label}</Link>
                  : <Link key={t.id || t.href} href={t.href} className="bf-nav-link" style={{ ...linkStyle(isActive(router, t), true), ...(quiet ? { fontSize: '15px' } : {}) }}>{t.label}</Link>
              ))}
              {rest.length > 0 && (
                <button onClick={() => setRestOpen(o => !o)} aria-expanded={restOpen} className="bf-nav-link"
                  style={{ ...linkStyle(false, true), border: 'none', cursor: 'pointer', width: '100%', textAlign: 'left', fontFamily: 'var(--font-mono, monospace)', fontSize: '12px', marginTop: '4px' }}>
                  {QW.menuRest} {restOpen ? '▴' : '▾'}
                </button>
              )}
              {rest.length > 0 && restOpen && (
                <div style={{ borderTop: '1px solid var(--border)', marginTop: '4px', paddingTop: '4px' }}>
                  {rest.map(t => <Link key={t.id || t.href} href={t.href} className="bf-nav-link" style={linkStyle(isActive(router, t), true)}>{t.label}</Link>)}
                </div>
              )}
              {more.length > 0 && moreButton}
              {more.length > 0 && moreOpen && (
                <div style={{ borderTop: '1px solid var(--border)', marginTop: '4px', paddingTop: '4px' }}>{moreList(true)}</div>
              )}
            </div>
          )}
        </div>
      ) : (
      <div className="bf-nav-links">
        {shown.map(t => {
          const active = isActive(router, t)
          return (
            <Link key={t.id || t.href} href={t.href} className="bf-nav-link" style={{
              padding: '6px 14px',
              borderRadius: '6px',
              fontSize: '13px',
              textDecoration: 'none',
              fontFamily: 'var(--font-body)',
              color: active ? 'var(--text)' : 'var(--muted)',
              backgroundColor: active ? 'var(--surface2)' : 'transparent',
              fontWeight: active ? 600 : 400,
              transition: 'color 0.15s ease',
            }}>
              {t.label}
            </Link>
          )
        })}
        {/* the bar scrolls sideways, so "more" opens in line rather than as a dropdown it would clip */}
        {more.length > 0 && moreButton}
        {more.length > 0 && moreOpen && moreList(false)}
      </div>
      )}
      {/* outside the scrolling tab bar, so the switch holds the right edge on a phone (MEMBERS-14 walk at 390 px) */}
      {!ccHome && <div style={{ marginLeft: 'auto', paddingLeft: '8px', flexShrink: 0, display: 'flex' }}><LangSwitch /></div>}

      {/* Drag handle — sits on the nav's bottom edge, pulls up or down
          to resize the nav height. Matches the sidebar/messages resize
          bar styling (4px tall, brightens on hover via the same accent).
          Double-click resets to the 52px default. */}
      <div
        onMouseDown={(e) => { e.preventDefault(); startDrag(e.clientY, false) }}
        onTouchStart={(e) => { if (e.touches[0]) startDrag(e.touches[0].clientY, true) }}
        onDoubleClick={() => {
          document.documentElement.style.removeProperty('--nav-h')
          localStorage.removeItem('bf-nav-h')
        }}
        title="Drag to resize header · double-click to reset"
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          bottom: -2,
          height: '4px',
          cursor: 'ns-resize',
          background: 'transparent',
          transition: 'background 0.15s ease',
          zIndex: 101,
        }}
        onMouseOver={(e) => { e.currentTarget.style.background = 'var(--accent)' }}
        onMouseOut={(e) => { e.currentTarget.style.background = 'transparent' }}
      />
    </nav>
  )
}
