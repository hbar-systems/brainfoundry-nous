import Head from 'next/head'
import { useEffect, useState } from 'react'
import Router from 'next/router'
import { press, routeName } from '../lib/presses'
import 'katex/dist/katex.min.css'
import 'highlight.js/styles/atom-one-dark.css'
import Nav from '../components/Nav'
import SidesFooter from '../components/SidesFooter'
import HelpButton from '../components/HelpButton'
import ListenStrip from '../components/ListenStrip'
import { useCorner } from '../lib/corners'
import { watchWall } from '../lib/wallpaper'
import { watchSkin, setLayoutLook, PREPAINT } from '../lib/skin'

// Theme palette tokens defined as CSS custom properties below. Each theme is a
// [data-theme] block on :root; chat-header switcher writes localStorage and
// document.documentElement.dataset.theme. Default = "gold". Fonts work the
// same way via [data-font] (ui / serif / mono).

// "A new version of your brain is ready": the bottom-left corner stack's first member (CORNERS-1, 2026-12-03; it sat
// centred at the bottom, over whatever chip or composer was there).
function UpdateToast() {
  const corner = useCorner('bl', { order: -10, name: 'update' })
  return (
    <div ref={corner} role="status" style={{
      position: 'fixed', zIndex: 99999,
      background: 'var(--accent)', color: 'var(--bg)', padding: '10px 14px',
      borderRadius: 10, display: 'flex', gap: 12, alignItems: 'center',
      fontSize: 13, fontFamily: 'var(--font-body)',
      boxShadow: '0 6px 24px rgba(0,0,0,0.45)', maxWidth: 'calc(100vw - 24px)', boxSizing: 'border-box',
    }}>
      <span>A new version of your brain is ready.</span>
      <button
        onClick={() => window.location.reload()}
        style={{ background: 'var(--bg)', color: 'var(--text)', border: 'none', borderRadius: 6, padding: '5px 12px', cursor: 'pointer', fontWeight: 600, fontFamily: 'inherit', fontSize: 13 }}
      >Reload</button>
    </div>
  )
}

