import { useRouter } from 'next/router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { makeBridge, acceptMessage, seedName } from '../../lib/appBridge'
import { APP_SANDBOX } from '../../lib/appLane'
import useConsoleLang from '../../lib/useConsoleLang'

// Iframe host shell for installed brain apps.
//
// Routing:
//   /apps/<id>          (this page)            — Next.js dynamic route, host shell.
//   /api/bf/apps/<id>/  (brain api StaticFiles) — the iframe content. Proxied
//                                                 through ui/pages/api/bf/[...path].js.
//
// The host fetches /api/bf/apps/list to look up the app by id, then renders an
// iframe pointing at the brain api's mounted bundle. Apps publish manifest +
// pre-built dist/; brain api serves static files; this page wraps with the
// postMessage bridge.
//
// The bridge (contract, intents, permission gates) lives in ui/lib/appBridge.js.
//
// Trust posture (2026-10-16): the app is NOT trusted with the console's authority. The iframe is
// sandboxed WITHOUT allow-same-origin, and every app file is served with a sandbox CSP
// (ui/lib/appLane.js), so the app runs in an opaque origin: it cannot read this page, its storage
// or cookies, and the /api/bf proxy refuses its requests (it holds the owner key). The postMessage
// bridge below is the only way an app acts. The app's localStorage is a shim kept by this page per
// app id, seeded through the iframe's name attribute and saved through storage.* intents.
//
// Created: 2026-05-08

// The skin tokens an app may read (meta.theme, and the bf.theme push when the skin changes).
// meta.theme also carries the console language (2026-11-28, SEQ-1123-394d8a): the app runs in an opaque
// origin and cannot read GET /cc/layout itself, so the host passes its lang ('en' until the bridge answers).
const THEME_TOKENS = ['--bg', '--surface', '--surface2', '--text', '--text-dim', '--muted', '--accent',
  '--border', '--user-bg', '--user-text', '--assistant-bg', '--assistant-text', '--code-bg', '--code-fg',
  '--font-body', '--font-display', '--font-mono']

function readTheme(raw) {
  const lang = typeof raw === 'string' && /^[a-z]{2,3}$/.test(raw) ? raw : 'en'
  if (typeof window === 'undefined') return { tokens: {}, lang }
  const root = document.documentElement
  const cs = getComputedStyle(root)
  const tokens = {}
  for (const t of THEME_TOKENS) { const v = cs.getPropertyValue(t).trim(); if (v) tokens[t] = v }
  return { tokens, theme: root.dataset.theme || null, font: root.dataset.font || null, lang }
}

