// FIRST-RUN-2 (2026-12-22): the first look at a member's computer, inside "Bring in this computer".
// Shown the moment the list arrives (before any choice): the map of their areas with each guess's source and
// "Looks right?", the AI tools found (each off, "Bring all" says what it does, "Stays on your box"), "How I
// work", the large files that stay on the computer, and the storage offer when it applies. After the run: the
// "How I work" proposal to use or leave, and the cards of what stayed on the computer, each fetched on press.
// Words and pure helpers: ui/lib/firstLook.js. Api: api/first_run.py routes in api/main.py.
import { useEffect, useState } from 'react'
import { fmt, detectPicks, bringAll, howParts, areaLine, lookWords } from '../lib/firstLook'

const API = '/api/bf'
const post = (u, body) => fetch(`${API}${u}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  .then(r => r.json().then(j => (r.ok ? j : { error: j.detail || 'failed' })).catch(() => ({ error: 'failed' }))).catch(() => ({ error: 'failed' }))
const get = (u) => fetch(`${API}${u}`, { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null)

// The tools' marks: one stroke each, in the card's ink (no vendor logos).
function Mark({ k }) {
  const p = {
    claude_code: 'M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 6l-3 12',
    codex: 'M5 7h14v10H5zM8 11l2 1.5L8 14M12 14h4',
    cursor: 'M6 4l12 7-5.5 1.5L10 18z',
    claude_app: 'M5 6h14v9H10l-4 3v-3H5z',
    chatgpt_app: 'M5 6h14v9H10l-4 3v-3H5zM9 10.5h6',
    how: 'M6 5h9l3 3v11H6zM9 11h6M9 14h6M9 17h4',
  }[k] || 'M6 6h12v12H6z'
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="fl-mark">
      <path d={p} stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function Switch({ on, onFlip, label, disabled }) {
  return (
    <button type="button" role="switch" aria-checked={!!on} aria-label={label} disabled={disabled}
      className={`fl-switch${on ? ' fl-switch-on' : ''}`} onClick={onFlip}>
      <span className="fl-knob" />
    </button>
  )
}

function MapArea({ a, L, verdict, onVerdict }) {
  const [renaming, setRenaming] = useState(false)
  const [name, setName] = useState(a.name)
  const v = verdict && verdict.verdict
  return (
    <li className={`fl-area${v === 'yes' ? ' fl-area-yes' : ''}`}>
      <div className="fl-area-text">
        <span className="fl-area-name">{(verdict && verdict.name) || a.name}</span>
        <span className="fl-area-line">{areaLine(a, L)}</span>
      </div>
      {renaming ? (
        <form className="fl-rename" onSubmit={(e) => { e.preventDefault(); onVerdict(a.id, 'no', name); setRenaming(false) }}>
          <input aria-label={L.rename} value={name} onChange={e => setName(e.target.value)} maxLength={80} />
          <button type="submit" className="fl-btn fl-small">{L.save}</button>
        </form>
      ) : (
        <div className="fl-yn" role="group" aria-label={L.looksRight}>
          <button type="button" className={`fl-btn fl-small${v === 'yes' ? ' fl-on' : ''}`} aria-pressed={v === 'yes'} onClick={() => onVerdict(a.id, 'yes')}>{L.yes}</button>
          <button type="button" className={`fl-btn fl-small${v === 'no' ? ' fl-on' : ''}`} aria-pressed={v === 'no'} onClick={() => setRenaming(true)}>{L.no}</button>
        </div>
      )}
    </li>
  )
}

export default function FirstLook({ lang = 'en', survey, step, picks, setPicks, onChange }) {
  const L = lookWords(lang)
  const [verdicts, setVerdicts] = useState((survey && survey.map_verdicts) || {})
  const [storage, setStorage] = useState(null)
  const [how, setHow] = useState(null)          // GET /how-i-work proposal
  const [howSaid, setHowSaid] = useState(null)  // 'applied' | 'dropped' | { error }
  const [cards, setCards] = useState(null)      // GET /index-cards
  const [asked, setAsked] = useState({})        // card id -> say
  useEffect(() => { if (survey && survey.map_verdicts) setVerdicts(survey.map_verdicts) }, [survey && survey.at])
  const after = step === 'pulling' || step === 'pulled'
  useEffect(() => {
    if (!after) return
    get('/how-i-work').then(j => setHow(j && j.proposal))
    get('/index-cards?limit=6').then(setCards)
  }, [after])
  if (!survey || !survey.detect) return null
  const d = survey.detect
  const map = survey.map || []
  const st = storage || survey.storage
  const dp = detectPicks(d, picks)
  const idx = (survey.groups || []).filter(g => g.kind === 'index' && g.proposal !== 'leave')
  const idxFiles = idx.reduce((s, g) => s + g.files, 0)
  const idxBytes = idx.reduce((s, g) => s + g.bytes, 0)
  const verdict = async (id, v, name) => {
    const j = await post('/documents/import-laptop/map', { id, verdict: v, name })
    if (j && j.map_verdicts) setVerdicts(j.map_verdicts)
  }
  const flip = (id) => setPicks(p => ({ ...(p || {}), [id]: !(p && p[id]) }))
  const allYes = map.length > 0 && map.every(a => verdicts[a.id] && verdicts[a.id].verdict === 'yes')
  const hp = d.how ? howParts(d.how.sample, d.how.files) : null

  return (
    <div className="fl">
      {step === 'plan' && map.length > 0 && (
        <section className="fl-sec" aria-labelledby="fl-map-t">
          <h3 id="fl-map-t" className="fl-title">{L.mapTitle}</h3>
          <p className="fl-sub">{L.mapSub}</p>
          <ul className="fl-areas">
            {map.map(a => <MapArea key={a.id} a={a} L={L} verdict={verdicts[a.id]} onVerdict={verdict} />)}
          </ul>
          <div className="fl-row">
            {allYes ? <p className="fl-note" role="status">{L.thanks}</p>
              : <button type="button" className="fl-btn fl-primary" onClick={() => verdict('all', 'yes')}>{L.allRight}</button>}
          </div>
        </section>
      )}

      {step === 'plan' && (d.apps.length > 0 || d.how) && (
        <section className="fl-sec fl-tools" aria-labelledby="fl-tools-t">
          <div className="fl-head">
            <h3 id="fl-tools-t" className="fl-title">{L.toolsTitle}</h3>
            <p className="fl-stays">{L.stays}</p>
          </div>
          <ul className="fl-apps">
            {d.apps.map(a => (
              <li key={a.key} className="fl-app">
                <Mark k={a.key} />
                <div className="fl-app-text">
                  <span className="fl-app-name">{L.names[a.key]}{a.how === 'not_verified' && <span className="fl-pill">{L.notVerified}</span>}</span>
                  <span className="fl-app-meta">
                    {L.found(fmt(a.found_bytes))}
                    {a.how === 'bring' && a.group ? ` · ${L.keeps(fmt(a.store_bytes), a.store_estimate)}` : ''}
                  </span>
                  {a.how === 'not_verified' && <span className="fl-app-why">{L.cursorWhy}</span>}
                  {a.how === 'export' && <span className="fl-app-why">{L.exportWhy[a.key]} <a className="fl-link" href="#mi-chats">{L.toChats}</a></span>}
                  {a.how === 'bring' && !a.group && <span className="fl-app-why">{L.nothing}</span>}
                </div>
                {a.how === 'bring' && a.group
                  ? <Switch on={picks && picks[a.group]} onFlip={() => flip(a.group)} label={L.names[a.key]} />
                  : <Switch on={false} disabled label={L.names[a.key]} />}
              </li>
            ))}
            {d.how && (
              <li className="fl-app">
                <Mark k="how" />
                <div className="fl-app-text">
                  <span className="fl-app-name">{L.howTitle}</span>
                  <span className="fl-app-meta">{L.howLine(hp)}</span>
                  <span className="fl-app-why">{L.howWhy}</span>
                </div>
                <Switch on={picks && picks[d.how.group]} onFlip={() => flip(d.how.group)} label={L.howTitle} />
              </li>
            )}
          </ul>
          {d.all.length > 0 && (
            <div className="fl-all">
              <button type="button" className="fl-btn" disabled={dp.all} onClick={() => setPicks(p => bringAll(d, p))}>{dp.all ? L.allOn : L.bringAll}</button>
              <p className="fl-note">{L.bringAllSays}</p>
            </div>
          )}
          {d.apps.some(a => a.store_estimate) && <p className="fl-note fl-dim">{L.keepsNote}</p>}
        </section>
      )}

      {step === 'plan' && idxFiles > 0 && <p className="fl-note fl-large">{L.largeLine(idxFiles, fmt(idxBytes))}</p>}

      {step === 'plan' && st && (st.show ? (
        <section className="fl-sec fl-storage" aria-labelledby="fl-st-t">
          <h3 id="fl-st-t" className="fl-title">{L.storageTitle}</h3>
          <p className="fl-sub">{st.why === 'asked' ? L.storageAsked : L.storageOver(fmt(st.inventory_bytes), fmt(st.free_bytes))}</p>
          <p className="fl-sub">{L.storageOffer}</p>
        </section>
      ) : idxFiles > 0 && (
        <button type="button" className="fl-link fl-ask" onClick={async () => { const j = await post('/documents/import-laptop/storage', { ask: true }); if (j && !j.error) setStorage(j) }}>{L.storageAsk}</button>
      ))}

      {after && how && !how.applied && !how.dropped && howSaid !== 'applied' && howSaid !== 'dropped' && (
        <section className="fl-sec" aria-labelledby="fl-how-t">
          <h3 id="fl-how-t" className="fl-title">{L.howReview}</h3>
          <details className="fl-block"><summary className="fl-link">{L.howLine(howParts(how.files.map(f => f.replace(/^How I work\//, '')), how.files.length))}</summary><pre>{how.block}</pre></details>
          <div className="fl-row">
            <button type="button" className="fl-btn fl-primary" onClick={async () => { const j = await post('/how-i-work/apply', { id: how.id }); setHowSaid(j.error ? { error: j.error } : 'applied'); if (onChange) onChange() }}>{L.howUse}</button>
            <button type="button" className="fl-btn" onClick={async () => { await post('/how-i-work/drop', {}); setHowSaid('dropped') }}>{L.howNot}</button>
          </div>
          {howSaid && howSaid.error && <p className="fl-note fl-bad" role="alert">{howSaid.error}</p>}
        </section>
      )}
      {after && (howSaid === 'applied' || howSaid === 'dropped') && <p className="fl-note" role="status">{howSaid === 'applied' ? L.howApplied : L.howDropped}</p>}

      {after && cards && cards.total > 0 && (
        <section className="fl-sec" aria-labelledby="fl-cards-t">
          <h3 id="fl-cards-t" className="fl-title">{L.cardsTitle}</h3>
          <p className="fl-sub">{L.largeLine(cards.total, fmt(cards.bytes))}</p>
          <ul className="fl-cards">
            {cards.cards.map(c => (
              <li key={c.id} className="fl-card">
                <div className="fl-app-text"><span className="fl-app-name">{c.name.split('/').pop()}</span><span className="fl-app-meta">{c.line}</span>
                  {asked[c.id] && <span className="fl-app-why">{asked[c.id]}</span>}</div>
                <button type="button" className="fl-btn fl-small" disabled={!!asked[c.id]} onClick={async () => {
                  const j = await post('/index-cards/fetch', { id: c.id })
                  setAsked(a => ({ ...a, [c.id]: j.error || (j.installed ? (j.request && j.request.say) || L.fetching : L.noCourier) }))
                }}>{asked[c.id] ? L.fetching : L.fetch}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <style jsx>{`
        .fl { display: grid; gap: 18px; margin: 14px 0 4px 42px; }
        .fl-sec { border: 1px solid var(--border); border-radius: 16px; padding: 18px 18px 16px; background: var(--surface2, var(--surface)); }
        .fl-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px 16px; }
        .fl-title { margin: 0 0 4px; font-family: var(--font-display); font-weight: 600; font-size: 20px; line-height: 1.3; color: var(--text); text-wrap: balance; }
        .fl-sub { margin: 0 0 10px; font-size: 16px; line-height: 1.5; color: var(--text-dim, var(--muted)); max-width: 44em; }
        .fl-stays { margin: 0; font-family: var(--font-mono, ui-monospace, monospace); font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--accent); }
        .fl-note { margin: 0; font-size: 15px; line-height: 1.5; color: var(--text); opacity: 0.88; max-width: 44em; }
        .fl-dim { color: var(--text-dim, var(--muted)); opacity: 1; font-size: 14px; }
        .fl-bad { color: #d98c7a; }
        .fl-areas, .fl-apps, .fl-cards { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
        .fl-area, .fl-app, .fl-card { display: flex; align-items: center; gap: 14px; padding: 12px 2px; border-top: 1px solid var(--border); }
        .fl-area:first-child, .fl-app:first-child, .fl-card:first-child { border-top: 0; }
        .fl-area-text, .fl-app-text { display: grid; gap: 2px; flex: 1 1 auto; min-width: 0; }
        .fl-area-name, .fl-app-name { font-size: 17px; color: var(--text); overflow-wrap: anywhere; display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .fl-area-line, .fl-app-meta { font-size: 14px; color: var(--text-dim, var(--muted)); overflow-wrap: anywhere; }
        .fl-app-why { font-size: 14px; line-height: 1.45; color: var(--text-dim, var(--muted)); max-width: 40em; }
        .fl-area-yes .fl-area-name::after { content: '✓'; color: var(--accent); font-size: 14px; }
        .fl-yn, .fl-row, .fl-rename { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
        .fl-row { margin-top: 12px; }
        .fl-rename input { font: inherit; font-size: 15px; padding: 8px 10px; border-radius: 10px; border: 1px solid var(--border); background: var(--bg); color: var(--text); width: 12em; }
        .fl-btn { font: inherit; font-size: 16px; min-height: 44px; padding: 0 18px; border-radius: 12px; cursor: pointer; background: transparent; color: var(--text); border: 1px solid var(--border); }
        .fl-small { font-size: 14px; min-height: 36px; padding: 0 12px; border-radius: 10px; }
        .fl-on { border-color: var(--text); }
        .fl-primary { background: var(--text); color: var(--bg); border-color: var(--text); }
        .fl-btn:disabled { opacity: 0.55; cursor: default; }
        .fl-btn:focus-visible, .fl-switch:focus-visible, .fl-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
        .fl-link { background: none; border: 0; padding: 0; font: inherit; font-size: 14px; color: var(--accent); text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
        .fl-ask { justify-self: start; font-size: 15px; }
        .fl-mark { flex-shrink: 0; color: var(--text-dim, var(--muted)); }
        .fl-pill { font-family: var(--font-mono, ui-monospace, monospace); font-size: 10px; letter-spacing: 0.12em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); color: var(--text-dim, var(--muted)); }
        .fl-switch { position: relative; flex-shrink: 0; width: 46px; height: 28px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg); cursor: pointer; padding: 0; transition: background 160ms ease, border-color 160ms ease; }
        .fl-switch-on { background: var(--text); border-color: var(--text); }
        .fl-switch:disabled { opacity: 0.35; cursor: default; }
        .fl-knob { position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 999px; background: var(--text-dim, var(--muted)); transition: transform 160ms ease, background 160ms ease; }
        .fl-switch-on .fl-knob { transform: translateX(18px); background: var(--bg); }
        .fl-all { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); }
        .fl-all .fl-note { flex: 1 1 18em; font-size: 14px; color: var(--text-dim, var(--muted)); opacity: 1; }
        .fl-block pre { white-space: pre-wrap; font-family: var(--font-mono, ui-monospace, monospace); font-size: 12.5px; line-height: 1.5; max-height: 18em; overflow: auto; padding: 12px; border-radius: 10px; background: var(--code-bg, var(--bg)); color: var(--code-fg, var(--text)); }
        @media (max-width: 640px) { .fl { margin-left: 0; } }
        @media (max-width: 520px) {
          .fl-sec { padding: 14px 14px 12px; }
          .fl-area { flex-wrap: wrap; }
          .fl-yn { width: 100%; }
        }
        @media (prefers-reduced-motion: reduce) { .fl-switch, .fl-knob { transition: none; } }
      `}</style>
    </div>
  )
}