export default function App({ Component, pageProps }) {
  // Service worker registration (PWA). Best-effort — silent if unavailable.
  useEffect(() => {
    if (typeof window === 'undefined') return
    if (!('serviceWorker' in navigator)) return
    if (window.location.protocol !== 'https:' && window.location.hostname !== 'localhost') return
    navigator.serviceWorker.register('/sw.js').catch(() => {})
  }, [])

  // New-version detection. Each Next build gets a unique buildId; once a tab is
  // open, clicking nav links does client-side routing with the ALREADY-LOADED
  // bundle, so a deploy is invisible until a full reload. This polls the live
  // page's buildId (on mount, on focus, every 2 min) and, when it differs from
  // the one this tab loaded, surfaces a one-click reload — so "I deployed but
  // the UI looks the same" stops happening.
  const [updateReady, setUpdateReady] = useState(false)
  // Embedded as a pane inside CC (D54): no nav, no top offset. Same origin, same auth.
  const [embedded, setEmbedded] = useState(false)
  useEffect(() => { try { setEmbedded(window.self !== window.top) } catch { setEmbedded(true) } }, [])
  // The private usage log (USAGE-1, 2026-11-22): each page the owner lands on, by its route alone.
  // A page inside a pane is counted as the pane, by the conversation that opened it, not here.
  useEffect(() => {
    let top = true
    try { top = window.self === window.top } catch { top = false }
    if (!top) return
    const seen = () => press('surface', routeName(window.location.pathname))
    seen()
    Router.events.on('routeChangeComplete', seen)
    return () => Router.events.off('routeChangeComplete', seen)
  }, [])
  useEffect(() => {
    if (typeof window === 'undefined') return
    const myBuild = window.__NEXT_DATA__ && window.__NEXT_DATA__.buildId
    if (!myBuild) return
    let stopped = false
    const check = async () => {
      try {
        const r = await fetch('/?_v=' + Date.now(), { cache: 'no-store' })
        if (!r.ok) return
        const html = await r.text()
        const m = html.match(/"buildId":"([^"]+)"/)
        if (m && m[1] && m[1] !== myBuild && !stopped) setUpdateReady(true)
      } catch {}
    }
    const onFocus = () => { if (!updateReady) check() }
    window.addEventListener('focus', onFocus)
    const iv = setInterval(() => { if (!updateReady) check() }, 120000)
    check()
    return () => { stopped = true; window.removeEventListener('focus', onFocus); clearInterval(iv) }
  }, [updateReady])

  // Theme + font + nav-size init: read localStorage, apply to <html>
  // dataset before paint. Switchers in chat header / settings page keep
  // these in sync on change. Old font tokens (ui/serif/mono) migrate to
  // new names on read.
  useEffect(() => {
    if (typeof window === 'undefined') return
    // Nav height: prefer the new continuous pixel value (bf-nav-h), fall
    // back to the old three-step bucket (bf-nav-size), fall back to 52px
    // default. Drag-handle on the nav writes bf-nav-h in pixels; Settings
    // slider writes the same. The old discrete buckets migrate forward
    // on first read so existing operators don't lose their preference.
    const NAV_SIZE_MIGRATE = { compact: 40, normal: 52, comfortable: 64 }
    let navH = parseInt(localStorage.getItem('bf-nav-h') || '', 10)
    if (!Number.isFinite(navH)) {
      const old = localStorage.getItem('bf-nav-size')
      if (old && NAV_SIZE_MIGRATE[old] != null) {
        navH = NAV_SIZE_MIGRATE[old]
        localStorage.setItem('bf-nav-h', String(navH))
      }
    }
    if (Number.isFinite(navH) && navH >= 32 && navH <= 96) {
      document.documentElement.style.setProperty('--nav-h', `${navH}px`)
    }
  }, [])
  // Skin and font (SKIN-3, 2026-11-23): the console default (bf-theme, bf-font), followed live when another tab
  // changes the default; a thread page draws its own skin and font over it in its own document (lib/skin.js).
  useEffect(() => watchSkin(document.documentElement), [])

  // Light was removed on 2026-10-18 (hbar: useless); clear a level a browser may still hold.
  useEffect(() => { try { localStorage.removeItem('bf-lift'); const t = document.getElementById('bf-lift'); if (t) t.remove() } catch {} }, [])
  // Wallpaper (2026-10-16): the owner's own picture behind the page, under a veil of the skin's colour.
  useEffect(() => watchWall(), [])

  // The owner's layout file (2026-10-09): colours, text size and weight from GET /cc/layout, set one
  // custom property at a time (ui/lib/layout.js re-checks every name and value). The last answer is
  // kept in this browser so the next page opens in the right colours before the request returns.
  // Pages without the CC bridge get a 404 and stay stock.
  useEffect(() => {
    if (typeof window === 'undefined') return
    const root = document.documentElement
    // SKIN-4: through lib/skin.js, so the layout's colours stay off a thread that wears its own skin
    const put = (resolved) => setLayoutLook(resolved || null, root)
    try { const c = localStorage.getItem('cc.layout.resolved'); if (c) put(JSON.parse(c)) } catch {}
    fetch('/cc/layout', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => {
      if (!d) return
      put(d.resolved)
      try { if (d.resolved) localStorage.setItem('cc.layout.resolved', JSON.stringify(d.resolved)); else localStorage.removeItem('cc.layout.resolved') } catch {}
    }).catch(() => {})
  }, [])

  return (
    <>
      <Head>
        <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
        {/* SKIN-4: the skin before the first paint (the thread's own on a thread page), so a reload never flashes the default */}
        <script key="bf-prepaint" dangerouslySetInnerHTML={{ __html: PREPAINT }} />
        <meta name="theme-color" content="#0e0c0b" />
        <meta name="apple-mobile-web-app-capable" content="yes" />
        <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
        <meta name="apple-mobile-web-app-title" content="brain" />
        <link rel="manifest" href="/manifest.json" />
        <link rel="icon" href="/icon.svg" type="image/svg+xml" />
        <link rel="apple-touch-icon" href="/icon-192.png" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link href="https://fonts.googleapis.com/css2?family=Crimson+Pro:wght@400;600&family=DM+Mono:wght@400;500&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Lora:ital,wght@0,400;0,600;1,400;1,600&display=swap" rel="stylesheet" />
        <style>{`
          /* Theme tokens — six palettes selectable via [data-theme] on <html>.
             Token names: --bg page, --surface card, --surface2 lifted card,
             --text primary, --text-dim readable secondary, --muted faint/labels,
             --accent highlights/links,
             --border dividers, --user-bg/--user-text user bubble,
             --assistant-bg/--assistant-text assistant bubble,
             --code-bg/--code-fg fenced code. */

          :root {
            /* Nav size — overridden by [data-nav-size] on <html>. Default
               52px matches the historical fixed height; compact / comfortable
               are operator-selectable from Settings → Appearance. Every
               place that previously hardcoded "52px" (Nav, page padding-top,
               chat panel height calc) now reads var(--nav-h). */
            --nav-h: 52px;

            /* gold — warm academic, current default */
            --bg: #0e0c0b;
            --surface: #161310;
            --surface2: #1c1814;
            --text: #e8e0d5;
            --muted: #6b5f52;
            --text-dim: #8b7d6e;
            --accent: #c9a96e;
            --border: #2a2420;
            --user-bg: #e8d5b0;
            --user-text: #1a1210;
            --assistant-bg: #13100e;
            --assistant-text: #c4b8a8;
            --code-bg: #0e0c0b;
            --code-fg: #c4b8a8;

            /* font tokens — overridden by [data-font]. --font-mono is fixed. */
            --font-body: system-ui, -apple-system, sans-serif;
            --font-display: Lora, Georgia, serif;
            --font-mono: "DM Mono", ui-monospace, monospace;
          }

          [data-theme="paper"] {
            --bg: #f4ede0;
            --surface: #ebe2d2;
            --surface2: #e0d6c2;
            --text: #1a1812;
            --muted: #6b5f52;
            --text-dim: #4f463c;
            --accent: #8a6e3c;
            --border: #c9b896;
            --user-bg: #1a1812;
            --user-text: #f4ede0;
            --assistant-bg: #ebe2d2;
            --assistant-text: #1a1812;
            --code-bg: #1a1812;
            --code-fg: #c4b8a8;
          }

          [data-theme="sapphire"] {
            --bg: #0a0e1a;
            --surface: #11172a;
            --surface2: #1a2138;
            --text: #d8e0f0;
            --muted: #5a6680;
            --text-dim: #8290ac;
            --accent: #6b8cce;
            --border: #2a3450;
            --user-bg: #b8c8e8;
            --user-text: #0a0e1a;
            --assistant-bg: #11172a;
            --assistant-text: #c8d0e8;
            --code-bg: #0a0e1a;
            --code-fg: #c8d0e8;
          }

          [data-theme="forest"] {
            --bg: #0c100c;
            --surface: #131a13;
            --surface2: #1a221a;
            --text: #d8e0d0;
            --muted: #5a6650;
            --text-dim: #828e78;
            --accent: #88a868;
            --border: #2a3528;
            --user-bg: #c8d8b0;
            --user-text: #0c100c;
            --assistant-bg: #131a13;
            --assistant-text: #c0c8b8;
            --code-bg: #0c100c;
            --code-fg: #c0c8b8;
          }

          [data-theme="crimson"] {
            --bg: #100808;
            --surface: #1a0e0e;
            --surface2: #221414;
            --text: #e8d0d0;
            --muted: #806060;
            --text-dim: #a08484;
            --accent: #c87878;
            --border: #3a2222;
            --user-bg: #e8c8c8;
            --user-text: #100808;
            --assistant-bg: #1a0e0e;
            --assistant-text: #d8c0c0;
            --code-bg: #100808;
            --code-fg: #d8c0c0;
          }

          [data-theme="mono"] {
            --bg: #0a0a0a;
            --surface: #161616;
            --surface2: #1f1f1f;
            --text: #e0e0e0;
            --muted: #707070;
            --text-dim: #909090;
            --accent: #b0b0b0;
            --border: #2a2a2a;
            --user-bg: #d0d0d0;
            --user-text: #0a0a0a;
            --assistant-bg: #161616;
            --assistant-text: #c0c0c0;
            --code-bg: #0a0a0a;
            --code-fg: #c0c0c0;
          }

          /* fox — burnt copper, autumnal warmth */
          [data-theme="fox"] {
            --bg: #1a0d08;
            --surface: #221308;
            --surface2: #2a1810;
            --text: #f0d8c0;
            --muted: #7a5a40;
            --text-dim: #a08068;
            --accent: #d77a3a;
            --border: #3a2218;
            --user-bg: #f0c896;
            --user-text: #1a0d08;
            --assistant-bg: #221308;
            --assistant-text: #d8c0a8;
            --code-bg: #1a0d08;
            --code-fg: #d8c0a8;
          }

          /* octopus — deep teal abyss, cool but distinct from sapphire */
          [data-theme="octopus"] {
            --bg: #051818;
            --surface: #0c2424;
            --surface2: #143030;
            --text: #c8e0e0;
            --muted: #4a7070;
            --text-dim: #6f9494;
            --accent: #3a9ea0;
            --border: #1f3838;
            --user-bg: #a8d8d8;
            --user-text: #051818;
            --assistant-bg: #0c2424;
            --assistant-text: #b0c8c8;
            --code-bg: #051818;
            --code-fg: #b0c8c8;
          }

          /* dusk — lavender evening, peach light (2026-10-16) */
          [data-theme="dusk"] {
            --bg: #3a3346;
            --surface: #443c52;
            --surface2: #4e465e;
            --text: #f3eef8;
            --muted: #a99ebb;
            --text-dim: #cbc2d9;
            --accent: #f0b37e;
            --border: #5d546e;
            --user-bg: #f0b37e;
            --user-text: #2a2333;
            --assistant-bg: #443c52;
            --assistant-text: #e9e2f2;
            --code-bg: #2b2535;
            --code-fg: #e9e2f2;
          }

          /* ocean — blue slate, sea-glass accent (2026-10-16) */
          [data-theme="ocean"] {
            --bg: #2b3a4a;
            --surface: #34465a;
            --surface2: #3e5268;
            --text: #eef3f8;
            --muted: #95a9bf;
            --text-dim: #bfcddc;
            --accent: #7fd1c7;
            --border: #4c6178;
            --user-bg: #7fd1c7;
            --user-text: #13222c;
            --assistant-bg: #34465a;
            --assistant-text: #e3ebf3;
            --code-bg: #1f2b37;
            --code-fg: #e3ebf3;
          }

          /* rose — dusty mauve, soft pink light (2026-10-16) */
          [data-theme="rose"] {
            --bg: #4a3a40;
            --surface: #55434a;
            --surface2: #604d55;
            --text: #f8eef1;
            --muted: #b89da6;
            --text-dim: #d8c3ca;
            --accent: #f2a7b8;
            --border: #705b63;
            --user-bg: #f2a7b8;
            --user-text: #2e2226;
            --assistant-bg: #55434a;
            --assistant-text: #efe2e6;
            --code-bg: #33282c;
            --code-fg: #efe2e6;
          }

          /* sage — pale green paper, leaf accent (2026-10-16) */
          [data-theme="sage"] {
            --bg: #dfe6dc;
            --surface: #d2dccf;
            --surface2: #c5d1c1;
            --text: #1f2a1e;
            --muted: #5e6e5b;
            --text-dim: #3f4d3d;
            --accent: #3f6a3b;
            --border: #b3c2ae;
            --user-bg: #2f4a2c;
            --user-text: #eef3ec;
            --assistant-bg: #d2dccf;
            --assistant-text: #1f2a1e;
            --code-bg: #1f2a1e;
            --code-fg: #dfe6dc;
          }

          /* sand — warm dune, terracotta accent (2026-10-16) */
          [data-theme="sand"] {
            --bg: #efe3cf;
            --surface: #e6d6bd;
            --surface2: #dccaad;
            --text: #2b2116;
            --muted: #7a6a55;
            --text-dim: #54473a;
            --accent: #a8452b;
            --border: #cfb995;
            --user-bg: #a8452b;
            --user-text: #fdf6ec;
            --assistant-bg: #e6d6bd;
            --assistant-text: #2b2116;
            --code-bg: #2b2116;
            --code-fg: #efe3cf;
          }

          /* owl — moonlit pale on slate, the second light theme alongside paper */
          [data-theme="owl"] {
            --bg: #f0eef5;
            --surface: #e6e3ee;
            --surface2: #d8d4e2;
            --text: #1a1825;
            --muted: #6a6478;
            --text-dim: #4e4860;
            --accent: #5b4d80;
            --border: #b8b0c8;
            --user-bg: #2a2438;
            --user-text: #f0eef5;
            --assistant-bg: #e6e3ee;
            --assistant-text: #1a1825;
            --code-bg: #2a2438;
            --code-fg: #d8d4e2;
          }

          /* Six font sets — three sans/serif body fonts, one each from
             two mono families. --font-display follows body for serif/mono
             so headings feel cohesive; for sans body it stays Lora so
             markdown headings still read as book chapters. */

          [data-font="system"] {
            --font-body: system-ui, -apple-system, sans-serif;
            --font-display: Lora, Georgia, serif;
          }

          [data-font="inter"] {
            --font-body: "Inter", system-ui, sans-serif;
            --font-display: "Inter", system-ui, sans-serif;
          }

          [data-font="lora"] {
            --font-body: Lora, Georgia, serif;
            --font-display: Lora, Georgia, serif;
          }

          [data-font="crimson"] {
            --font-body: "Crimson Pro", Georgia, serif;
            --font-display: "Crimson Pro", Georgia, serif;
          }

          [data-font="dm-mono"] {
            --font-body: "DM Mono", ui-monospace, monospace;
            --font-display: "DM Mono", ui-monospace, monospace;
          }

          [data-font="jetbrains"] {
            --font-body: "JetBrains Mono", ui-monospace, monospace;
            --font-display: "JetBrains Mono", ui-monospace, monospace;
          }

          /* Nav size variants — override --nav-h. Compact buys more
             vertical real estate on small screens; comfortable is friendlier
             touch target on tablets. */
          [data-nav-size="compact"]     { --nav-h: 40px; }
          [data-nav-size="comfortable"] { --nav-h: 64px; }

          /* Focus mode — hbar.ink-inspired minimal surface. Hides the
             global nav and zeroes the page padding-top so the chat
             panel (or whatever route is active) takes the full viewport.
             Chat-side also collapses the sessions sidebar via JS;
             together these strip the chrome to just composer + stream.
             Toggle is a small Exit pill rendered inside chat itself. */
          [data-focus="true"] nav.bf-nav { display: none; }
          [data-focus="true"] .bf-page-wrap { padding-top: 0 !important; }

          * { box-sizing: border-box; }
          html, body { margin: 0; background: var(--bg); color: var(--text); font-family: var(--font-body); -webkit-text-size-adjust: 100%; }
          body { overflow-x: hidden; }
          ::-webkit-scrollbar { width: 6px; }
          ::-webkit-scrollbar-track { background: var(--bg); }
          ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }

          /* Resize handle for react-resizable-panels — visible bar between
             panels, brightens on hover and while actively dragged. Default
             is vertical (column resize, 4px wide). The --horizontal modifier
             swaps axes for row resize (4px tall). The ::after pseudo extends
             the hit zone ±4px on the cross axis without changing visuals. */
          .bf-resize-handle {
            width: 4px;
            background: var(--border);
            transition: background 0.15s ease;
            position: relative;
          }
          .bf-resize-handle--horizontal {
            width: auto;
            height: 4px;
          }
          .bf-resize-handle:hover,
          .bf-resize-handle[data-resize-handle-active] {
            background: var(--accent);
          }
          .bf-resize-handle::after {
            content: '';
            position: absolute;
            top: 0;
            bottom: 0;
            left: -4px;
            right: -4px;
          }
          .bf-resize-handle--horizontal::after {
            top: -4px;
            bottom: -4px;
            left: 0;
            right: 0;
          }

          .bf-nav { padding: 0 24px; gap: 32px; }
          .bf-nav-links { display: flex; gap: 2px; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; min-width: 0; flex: 0 1 auto; }
          .bf-nav-links::-webkit-scrollbar { display: none; }
          .bf-nav-link { white-space: nowrap; }
          .bf-brand-name { display: inline; }

          @media (max-width: 768px) {
            .bf-nav { padding: 0 12px; gap: 12px; }
            .bf-nav-link { padding: 6px 10px !important; font-size: 12px !important; }
          }
          /* the quiet home's asks (PARENTS-HOME-1): a press target that answers the pointer */
          /* a card pressed open inside a cut job result lies in flow, so the cut lifts while it is open (MEMBERS-13) */
          .cc-jobtext:has([data-infocard]) { max-height: none !important; -webkit-mask-image: none !important; mask-image: none !important; }
          .cc-ask { transition: background-color 150ms ease-out, border-color 150ms ease-out, transform 120ms ease-out; }
          .cc-ask:hover:not(:disabled) { border-color: color-mix(in srgb, var(--border) 50%, var(--accent) 50%) !important; }
          .cc-ask:active:not(:disabled) { transform: scale(0.99); }
          .cc-ask:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
          .bf-brand-owner { font-size: 17px !important; }
          .cc-pane-q { font: inherit; font-size: 15px; min-height: 40px; padding: 0 16px; border-radius: 10px; cursor: pointer; color: var(--text); background: transparent; border: 1px solid var(--border); transition: background-color 150ms ease-out; }
          .cc-pane-q:hover { background: color-mix(in srgb, var(--text) 7%, transparent); }
          .cc-pane-q:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
          .bf-quiet-menu { font-family: inherit !important; font-size: 15px !important; letter-spacing: 0 !important; padding: 8px 16px !important; color: var(--text) !important; border-radius: 10px !important; }
          @media (max-width: 480px) {
            .bf-brand-name { display: none; }
            /* the quiet home (PARENTS-HOME-1): the owner's name stays on a phone, it is what says whose brain this is */
            .bf-brand-name.bf-brand-owner { display: inline; }
            .bf-chat-input-bar { padding-left: 12px !important; padding-right: 12px !important; }
          }
        `}</style>
      </Head>
      {!embedded && <Nav />}
      {!embedded && <SidesFooter />}
      {/* ask hbar (MEMBERS-14): one fixed corner button on every top-level screen, never inside a pane */}
      {!embedded && <HelpButton />}
      {/* the radio (LISTEN-1): the console's one audio owner, top-level only, so a page or pane change never stops it */}
      {!embedded && <ListenStrip />}
      {updateReady && <UpdateToast />}
      <div className="bf-page-wrap" style={{
        // Match the nav's actual rendered height (--nav-h content + safe-
        // area padding-top) so page content starts below the fixed nav in
        // both browser mode and PWA standalone mode. --nav-h is set on
        // <html> from localStorage by the hydration effect above; falls
        // back to 52px by the :root default.
        paddingTop: embedded ? 0 : 'calc(var(--nav-h) + env(safe-area-inset-top, 0px))',
        minHeight: '100vh',
        backgroundColor: 'var(--bg)',
        color: 'var(--text)',
        fontFamily: 'var(--font-body)',
      }}>
        <Component {...pageProps} />
      </div>
    </>
  )
}