export default function AppHost() {
  const router = useRouter()
  const { id } = router.query

  const [appInfo, setAppInfo] = useState(null)
  const [error, setError] = useState(null)
  const iframeRef = useRef(null)
  const lang = useConsoleLang()
  const langRef = useRef(lang)
  langRef.current = lang
  const pushRef = useRef(null)

  // Look up the app by id once we have it from the router.
  useEffect(() => {
    if (!id || typeof id !== 'string') return
    let cancelled = false
    fetch('/api/bf/apps/list')
      .then(r => r.ok ? r.json() : Promise.reject(r.status))
      .then(data => {
        if (cancelled) return
        const app = (data.apps || []).find(a => a.id === id)
        if (!app) { setError({ code: 'not_installed', id }); return }
        if (app.enabled === false) { setError({ code: 'disabled', id }); return }
        setAppInfo(app)
      })
      .catch(e => { if (!cancelled) setError({ code: 'fetch_failed', detail: String(e) }) })
    return () => { cancelled = true }
  }, [id])

  // The bridge and the app's saved storage, built once per app. The seed goes into the iframe's
  // name attribute before the frame loads; the shim inside reads it and clears it.
  const lane = useMemo(() => {
    if (!appInfo || typeof window === 'undefined') return null
    let ls = null
    try { ls = window.localStorage } catch (_) { ls = null }
    const bridge = makeBridge({
      appInfo,
      fetch: (...a) => window.fetch(...a),
      ls,
      brainName: process.env.NEXT_PUBLIC_BRAIN_NAME || 'brain',
      theme: () => readTheme(langRef.current),
      navigate: (route) => router.push(route),
      // chat.ask (2026-11-21): beside the conversation (the pane is a same-origin frame of /cc) the text
      // goes to the main chat through the console's own cc-ask / cc-send messages; opened on its own,
      // the app hands over to /cc?ask=, which only fills the typing box (no referrer from a desk page).
      toChat: ({ text, send }) => {
        if (window.parent && window.parent !== window) {
          window.parent.postMessage({ type: send ? 'cc-send' : 'cc-ask', text }, window.location.origin)
          return 'console'
        }
        router.push('/cc?ask=' + encodeURIComponent(text))
        return 'page'
      },
    })
    return { bridge, seed: seedName(bridge.store) }
  }, [appInfo])

  // postMessage bridge. Mounts once we have app info; tears down on unmount or app change.
  useEffect(() => {
    if (!lane) return

    function onMessage(event) {
      // The frame's origin is opaque ("null"), so the check is on the sender's window: only the
      // app's own frame is answered. Replies go to that window with '*' (an opaque origin cannot
      // be named as a target); nothing else receives them.
      const frame = iframeRef.current && iframeRef.current.contentWindow
      if (!acceptMessage(event, frame)) return
      const msg = event.data
      lane.bridge.handleIntent(msg).then(result => {
        try {
          event.source.postMessage({ type: 'reply', request_id: msg.request_id, ...result }, '*')
        } catch (_) { /* iframe gone */ }
      })
    }

    window.addEventListener('message', onMessage)

    // Skin changes (Settings, the layout file) reach the app as a bf.theme message.
    let last = ''
    const pushTheme = () => {
      const t = readTheme(langRef.current)
      const s = JSON.stringify(t)
      if (s === last) return
      last = s
      const frame = iframeRef.current && iframeRef.current.contentWindow
      try { if (frame) frame.postMessage({ type: 'bf.theme', ...t }, '*') } catch (_) { /* frame gone */ }
    }
    pushRef.current = pushTheme
    const obs = new MutationObserver(pushTheme)
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-font', 'style'] })
    const el = iframeRef.current
    const onLoad = () => { last = ''; pushTheme() }
    if (el) el.addEventListener('load', onLoad)

    return () => {
      window.removeEventListener('message', onMessage)
      pushRef.current = null
      obs.disconnect()
      if (el) el.removeEventListener('load', onLoad)
    }
  }, [lane])

  // The console language arrives after the first paint (GET /cc/layout); an app already loaded hears it as bf.theme.
  useEffect(() => { if (pushRef.current) pushRef.current() }, [lang])

  if (error) {
    return (
      <div style={{ padding: '32px', color: 'var(--text)', fontFamily: 'var(--font-body)' }}>
        <div style={{ fontSize: '15px', marginBottom: '8px' }}>App not loadable.</div>
        <div style={{ fontSize: '13px', color: 'var(--muted)' }}>
          {error.code === 'not_installed' && <>No app with id <code>{error.id}</code> is installed.</>}
          {error.code === 'disabled' && <>App <code>{error.id}</code> is installed but disabled.</>}
          {error.code === 'fetch_failed' && <>Could not reach the brain api: {error.detail}</>}
        </div>
      </div>
    )
  }

  if (!appInfo || !lane) {
    return (
      <div style={{ padding: '32px', color: 'var(--muted)', fontFamily: 'var(--font-body)', fontSize: '13px' }}>
        Loading…
      </div>
    )
  }

  return (
    // The wrapper is fixed to the viewport below the nav and clips any
    // overflow. Without this, the brain UI's outer page (with its own
    // theme bg) shows through below the iframe whenever the brain is in
    // a different theme than the app inside — visible as a colored stripe
    // when scrolled. Fixed-position wrapper guarantees the iframe owns
    // the entire below-nav area edge-to-edge.
    <div
      style={{
        position: 'fixed',
        top: 'calc(var(--nav-h, 52px) + env(safe-area-inset-top, 0px))',
        left: 0,
        right: 0,
        bottom: 0,
        overflow: 'hidden',
        backgroundColor: 'var(--bg)',
      }}
    >
      <iframe
        ref={iframeRef}
        title={appInfo.name}
        // Point at index.html explicitly. The directory-form URL
        // (/api/bf/apps/<id>/) gets 308'd by Next.js to the no-slash form,
        // which breaks relative URLs like ./styles.css inside the iframe
        // (they'd resolve to /api/bf/apps/styles.css — wrong directory).
        // Pointing at /index.html keeps the iframe document.location
        // anchored in the app's directory so relative URLs resolve right.
        src={`/api/bf/apps/${appInfo.id}/index.html`}
        // No allow-same-origin (2026-10-16): the app gets an opaque origin and only the bridge.
        // The same list is sent as the files' CSP sandbox (ui/lib/appLane.js APP_SANDBOX).
        sandbox={APP_SANDBOX}
        name={lane.seed}
        style={{
          width: '100%',
          height: '100%',
          border: 'none',
          backgroundColor: 'var(--bg)',
          display: 'block',
        }}
      />
    </div>
  )
}
