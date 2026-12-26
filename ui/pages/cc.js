import Head from 'next/head'
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import ReactMarkdown, { defaultUrlTransform } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { splitPaths, isImagePath, isMdPath, rawUrl, hrefToPath, rawHrefToMdPath, splitAttached, remarkPathLinks, remarkTidyLinks, folderMarks, baseAt, codeTarget } from '../lib/pathlinks'
import { locate, positionOf } from '../lib/spanpick'
import { localPlan, capture, stamp, urgentLines, surfaceOn, homeButtons } from '../lib/layout'
import { words, stepLabel, stepSub } from '../lib/consoleText'
import { jobsUrl, splitFinished, stripItems, stripLabel, dismissAction } from '../lib/jobs'
import { merge as logMerge, whenOf as logWhen, addLive as logAddLive, answerAll as logAnswerAll } from '../lib/cardlog'
import { startBody as reportStartBody, mine as reportsMine, href as reportHref, tone as reportTone, lines as reportLines } from '../lib/reports'
import { wantsThreads } from '../lib/home'
import { uploadFiles, fmtMB } from '../lib/bigUpload'
import { isQuiet, parseAsks, asksUrl, startOpens } from '../lib/quietHome'
import MoveInCards from '../components/MoveInCards'
import DotThread from '../components/DotThread'   // the companion thread, pinned first on the home (FIRST-RUN-2)
import MapCard from '../components/MapCard'
import ListeningCard from '../components/ListeningCard'
import FirstSignIn from '../components/FirstRun'
import SignInSteps from '../components/SignInSteps'
import SeatChoice from '../components/SeatChoice'
import { useSeatSwitch, SEAT_WORD, openMatch } from '../components/SeatSwitch'
import { SlashList, RestWords, useCommands, filterCommands, slashQuery } from '../components/SlashList'
import { currentStep, showFirstRun } from '../lib/firstRun'
import { CARDS_WAIT, readJson, retryIn, underLive } from '../lib/opening'
import { VEILS, readWall, setVeil, clearWall, setWallFromFile } from '../lib/wallpaper'
import { press, routeName, slashName, choiceName } from '../lib/presses'
import { synopsis, splitChoices, remarkMoney, remarkActions, remarkAgents, sentenceAround } from '../lib/choices'
import { splitTree } from '../lib/tree'
import { splitSteer, steerBody, sayUrl } from '../lib/steer'
import { forwardSwipe, px as wheelPx } from '../lib/swipe'
import { cardClock, pressWords } from '../lib/permitClock'
import ThreadTree from '../components/ThreadTree'
import { Face } from '../lib/agentface'
import { useActivity, Light, LIGHT_CSS } from '../lib/activity'
import Spiders from '../components/Spiders'
import SurfaceCard, { SURFACE_CSS } from '../components/SurfaceCard'
import { sayMatch, keyIndex } from '../lib/surfaces'
import { isWallWord } from '../lib/wall'
import AskOperator from '../components/AskOperator'
import { pointOf, pointsIn, lineText, anchorSlot, findPoint, HOLD_MS } from '../lib/linetalk'
import LineSlot, { LINE_SLOT_CSS } from '../components/LineSlot'
import { pressSpans, quotedAt, isCommand, unquote, aboutLine, placeAbout, swapAbout, dropAbout } from '../lib/presstalk'
import { forTerminal, blockRuns, inlineRuns, termKey, readState, clampFrac, place as termPlace } from '../lib/termdock'
import YoursDock from '../components/YoursDock'
import { threadState, stateLook, StateDot, LaneMark, Legend, STATE, THREADCOLOR_CSS } from '../lib/threadcolor'
import { SKINS, FONT_SHAPES, fontFamily as shapeFamily, consoleTheme, consoleFont, showOwn, setConsoleTheme, setFont as setSkinFont, cachedLook, cacheLook, childLook, knownThread, THREAD_KEY } from '../lib/skin'

// CC — a plain chat surface backed by a reasoner running on the brain's own box.
//
// The page talks to a small bridge served on the SAME origin as the console at
// /cc/* (scripts/cc/cc-bridge.py, installed by scripts/cc/install.sh). The
// bridge runs one headless reasoner turn per message inside the brain repo,
// grounds it in the brain's persona and memory, keeps the conversation id, and
// answers as the brain. Nothing in the chat names a vendor; the person is
// talking to their brain.
//
// Sign-in happens here too, without a terminal: the bridge drives the CLI's
// login through a pseudo-terminal, hands us the sign-in URL, we hand back the
// code. The sign-in card has to name the account being signed into; that is
// the one place a vendor appears, because it is the person's own account.
//
// The tab is opt-in per brain: BRAIN_CC_ENABLED=true in .env makes the api
// list the `_cc` tab (api/apps.py). Without the bridge the page says so.

// The console's theme and font settings apply here too (Settings > appearance):
// every colour is a CSS variable set in _app.js, not a fixed palette.
const C = {
  ink: 'var(--text)', dim: 'var(--muted)', faint: 'var(--muted)', gold: 'var(--accent)',
  card: 'var(--surface2)', line: 'var(--border)', me: 'var(--user-bg)', meText: 'var(--user-text)', brain: 'var(--surface)', bad: '#7a3a2e',
  onAccent: 'var(--bg)', codeBg: 'var(--code-bg)', codeFg: 'var(--code-fg)',
}
const mono = { fontFamily: 'var(--font-mono, monospace)' }

// The second light (2026-10-18): jobs a thread started that still run after its turn ended. A ring
// beside the state light with the count; off when none. The tooltip names them, a click opens the board.
function JobsLight({ jobs, size = 8, fontSize = '10px' }) {
  const list = Array.isArray(jobs) ? jobs : []
  if (!list.length) return null
  const tip = `${list.length === 1 ? 'a job' : `${list.length} jobs`} from this conversation still running:\n` +
    list.map(j => `${j.title || 'untitled'} (${j.id})`).join('\n') + '\nclick: the board'
  const open = (e) => { e.preventDefault(); e.stopPropagation(); ccEmit('cc-open-route', { route: '/board', title: 'Board' }) }
  return (
    <a onClick={open} title={tip} style={{ ...mono, color: C.gold, fontSize, display: 'inline-flex', alignItems: 'center', gap: '4px', cursor: 'pointer', textDecoration: 'none', whiteSpace: 'nowrap', marginRight: '8px' }}>
      <span style={{ display: 'inline-block', width: `${size}px`, height: `${size}px`, borderRadius: '50%', boxSizing: 'border-box', border: `1.5px solid ${C.gold}`, backgroundColor: 'transparent' }} />
      {list.length} job{list.length === 1 ? '' : 's'}
    </a>
  )
}

// PANES-FIX-1 (2026-11-24): one /cc/health per page. /systems opens five chat frames at once and each asked the
// bridge itself (5.8 s for one, 3 to 4 s each with five). The frames on one page share one request held by the
// same-origin host window (made with the host's fetch, so a closed pane cannot strand the others), kept 5 s.
function sharedHealth(fresh) {
  let host = window
  try { if (window.parent !== window && window.parent.location.origin === window.location.origin) host = window.parent } catch {}
  const url = fresh === true ? '/cc/health?fresh=1' : '/cc/health'
  const c = host.__ccHealth
  if (fresh !== true && c && Date.now() - c.at < 5000) return c.p
  const p = readJson(url, undefined, host)   // a check that never answers ends, and is asked again (COLUMN-1)
  host.__ccHealth = { at: Date.now(), p }
  p.catch(() => { if (host.__ccHealth && host.__ccHealth.p === p) host.__ccHealth = null })
  return p
}
function shortModel(m) { return String(m || '').replace(/^claude-/, '').replace(/-\d{8}$/, '') }
// who answered (SEAT-SWITCH-1): "Claude · fable-5-2", "Codex · gpt-6.1-sol", "Open model · llama3.2:3b"
function answeredBy(meta) {
  const seat = (meta && meta.seat) || 'claude'
  const m = meta && meta.model && meta.model !== seat ? shortModel(meta.model) : ''
  return `${SEAT_WORD[seat] || seat}${m ? ` · ${m}` : ''}`
}
function kTok(n) { n = Number(n) || 0; return n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + 'k' : String(n) }
// The panel above the composer (hbar 2026-10-24): fixed asks, so the organizer thread needs no typing for the three daily questions.
const PANEL = {
  threads: 'Read the threads of the last 48 hours: the <recent> block, the day\'s commits in the world and in nous, ops/steward/done.tsv and ops/steward/queue.md, cc-job list. Report in detail in fixed blocks: done, running, open, owed by me. End with choices.',
  where: 'Where were we? This thread\'s last state in five lines: what was decided, what is running (cc-job list), what is owed by me, the next step. End with choices.',
  decide: 'Help me decide which activity to do now. List the open tracks with one line and a probability each, from NOW.md\'s owed list, the idea register and cc-job task list, then recommend one. End with choices.',
}
const SLASH = [
  { c: '/new', d: 'start a new thread' },
  { c: '/stop', d: 'stop the answer in progress; the thread keeps everything up to here (Esc does the same)' },
  { c: '/model', d: 'who answers this thread and on which model: /model alone lists them (open models too); /model opus, /model codex, /model open, /model gpt-6 (a short or family name is enough); /model default' },
  { c: '/seat', d: 'who answers this thread, on its default model: /seat claude, /seat codex or /seat local (an open model); the same list as /model' },
  { c: '/posture', d: 'own-box actions: /posture cards (every edit and command asks), /posture auto (the vendor classifier decides), /posture judged (TypeSafe scores each action; harmless runs, the rest ask)' },
  { c: '/pane', d: 'open a pane beside the chat: /pane /graph' },
  { c: '/files', d: 'open the files pane: what the brain made, what you gave it, your repositories' },
  { c: '/guide', d: 'open the guide and the tutorial beside the chat' },
  { c: '/file', d: '/file <path> [where]: the reasoner moves an artifact from out/ or in/ into the world where it belongs and commits (no push)' },
  { c: '/voice', d: 'the brain reads its answers aloud: /voice on, /voice off, /voice list (click a name), /voice <name>' },
  { c: '/talk', d: 'speak instead of typing: /talk listens (a pause or a second /talk ends it); /talk free on|off is hands-free, what you say sends by itself and listening restarts after the answer' },
  { c: '/thoughts', d: 'just thoughts: /thoughts on|off; what you say or attach is filed to the memo tape as a memo, not acted on; you sign the bits later' },
  { c: '/jobs', d: 'list jobs running on the box' },
  { c: '/threads', d: 'the earlier conversations, as the threads button shows them (also with the top row hidden)' },
  { c: '/help', d: 'this list' },
]

// The composer's buttons in a pane (2026-10-06): icons, one line high. Drawn here; never the browser's own look.
function IconBtn({ children, onClick, disabled, primary, on, title }) {
  const off = !!disabled
  return (
    <button onClick={onClick} disabled={off} title={title} aria-label={title}
      style={{ width: '34px', height: '34px', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, borderRadius: '9px',
               cursor: off ? 'default' : 'pointer', border: primary ? 'none' : `1px solid ${on ? C.gold : C.line}`,
               backgroundColor: primary ? (off ? C.card : C.gold) : 'transparent', color: primary ? (off ? C.dim : C.onAccent) : (on ? C.gold : C.dim) }}>{children}</button>
  )
}
const ico = { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' }
const IcoClip = () => <svg {...ico}><path d="M21.4 11.1l-9.2 9.2a6 6 0 01-8.5-8.5l9.2-9.2a4 4 0 015.7 5.7l-9.2 9.2a2 2 0 01-2.8-2.8l8.5-8.5" /></svg>
const IcoMic = () => <svg {...ico}><rect x="9" y="2" width="6" height="12" rx="3" /><path d="M5 10v1a7 7 0 0014 0v-1M12 18v4" /></svg>
const IcoStop = () => <svg {...ico}><rect x="6" y="6" width="12" height="12" rx="2" /></svg>
const IcoSend = () => <svg {...ico}><path d="M12 19V5M5 12l7-7 7 7" /></svg>

// A phone (hbar 2026-10-30, iPhone at 390 px): the title takes its own line, the chip rows scroll sideways
// instead of wrapping, and the column is sized to the visible viewport (dvh) so the composer stays above
// the browser bar. Desktop is untouched: everything here sits under the 640 px query.
// The header's buttons keep their words on one line and wrap as a row (2026-11-13: the surfaces made the row longer).
const CC_PHONE_CSS = `.cc-chips button { white-space: nowrap; }
@media (max-width: 640px) {
  .cc-shell { min-height: 0 !important; }
  .cc-col { height: calc(100dvh - var(--nav-h, 52px) - env(safe-area-inset-top, 0px)) !important; padding: 10px 12px calc(8px + env(safe-area-inset-bottom, 0px)) !important; }
  .cc-head { flex-direction: column; align-items: stretch !important; gap: 6px !important; position: relative; }
  .cc-title { letter-spacing: 0.08em !important; }
  .cc-title a { white-space: nowrap; }
  .cc-row { flex-wrap: nowrap !important; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
  .cc-row::-webkit-scrollbar { display: none; }
  .cc-row > * { flex: 0 0 auto; white-space: nowrap; }
  .cc-chips { position: static !important; justify-content: flex-start !important; }
  .cc-threads-pop { white-space: normal; }
  .cc-conv { min-height: 140px !important; }
  /* iOS zooms the page into any text box under 16 px and leaves it zoomed (hbar 2026-11-25, "always slightly adjusting size"):
     the composer was 15 px in a pane and followed a smaller saved text size. Every box holds 16 px or more on a phone. */
  textarea, select, input:not([type="checkbox"]):not([type="radio"]):not([type="file"]):not([type="range"]) { font-size: max(16px, 1em) !important; }
}`

function Btn({ children, onClick, disabled, primary, small, title, accent }) {
  const off = !!disabled
  return (
    <button onClick={onClick} disabled={off} title={title}
      style={{
        padding: small ? '6px 12px' : '10px 16px', borderRadius: '10px', cursor: off ? 'default' : 'pointer',
        border: primary ? 'none' : `1px solid ${accent ? C.gold : C.line}`,
        backgroundColor: primary ? (off ? C.card : C.gold) : 'transparent',
        color: primary ? (off ? C.dim : C.onAccent) : (accent ? C.gold : C.dim),
        fontWeight: primary ? 600 : 400, fontSize: small ? '12px' : '14px', fontFamily: small ? mono.fontFamily : 'inherit',
      }}>{children}</button>
  )
}

// The text inside a rendered code block, for its copy button (react-markdown hands the hast node over).
function hastText(node) {
  if (!node) return ''
  if (node.type === 'text') return node.value || ''
  return (node.children || []).map(hastText).join('')
}
function copyText(text) { try { navigator.clipboard.writeText(text || '') } catch {} }
function CopyLink({ text, label, style }) {
  const [done, setDone] = useState(false)
  return <a data-nopick="1" onClick={(e) => { e.stopPropagation(); copyText(text); setDone(true); setTimeout(() => setDone(false), 1200) }} title="copy" style={{ ...mono, fontSize: '10px', letterSpacing: '0.1em', textTransform: 'uppercase', color: done ? C.gold : C.faint, cursor: 'pointer', textDecoration: 'underline', ...(style || {}) }}>{done ? 'copied' : (label || 'copy')}</a>
}
// Learning mode (2026-10-13): when the tool line's "learn" is on, bold phrases and inline-code terms carry
// a small "learn" door. It opens a mini lesson made on demand by the bridge (POST /cc/learn: the reasoner on
// the small model, outside any thread), guess first, then the answer, and "save to deck" (learning/deck.tsv).
const LearnCtx = React.createContext({ on: false, thread: null })
// The terminal door on this brain (TERM-PANE-1, 2026-12-22): true once /claude/ answers, so a code block may offer
// "run in terminal"; never on a brain without the door, or with the terminal surface off in its layout.
const TermCtx = React.createContext(false)
// under a shell block: the press, alone on its line at the block's right edge (nothing when there is no terminal door)
function TermRunRow({ text }) {
  const on = React.useContext(TermCtx)
  if (!on) return null
  return <div style={{ display: 'flex', justifyContent: 'flex-end', padding: '3px 8px 0 0' }}><RunInTerm text={text} /></div>
}
// Run in terminal: the words go into the shell's input line, the dock opens if it was folded; Enter stays his.
function RunInTerm({ text, small, style }) {
  const on = React.useContext(TermCtx)
  const [done, setDone] = useState(false)
  if (!on) return null
  const go = (e) => { e.preventDefault(); e.stopPropagation(); ccEmit('cc-term-type', text); setDone(true); setTimeout(() => setDone(false), 1400) }
  return <a data-nopick="1" data-term-run="1" onMouseDown={e => e.stopPropagation()} onClick={go}
    title="Type this into the terminal below, without pressing Enter: read it there, then press Enter yourself"
    style={{ ...mono, fontSize: '10px', letterSpacing: '0.1em', textTransform: 'uppercase', color: done ? C.gold : C.faint, cursor: 'pointer', textDecoration: 'underline', whiteSpace: 'nowrap', ...(style || {}) }}>
    {done ? 'typed, Enter is yours' : (small ? '▸ terminal' : 'run in terminal')}</a>
}
function LearnDoor({ term }) {
  const learn = React.useContext(LearnCtx)
  const card = useCard()
  const [st, setSt] = useState(null)   // null | 'busy' | {question, answer, example, ...} | {error}
  const [shown, setShown] = useState(false)
  const [guess, setGuess] = useState('')
  const [saved, setSaved] = useState('')
  const ctxRef = useRef('')
  if (!learn.on) return null
  const openIt = (e) => {
    e.stopPropagation()
    const blk = e.currentTarget.closest('p, li, td, blockquote, h1, h2, h3, h4')
    ctxRef.current = blk ? blk.textContent.slice(0, 1500) : ''
    card.toggle()
    if (st === null || (st && st.error)) {
      setSt('busy')
      fetch('/cc/learn', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ term, context: ctxRef.current }) })
        .then(r => r.json()).then(d => setSt(d.ok ? d : { error: d.error || 'no lesson' })).catch(() => setSt({ error: 'the bridge did not answer' }))
    }
  }
  const save = () => fetch('/cc/learn/save', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ term, question: st.question, answer: st.answer + (st.example ? ' Example: ' + st.example : ''), thread: learn.thread || '' }) })
    .then(r => r.json()).then(d => { setSaved(d.ok ? 'saved' : (d.error || 'not saved')); if (d.ok) ccEmit('cc-deck-changed') }).catch(() => setSaved('not saved'))
  const line = { display: 'block', fontSize: '13px', color: C.ink, marginBottom: '6px' }
  return (
    <span style={{ position: 'relative', display: 'inline' }}>
      <a data-nopick="1" onClick={openIt} aria-label={'a mini lesson on ' + term}
        style={{ ...mono, fontSize: '9.5px', letterSpacing: '0.06em', marginLeft: '3px', padding: '0 4px', borderRadius: '6px', cursor: 'pointer', verticalAlign: 'super',
                 border: `1px solid ${card.open ? C.gold : C.line}`, color: C.gold }}>learn</a>
      {card.open && (
        <InfoCard boxRef={card.boxRef}>
          <span style={{ ...line, fontWeight: 600 }}>{term}</span>
          {st === 'busy' && <span style={{ ...line, color: C.dim }}>making the lesson...</span>}
          {st && st.error && <span style={{ ...line, color: C.dim }}>{st.error}</span>}
          {st && st.question && <>
            <span style={line}>{st.question}</span>
            {!shown ? (
              <span style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                <input value={guess} onChange={e => setGuess(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') setShown(true) }} placeholder="your guess"
                  style={{ flex: 1, minWidth: 0, backgroundColor: C.brain, color: C.ink, border: `1px solid ${C.line}`, borderRadius: '6px', padding: '3px 7px', fontSize: '12px', outline: 'none', fontFamily: 'inherit' }} />
                <CardDoor accent onClick={() => setShown(true)} title="show the answer">reveal</CardDoor>
              </span>
            ) : <>
              {guess.trim() && <span style={{ ...line, color: C.dim }}>you guessed: {guess}</span>}
              <span style={{ ...line, borderLeft: `2px solid ${C.gold}`, paddingLeft: '8px' }}>{st.answer}</span>
              {st.example && <span style={{ ...line, ...mono, fontSize: '11.5px', color: C.dim }}>{st.example}</span>}
              <span style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                {saved ? <span style={{ ...mono, fontSize: '11px', color: C.dim }}>{saved}</span>
                  : <CardDoor accent onClick={save} title="append this card to learning/deck.tsv in the world folder">save to deck</CardDoor>}
                <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-send-text', `Teach me "${term}" properly, from what this conversation already says.`) }} title="ask in this thread">go deeper</CardDoor>
              </span>
            </>}
          </>}
        </InfoCard>
      )}
    </span>
  )
}
// The recall chip (tool line): the deck's due cards, one at a time, guess, reveal, then got it or again.
function Recall() {
  const [due, setDue] = useState(null)
  const [open, setOpen] = useState(false)
  const [shown, setShown] = useState(false)
  const load = () => fetch('/cc/learn/due', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => setDue(d)).catch(() => {})
  useEffect(() => { load(); const f = () => load(); window.addEventListener('cc-deck-changed', f); return () => window.removeEventListener('cc-deck-changed', f) }, [])
  if (!due || !due.total) return null
  const c = (due.due || [])[0]
  const answer = (ok) => fetch('/cc/learn/review', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ term: c.term, ok }) })
    .then(() => { setShown(false); setDue(d => ({ ...d, due: d.due.slice(1) })) }).catch(() => {})
  return (
    <span style={{ position: 'relative', display: 'inline-flex' }}>
      <Chip on={open} onClick={() => setOpen(o => !o)} title="cards from learning/deck.tsv due today (again after 1, 3, 7, 21 days)">recall {(due.due || []).length}</Chip>
      {open && (
        <span data-nopick="1" style={{ position: 'absolute', left: 0, top: '1.9em', zIndex: 50, width: 'min(380px, 80vw)', backgroundColor: C.card, border: `1px solid ${C.gold}`, borderRadius: '10px', padding: '10px 12px', boxShadow: '0 8px 28px rgba(0,0,0,0.55)', fontSize: '13px', lineHeight: 1.5 }}>
          {!c ? <span style={{ color: C.dim }}>Nothing due. {due.total} card{due.total === 1 ? '' : 's'} in the deck.</span> : <>
            <span style={{ display: 'block', fontWeight: 600, color: C.ink }}>{c.term}</span>
            <span style={{ display: 'block', color: C.ink, margin: '4px 0 8px' }}>{c.question}</span>
            {!shown ? <CardDoor accent onClick={() => setShown(true)} title="guess first, then show the answer">reveal</CardDoor> : <>
              <span style={{ display: 'block', color: C.ink, borderLeft: `2px solid ${C.gold}`, paddingLeft: '8px', marginBottom: '8px' }}>{c.answer}</span>
              <span style={{ display: 'flex', gap: '6px' }}>
                <CardDoor accent onClick={() => answer(true)} title="next time further out">got it</CardDoor>
                <CardDoor onClick={() => answer(false)} title="back to tomorrow">again</CardDoor>
              </span>
            </>}
          </>}
        </span>
      )}
    </span>
  )
}
function InlineCode({ node, children, ...props }) {
  const [done, setDone] = useState(false)
  const txt = (Array.isArray(children) ? children.join('') : String(children == null ? '' : children))
  return <><code {...props} data-nopick="1" aria-label={done ? 'copied' : 'press to copy'}
    onClick={(e) => { e.stopPropagation(); copyText(txt); setDone(true); setTimeout(() => setDone(false), 1200) }}
    style={{ ...mono, fontSize: '0.88em', backgroundColor: C.codeBg, color: done ? C.gold : C.codeFg, padding: '1px 5px', borderRadius: '4px', cursor: 'copy' }}>{children}</code>
    {txt.length >= 2 && txt.length <= 80 && !txt.includes('\n') && !props.className && <LearnDoor term={txt} />}
    {inlineRuns(txt) && <RunInTerm text={txt} small style={{ marginLeft: '6px' }} />}</>
}
// A path on the box in a message is a link (2026-10-09): click opens the Files pane (images shown
// there inline), hover on an image shows it small beside the link.
// Since 2026-10-13 (hbar: "clickable parts with info cards appearing that you could go deeper and get the
// agents sent off, or even see the visual"): a click opens a small card instead, with a preview and four
// doors: open beside, full screen, ask about it here, send an agent on it (a thread of its own).
function openPath(p) { window.dispatchEvent(new CustomEvent('cc-open-path', { detail: p })) }
// a markdown file opens as a pop-up card with its text rendered (MdPopup, 2026-10-14), never through Files
function openMd(p) { window.dispatchEvent(new CustomEvent('cc-open-md', { detail: p })) }
const ccEmit = (name, detail) => window.dispatchEvent(new CustomEvent(name, { detail }))
const fullRoute = (route) => route + (route.includes('?') ? '&' : '?') + 'full=1'
const TEXTISH = /\.(md|txt|tsv|csv|json|py|js|sh|yaml|yml|toml|log)$/i
let cardSeq = 0
function useCard() {
  const [open, setOpen] = useState(false)
  const idRef = useRef(null)
  if (idRef.current === null) idRef.current = ++cardSeq
  const boxRef = useRef(null)
  useEffect(() => {
    if (!open) return
    const other = (e) => { if (e.detail !== idRef.current) setOpen(false) }
    const away = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('cc-card-open', other); document.addEventListener('mousedown', away); document.addEventListener('keydown', esc)
    return () => { window.removeEventListener('cc-card-open', other); document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc) }
  }, [open])
  const toggle = () => setOpen(o => { if (!o) ccEmit('cc-card-open', idRef.current); return !o })
  return { open, setOpen, toggle, boxRef }
}
function CardDoor({ onClick, children, title, accent }) {
  return <a onClick={(e) => { e.stopPropagation(); onClick() }} title={title}
    style={{ ...mono, fontSize: '11px', padding: '3px 9px', borderRadius: '12px', cursor: 'pointer', whiteSpace: 'nowrap',
             border: `1px solid ${accent ? C.gold : C.line}`, color: accent ? C.gold : C.dim }}>{children}</a>
}
// copy (2026-10-14, hbar: "would be nice if there was 'copy' button too"): the exact text, then "copied" for a beat.
function CopyDoor({ text }) {
  const [done, setDone] = useState(false)
  return <CardDoor onClick={() => { copyText(text); setDone(true); setTimeout(() => setDone(false), 1200) }} title="Copy the exact text">{done ? 'copied' : 'copy'}</CardDoor>
}
// In flow, under the line it belongs to (MEMBERS-13, 2026-11-23, hbar's screenshot: a card floating over a
// report covered the text and file links beside it). It opens on a press only and pushes what follows down;
// it never lies over another word or link. No hover note anywhere in message text (no `title` on the doors).
function InfoCard({ children, boxRef }) {
  return (
    <span ref={boxRef} data-nopick="1" data-infocard="1" onClick={(e) => e.stopPropagation()}
      style={{ position: 'static', display: 'block', width: 'min(420px, 100%)', boxSizing: 'border-box', margin: '6px 0 8px 0', backgroundColor: C.card,
               border: `1px solid ${C.gold}`, borderRadius: '10px', padding: '10px 12px', lineHeight: 1.5, whiteSpace: 'normal', fontWeight: 400 }}>
      {children}
    </span>
  )
}
function PathLink({ path, children, style, copy }) {
  const [peek, setPeek] = useState(null)
  const card = useCard()
  const img = isImagePath(path)
  const name = String(path).split('/').filter(Boolean).pop() || path
  useEffect(() => {
    if (!card.open || peek !== null || img || !TEXTISH.test(path)) return
    fetch(rawUrl(path), { cache: 'no-store' }).then(r => (r.ok ? r.text() : '')).then(t => setPeek((t || '').slice(0, 900))).catch(() => setPeek(''))
  }, [card.open])
  const route = '/files?path=' + encodeURIComponent(path)
  return (
    <span style={{ display: 'inline' }}>
      <a onClick={(e) => { e.stopPropagation(); if (isMdPath(path)) { card.setOpen(false); openMd(path) } else card.toggle() }} aria-label={isMdPath(path) ? `${path}: press to read it in a card` : `${path}: press for a card with open, full screen, ask, agent`} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'none', overflowWrap: 'anywhere', border: `1px solid ${card.open ? C.gold : C.line}`, backgroundColor: C.card, borderRadius: '5px', padding: '0 4px', ...(style || {}) }}>{children || path}</a>
      {card.open && (
        <InfoCard boxRef={card.boxRef}>
          <span style={{ display: 'block', color: C.ink, fontWeight: 600, fontSize: '13px', overflowWrap: 'anywhere' }}>{name}</span>
          <span style={{ display: 'block', ...mono, color: C.faint, fontSize: '10.5px', overflowWrap: 'anywhere', marginBottom: '6px' }}>{path}</span>
          {img && <img src={rawUrl(path)} alt="" style={{ display: 'block', maxWidth: '100%', maxHeight: '180px', objectFit: 'contain', borderRadius: '6px', marginBottom: '6px' }} />}
          {peek ? <span style={{ display: 'block', ...mono, fontSize: '11px', color: C.dim, whiteSpace: 'pre-wrap', maxHeight: '140px', overflow: 'hidden', borderLeft: `2px solid ${C.line}`, paddingLeft: '8px', marginBottom: '8px' }}>{peek}</span> : null}
          <span style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            <CardDoor accent onClick={() => { card.setOpen(false); openPath(path) }} title="Open it in the pane beside the chat">open beside</CardDoor>
            <CopyDoor text={copy || path} />
            <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-open-route', { route: fullRoute(route), title: 'Files' }) }} title="Open it full screen; Escape returns">full screen</CardDoor>
            <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-send-text', `Tell me about ${path}: what it is, its state, and the next step.`) }} title="Ask about it in this thread">ask about it</CardDoor>
            <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-agent', { label: 'on ' + name, send: `Take this on: ${path}. Read it, say its state, and do the next step it names if it is small and yours to do. Bring the repository up to date with safe-pull first, commit by exact path, never push, never touch another thread's work. If you need my decision, end with a <choices> block.` }) }} title="Start a thread of its own on this">send an agent ↗</CardDoor>
          </span>
        </InfoCard>
      )}
    </span>
  )
}
// A commit hash in a message is a chip (2026-10-23, hbar: "I can click on it and a small card will appear
// that quickly describes what it is ... a good safety security feature practice too"): GET /cc/commit looks
// it up across the world's repositories; the card says what it changed, where, and whether origin has it.
const SHA_INLINE = /^[0-9a-f]{7,12}$/
const looksLikeSha = (s) => SHA_INLINE.test(s) && /[0-9]/.test(s) && /[a-f]/.test(s)
function CommitLink({ sha }) {
  const card = useCard()
  const [info, setInfo] = useState(null)
  useEffect(() => {
    if (!card.open || info) return
    fetch('/cc/commit?sha=' + encodeURIComponent(sha), { cache: 'no-store' }).then(r => r.json()).then(setInfo).catch(() => setInfo({ ok: false, error: 'the bridge did not answer' }))
  }, [card.open])
  const repoName = info && info.repo ? info.repo.split('/repos/').pop().replace(/^.*\/world$/, 'world') : ''
  return (
    <span style={{ position: 'relative', display: 'inline' }}>
      <a data-nopick="1" onClick={(e) => { e.stopPropagation(); card.toggle() }} aria-label={`commit ${sha}: press for what it is`}
        style={{ ...mono, fontSize: '0.88em', color: C.gold, cursor: 'pointer', backgroundColor: C.codeBg, border: `1px solid ${card.open ? C.gold : C.line}`, borderRadius: '4px', padding: '0 5px' }}>{sha}</a>
      {card.open && (
        <InfoCard boxRef={card.boxRef}>
          {!info ? <span style={{ ...mono, fontSize: '11px', color: C.faint }}>looking it up...</span>
            : !info.ok ? <span style={{ ...mono, fontSize: '11px', color: C.dim }}>{info.error}</span>
            : <>
              <span style={{ display: 'block', color: C.ink, fontWeight: 600, fontSize: '13px', overflowWrap: 'anywhere' }}>{info.subject}</span>
              <span style={{ display: 'block', ...mono, color: C.faint, fontSize: '10.5px', margin: '2px 0 6px 0', overflowWrap: 'anywhere' }}>
                {repoName} · {info.short} · {(info.date || '').slice(0, 16).replace('T', ' ')} · {info.author}
              </span>
              <span style={{ display: 'inline-block', ...mono, fontSize: '10.5px', padding: '0 6px', borderRadius: '8px', marginBottom: '6px',
                             border: `1px solid ${info.pushed ? C.line : C.gold}`, color: info.pushed ? C.dim : C.gold }}>
                {info.pushed ? 'on origin' : 'not pushed'}{info.branches && info.branches.length ? ' · ' + info.branches.join(', ') : ''}
              </span>
              <span style={{ display: 'block', ...mono, fontSize: '11px', color: C.dim, borderLeft: `2px solid ${C.line}`, paddingLeft: '8px', marginBottom: '8px' }}>
                {(info.files || []).map(f => <span key={f.path} style={{ display: 'block', overflowWrap: 'anywhere' }}>{f.path} <span style={{ color: C.faint }}>+{f.add} -{f.del}</span></span>)}
                {info.files_total > (info.files || []).length ? <span style={{ display: 'block', color: C.faint }}>and {info.files_total - info.files.length} more</span> : null}
              </span>
            </>}
          <span style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            <CopyDoor text={info && info.sha ? info.sha : sha} />
            <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-send-text', `Tell me about commit ${sha}: what it changes, why, whether it is safe, and whether it is pushed.`) }} title="Ask about it in this thread">ask about it</CardDoor>
          </span>
        </InfoCard>
      )}
    </span>
  )
}
// Inline card replies (2026-10-15, hbar: "say I press go deeper, it responds right there IN THE CARD").
// POST /cc/brief: two to four sentences from the reasoner outside any thread; nothing is posted unless
// the person presses "post to thread".
function msgContext(el) {
  const md = el && el.closest ? el.closest('.cc-md') : null
  return md ? md.textContent.slice(0, 4000) : ''
}
function useBrief() {
  const [st, setSt] = useState({})   // kind -> 'busy' | { text } | { error }
  const ask = (kind, phrase, context) => {
    if (st[kind] && st[kind] !== 'busy' && !st[kind].error) return
    setSt(s => ({ ...s, [kind]: 'busy' }))
    fetch('/cc/brief', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind, phrase, context }) })
      .then(r => r.json()).then(d => setSt(s => ({ ...s, [kind]: d.ok ? { text: d.text } : { error: d.error || 'no answer' } })))
      .catch(() => setSt(s => ({ ...s, [kind]: { error: 'the bridge did not answer' } })))
  }
  return { st, ask }
}
function BriefBody({ st, post }) {
  const kinds = Object.keys(st)
  if (!kinds.length) return null
  return (
    <span style={{ display: 'block', marginTop: '8px' }}>
      {kinds.map(k => {
        const v = st[k]
        const head = k === 'deeper' ? 'deeper' : 'needed from you'
        return (
          <span key={k} style={{ display: 'block', borderLeft: `2px solid ${C.line}`, paddingLeft: '8px', marginBottom: '6px' }}>
            <span style={{ display: 'block', ...mono, fontSize: '9.5px', letterSpacing: '0.08em', textTransform: 'uppercase', color: C.faint }}>{head}</span>
            {v === 'busy' ? <span style={{ fontSize: '12.5px', color: C.faint }}>thinking...</span>
              : v.error ? <span style={{ fontSize: '12.5px', color: C.red || C.dim }}>{v.error}</span>
              : <span style={{ display: 'block', fontSize: '12.5px', color: C.ink }}>{v.text}
                  <a data-nopick="1" onClick={(e) => { e.stopPropagation(); post(k, v.text) }} title="Ask this in the thread so it stays in the conversation"
                    style={{ ...mono, display: 'block', marginTop: '3px', fontSize: '10px', color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>post to thread</a></span>}
          </span>
        )
      })}
    </span>
  )
}
// Press to talk (PRESS-TALK-1, 2026-12-03, hbar: "I just press and then talk about it"): one press on a door puts
// About this: "<it>" in the composer and listens (the page's cc-about handler); the door then shows a small chevron
// that opens its old card, and a quoted command phrase also offers "send as is". Pressing another door disarms it.
let aboutSeq = 0
function useAbout() {
  const [armed, setArmed] = useState(false)
  const idRef = useRef(null)
  if (idRef.current === null) idRef.current = ++aboutSeq
  useEffect(() => {
    const other = (e) => { if (!e.detail || e.detail.id !== idRef.current) setArmed(false) }
    window.addEventListener('cc-about', other)
    return () => window.removeEventListener('cc-about', other)
  }, [])
  const talk = (quote) => { setArmed(true); ccEmit('cc-about', { id: idRef.current, quote }) }
  return { armed, talk, setArmed }
}
function Chevron({ open, onClick, label }) {
  return <a data-nopick="1" data-pressui="1" role="button" onMouseDown={(e) => e.stopPropagation()} onClick={(e) => { e.stopPropagation(); onClick() }} aria-label={label} aria-expanded={!!open}
    style={{ display: 'inline-block', minWidth: '20px', textAlign: 'center', margin: '0 1px 0 3px', padding: '0 3px', borderRadius: '6px', cursor: 'pointer', ...mono, fontSize: '11px', lineHeight: '18px',
             color: open ? C.gold : C.dim, border: `1px solid ${open ? C.gold : C.line}`, verticalAlign: 'baseline' }}>{open ? '\u2303' : '\u2304'}</a>
}
function SendAsIs({ text }) {
  return <a data-nopick="1" data-pressui="1" role="button" onClick={(e) => { e.stopPropagation(); ccEmit('cc-send-as-is', text) }} aria-label={`send "${text}" as is`}
    style={{ display: 'inline-block', margin: '0 2px 0 4px', padding: '0 8px', borderRadius: '10px', cursor: 'pointer', ...mono, fontSize: '11px', lineHeight: '18px', color: '#141210', backgroundColor: C.gold, border: `1px solid ${C.gold}`, whiteSpace: 'nowrap', verticalAlign: 'baseline' }}>send as is</a>
}
// A highlighted phrase (bold in an answer) is a door too (2026-10-13): go deeper here, or send an agent.
// Since PRESS-TALK-1 its press talks about it (About this, listening); the chevron after it opens this card.
function Highlight({ children, node }) {
  const card = useCard()
  const brief = useBrief()
  const about = useAbout()
  const ctxRef = useRef('')
  const synRef = useRef('')
  const txt = hastText(node).trim()
  if (!txt || txt.length > 160) return <strong>{children}</strong>
  const post = (k) => { card.setOpen(false); ccEmit('cc-send-text', k === 'deeper' ? `Go deeper on "${txt}": the evidence, the state, and the next step.` : `What exactly do you need from me on "${txt}"? Give me the choices.`) }
  return (
    <span style={{ position: 'relative', display: 'inline' }}>
      <strong data-press="1" onClick={(e) => { e.stopPropagation(); ctxRef.current = msgContext(e.currentTarget); const blk = e.currentTarget.closest && e.currentTarget.closest('p, li, td, blockquote'); synRef.current = synopsis(blk ? blk.textContent : '', txt); card.setOpen(false); about.talk(txt) }} aria-label={txt + ': press to talk about it'}
        style={{ cursor: 'pointer', borderBottom: `1px dotted ${card.open || about.armed ? C.gold : C.faint}`, color: card.open || about.armed ? C.gold : undefined }}>{children}</strong>
      {about.armed && isCommand(txt) && <SendAsIs text={unquote(txt)} />}
      {(about.armed || card.open) && <Chevron open={card.open} onClick={card.toggle} label={card.open ? 'close the card' : 'the card: go deeper, copy, what do you need from me, send an agent'} />}
      {txt.length <= 80 && <LearnDoor term={txt} />}
      {card.open && (
        <InfoCard boxRef={card.boxRef}>
          <span style={{ display: 'block', color: C.ink, fontWeight: 600, fontSize: '13px', marginBottom: synRef.current ? '4px' : '8px' }}>{txt}</span>
          {synRef.current && <span style={{ display: 'block', color: C.dim, fontSize: '12.5px', lineHeight: 1.45, marginBottom: '8px', maxWidth: '360px' }}>{synRef.current}</span>}
          <span style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            <CardDoor accent onClick={() => brief.ask('deeper', txt, ctxRef.current)} title="A short answer here, in the card">go deeper</CardDoor>
            <CopyDoor text={txt} />
            <CardDoor onClick={() => brief.ask('need', txt, ctxRef.current)} title="What it needs from you, here in the card">what do you need from me</CardDoor>
            <CardDoor onClick={() => { card.setOpen(false); ccEmit('cc-agent', { label: txt.slice(0, 60), send: `Take this on: "${txt}" (from my central thread). Find where it lives in the world (ops/, the idea register, NOW.md), say its state, and do the next step if it is small and yours to do. Bring the repository up to date with safe-pull first, commit by exact path, never push, never touch another thread's work. If you need my decision, end with a <choices> block.` }) }} title="Start a thread of its own on this">send an agent ↗</CardDoor>
          </span>
          <BriefBody st={brief.st} post={post} />
        </InfoCard>
      )}
    </span>
  )
}
// An actionable phrase ("not pushed", "owed by hbar", ...; remarkActions, 2026-10-15): a quiet shade; the
// card offers "do it (send agent)" with the sentence it sits in, or a short answer in the card.
function ActPhrase({ children }) {
  const card = useCard()
  const brief = useBrief()
  const about = useAbout()
  const ref = useRef({ ctx: '', sentence: '' })
  const phrase = React.Children.toArray(children).join('')
  const post = (k) => { card.setOpen(false); ccEmit('cc-send-text', `"${ref.current.sentence}": ${k === 'deeper' ? 'go deeper, the evidence, the state, and the next step.' : 'what exactly do you need from me? Give me the choices.'}`) }
  return (
    <span style={{ position: 'relative', display: 'inline' }}>
      <span data-nopick="1" onClick={(e) => {
          e.stopPropagation()
          const blk = e.currentTarget.closest('p, li, td, blockquote, h1, h2, h3, h4')
          ref.current = { ctx: msgContext(e.currentTarget), sentence: sentenceAround(blk ? blk.textContent : phrase, phrase) }
          card.setOpen(false); about.talk(ref.current.sentence || phrase)
        }}
        aria-label={phrase + ': press to talk about it'}
        style={{ cursor: 'pointer', backgroundColor: card.open || about.armed ? 'rgba(212,175,55,0.22)' : 'rgba(212,175,55,0.10)', borderBottom: `1px solid ${card.open || about.armed ? C.gold : C.line}`, borderRadius: '3px', padding: '0 2px' }}>{children}</span>
      {(about.armed || card.open) && <Chevron open={card.open} onClick={card.toggle} label={card.open ? 'close the card' : 'the card: do it (send agent), go deeper, what do you need from me, copy'} />}
      {card.open && (
        <InfoCard boxRef={card.boxRef}>
          <span style={{ display: 'block', color: C.ink, fontSize: '13px', marginBottom: '8px' }}>{ref.current.sentence}</span>
          <span style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            <CardDoor accent onClick={() => { card.setOpen(false); ccEmit('cc-agent', { label: phrase + ': ' + ref.current.sentence.slice(0, 40), send: `Do this: "${ref.current.sentence}" (from my central thread). Find the repository or file it names, check its state first, and do it if it is yours to do. Pushes, deploys, sudo and paid calls still go through my card or my word. Bring the repository up to date with safe-pull first, commit by exact path, never touch another thread's work. If you need my decision, end with a <choices> block.` }) }} title="Start an agent on this sentence">do it (send agent) ↗</CardDoor>
            <CardDoor onClick={() => brief.ask('deeper', ref.current.sentence, ref.current.ctx)} title="A short answer here, in the card">go deeper</CardDoor>
            <CardDoor onClick={() => brief.ask('need', ref.current.sentence, ref.current.ctx)} title="What it needs from you, here in the card">what do you need from me</CardDoor>
            <CopyDoor text={ref.current.sentence} />
          </span>
          <BriefBody st={brief.st} post={post} />
        </InfoCard>
      )}
    </span>
  )
}
// The tool line (2026-10-13, hbar: "a small line where tools are represented, and those tools can in real
// time change the brain's look, not via GitHub pushes; and a circular colour wheel so the person can tweak
// the look of different conversations live"). One slim strip above the conversation, folded to one line.
// The look belongs to the thread and is kept on the box (/cc/threads/update, field `style`), so another
// device opens the same thread in the same colours. Nothing here needs a push or a rebuild.
// SKINS and FONT_SHAPES live in lib/skin.js (SKIN-2): the same lists every page follows.
const TINTS = [0, 6, 12, 20]
function hslHex(h, s, l) {
  s /= 100; l /= 100
  const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l)
  const f = n => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)))).toString(16).padStart(2, '0')
  return '#' + f(0) + f(8) + f(4)
}
// Drawn here, never the browser's colour input: hue round the circle, saturation from the centre out.
function ColourWheel({ value, onPick, size = 56 }) {
  const ref = useRef(null)
  const pickAt = (e) => {
    const r = ref.current.getBoundingClientRect()
    const x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 2
    const hue = (Math.atan2(y, x) * 180 / Math.PI + 450) % 360
    const sat = Math.min(1, Math.hypot(x, y) / (r.width / 2))
    onPick(hslHex(hue, Math.round(sat * 85), 58))
  }
  return (
    <span ref={ref} title="accent of this conversation: hue round the circle, strength from the centre out"
      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); pickAt(e) }}
      onPointerMove={(e) => { if (e.buttons) pickAt(e) }}
      style={{ width: size + 'px', height: size + 'px', borderRadius: '50%', flex: '0 0 auto', cursor: 'crosshair', touchAction: 'none', display: 'inline-block',
               border: `2px solid ${value || C.line}`, background: 'radial-gradient(circle, #9a9a9a 0%, rgba(154,154,154,0) 70%), conic-gradient(from 0deg, hsl(0,85%,58%), hsl(60,85%,58%), hsl(120,85%,58%), hsl(180,85%,58%), hsl(240,85%,58%), hsl(300,85%,58%), hsl(360,85%,58%))' }} />
  )
}
function Chip({ on, onClick, title, children }) {
  return <a onClick={onClick} title={title}
    style={{ ...mono, fontSize: '11px', padding: '2px 8px', borderRadius: '11px', cursor: 'pointer', whiteSpace: 'nowrap',
             border: `1px solid ${on ? C.gold : C.line}`, color: on ? C.gold : C.dim, backgroundColor: on ? C.card : 'transparent' }}>{children}</a>
}
// The seat (2026-10-15): who answers this thread. Claude (the default, gated by cards on this box) or
// Codex, which runs read-only. The Codex door beside it: its status in words (never the CLI's own
// output) and "Sign in with ChatGPT", which opens the terminal panel into OpenAI's own device-code flow.
const CODEX_LOGIN = { route: '/claude/?arg=codex-login', title: 'Sign in with ChatGPT' }
// Whether the page offers "Sign in with ChatGPT": installed and not signed in. Signed in, a new
// device login would drop the working one; not installed, the panel could only say so (2026-11-08).
const codexCanSignIn = (cx) => !!(cx && cx.installed && !cx.signedIn)
// Not installed (2026-11-08, Elena): the member cannot fix it, so the page says who can and names the
// owner's one command (the bridge's codex.install, cc_codex.install_command), never a line for the member.
// ASK-OPERATOR-1 (2026-12-22): who installs it is a press now (components/AskOperator.js, kind codex-install); the
// owner's command travels inside the ask, so the member is never handed a line they cannot run.
const codexMissing = () => 'Sign in with ChatGPT needs Codex, which is not installed for this brain yet. There is nothing for you to type. '
  + 'When it is installed, press recheck and the button shows here.'
const CODEX_ASK = { ask: 'Ask {name} to install it', asked: 'Asked. You will see Sign in with ChatGPT here when it is installed.', owner: 'the owner of this box', sending: 'Sending' }
// The doors view (2026-11-08, hbar: "threads, with an option of view: traditional (current) or their
// respective doors depending on which activity they want to do"). Layout view "doors": an empty thread shows
// a few large doors, generated by the bridge from the persona and the installed apps (GET /cc/layout/doors,
// scripts/cc/cc_doors.py). A door puts its opening line into the input of this blank thread; it sends nothing.
function Doors({ doors, onPick }) {
  return (
    <div data-nopick="1" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '12px', margin: '6px 0 18px 0' }}>
      {doors.map(d => (
        <a key={d.id} onClick={() => onPick(d)} title={d.prompt ? `starts: ${d.prompt}` : 'a blank thread'}
          style={{ display: 'block', padding: '22px 18px', minHeight: '96px', cursor: 'pointer', border: `1px solid ${C.line}`, borderRadius: '12px', backgroundColor: C.card, color: C.ink, textDecoration: 'none' }}>
          <span style={{ display: 'block', fontSize: '19px', marginBottom: '8px' }}>{d.title}</span>
          <span style={{ display: 'block', ...mono, fontSize: '11px', color: C.faint, lineHeight: 1.5 }}>{d.line}</span>
        </a>
      ))}
    </div>
  )
}
function codexWords(cx) {
  if (!cx) return 'codex: status unknown'
  if (!cx.installed) return 'codex: not installed on this box'
  if (!cx.signedIn) return 'codex: not signed in'
  return `codex: signed in${cx.method === 'chatgpt' ? ' with ChatGPT' : cx.method === 'api-key' ? ' with an API key' : ''}`
}
// The Local seat (2026-10-26): the Codex machinery on a self-hosted model (scripts/cc/cc_local.py).
// Its chip shows once CC_LOCAL_BASE_URL is set, or while a thread sits on it; its words are
// health.local.line, read from configuration only (no live probe on the health poll).
const SEATS = ['claude', 'codex', 'local']
// SKIN-3 (2026-11-23): the skin and font chips set one of two levels, named on the line: "this thread" (kept
// with the thread, drawn only where it is open) or "default" (every thread without its own, and the pages that
// are not a thread: apps, tasks, systems, the brain's own pages). `defaults` is the console default now.
// PANES-FOCUS-1 (2026-11-27, hbar's screenshot: the strip took a third of each small pane on /systems): `small` (a pane
// in the /systems grid, not in focus) shows only the "tools" mark until pressed; that press opens it for this pane
// only and is not remembered, so the large panes and the console keep their own choice.
// IJAZ-READY-1 (2026-12-22): the three postures in a member's words. auto keeps sudo, connected-app writes and
// deletes on a card (cc_guard.ASK_DELETES); spending rests on the persona, not on the gate.
const POSTURE_PLAIN = [['cards', 'Ask me before every step'], ['auto', 'Only before sends, spending and deletes'], ['judged', 'Let a judge decide']]

function ToolLine({ look, setLook, text, density, onFont, defaults, onDefault, scope, setScope, posture, setPosture, extra, small }) {
  const [wide, setOpen] = useState(false)
  const [peek, setPeek] = useState(false)
  const open = small ? peek : wide
  useEffect(() => { try { if (localStorage.getItem('cc.toolline') === '1') setOpen(true) } catch {} }, [])
  const [wall, setWall] = useState({ image: '', veil: 60 })
  const [wallMsg, setWallMsg] = useState('')
  const pickRef = useRef(null)
  useEffect(() => { setWall(readWall()); const on = () => setWall(readWall()); window.addEventListener('bf-wall', on); return () => window.removeEventListener('bf-wall', on) }, [])
  const flip = () => (small ? setPeek(o => !o) : setOpen(o => { try { if (!o) localStorage.setItem('cc.toolline', '1'); else localStorage.removeItem('cc.toolline') } catch {}; return !o }))
  const put = (k, v) => { const n = { ...look, [k]: v }; if (v == null || v === false) delete n[k]; setLook(n) }
  const thread = scope !== 'default'
  const lbl = { ...mono, fontSize: '10px', color: C.faint, letterSpacing: '0.08em', textTransform: 'uppercase' }
  return (
    <div data-nopick="1" style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', padding: open ? '6px 8px' : '2px 8px', marginBottom: '6px',
                                  border: `1px solid ${C.line}`, borderRadius: '8px', fontSize: '11px', minHeight: '22px',
                                  // open, it wraps to several rows in a narrow pane; capped so the conversation keeps the height (2026-11-04)
                                  ...(open ? { maxHeight: 'min(150px, 28vh)', overflowY: 'auto', alignContent: 'flex-start' } : {}) }}>
      <a onClick={flip} title="the tool line: this conversation's look, live" style={{ ...lbl, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
        <span style={{ width: '10px', height: '10px', borderRadius: '50%', backgroundColor: look.accent || C.gold, display: 'inline-block' }} />
        tools {open ? '▾' : '▸'}
      </a>
      {open && <>
        <span data-skin-scope={scope} style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
          <span style={lbl}>skin + font set</span>
          <Chip on={thread} onClick={() => setScope('thread')} title="the skin and font chips change this thread only, wherever it is open">this thread</Chip>
          <Chip on={!thread} onClick={() => setScope('default')} title="the skin and font chips change the default: threads without their own choice, and apps, tasks, systems pages">default</Chip>
        </span>
        <ColourWheel value={look.accent} onPick={(hex) => put('accent', hex)} />
        <span style={{ display: 'inline-flex', flexDirection: 'column', gap: '4px' }}>
          <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
            <span style={lbl}>tint</span>
            {TINTS.map(t => <Chip key={t} on={(look.tint || 0) === t} onClick={() => put('tint', t || null)} title="how much of the accent washes the background">{t}</Chip>)}
            {look.accent && <Chip onClick={() => { const n = { ...look }; delete n.accent; delete n.tint; setLook(n) }} title="back to the skin's own accent">reset</Chip>}
          </span>
          <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
            <span style={lbl}>text</span>
            {['14px', '16px', '18px'].map(t => <Chip key={t} on={text === t} onClick={() => put('text', t)} title="text size in this conversation">{parseInt(t, 10)}</Chip>)}
            {['compact', 'comfortable'].map(d => <Chip key={d} on={density === d} onClick={() => put('density', d)} title="spacing inside messages">{d}</Chip>)}
          </span>
        </span>
        {onFont ? (
          // The font (SKIN-2, 2026-11-23, hbar: "we don't have opportunity to change the font in tools"): six
          // shapes, each chip in its own face; the whole console takes it, remembered in this browser.
          <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={lbl}>font</span>
            {FONT_SHAPES.map(f => {
              const on = thread ? look.font === f.value : defaults.font === f.value
              const title = thread ? (on ? 'back to the default font' : f.title + '; this thread only') : f.title + '; the default, for every thread without its own font and every other page'
              return (
                <a key={f.value} data-font-chip={f.value} onClick={() => (thread ? put('font', on ? null : f.value) : onFont(f.value))} title={title}
                  style={{ fontFamily: f.family, fontSize: '12px', padding: '1px 9px', borderRadius: '11px', cursor: 'pointer', whiteSpace: 'nowrap',
                           border: `1px ${!on && thread && !look.font && defaults.font === f.value ? 'dashed' : 'solid'} ${on ? C.gold : C.line}`, color: on ? C.gold : C.dim, backgroundColor: on ? C.card : 'transparent' }}>{f.label}</a>
              )
            })}
          </span>
        ) : null}
        <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={lbl}>skin</span>
          {SKINS.map(s => thread
            ? <Chip key={s} on={look.skin === s} onClick={() => put('skin', look.skin === s ? null : s)} title={look.skin === s ? 'back to the default skin' : 'this thread in the ' + s + ' skin; other threads keep theirs'}>{s}{!look.skin && defaults.skin === s ? ' ·' : ''}</Chip>
            : <Chip key={s} on={defaults.skin === s} onClick={() => onDefault(s)} title={'the default skin: every thread without its own, and apps, tasks, systems'}>{s}</Chip>)}
        </span>
        <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={lbl}>wallpaper</span>
          <input ref={pickRef} type="file" accept="image/*" style={{ display: 'none' }}
                 onChange={async (e) => { const f = e.target.files && e.target.files[0]; e.target.value = ''; setWallMsg(f ? 'reading...' : ''); setWallMsg(await setWallFromFile(f)) }} />
          <Chip on={!!wall.image} onClick={() => pickRef.current && pickRef.current.click()} title="your own picture behind the console, kept in this browser only">{wall.image ? 'change image' : 'image...'}</Chip>
          {wall.image ? <>
            {VEILS.map(v => <Chip key={v} on={wall.veil === v} onClick={() => setVeil(v)} title="how much of the skin's colour lies over the picture">veil {v}</Chip>)}
            <Chip onClick={() => { clearWall(); setWallMsg('') }} title="back to the plain skin">remove</Chip>
          </> : null}
          {wallMsg ? <span style={{ ...mono, fontSize: '10px', color: C.faint }}>{wallMsg}</span> : null}
        </span>
        {posture ? (
          <span style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
            <span style={lbl}>posture</span>
            {POSTURE_PLAIN.map(([p, words]) => <Chip key={p} on={posture === p} onClick={() => setPosture(p)} title={`${words} (${p}; every conversation, from the next turn)`}>{p}</Chip>)}
          </span>
        ) : null}
      </>}
      {small && !open ? null : extra}
    </div>
  )
}

// The visual a message opened (2026-10-13, hbar: "in each message I should be able to see the visual,
// open close it; now I closed it and lost it"). The route rides with the message and stays in history.
const PANE_MARK = /\n*<!--pane:(\S+?)-->\s*$/
function splitPane(text) {
  const m = PANE_MARK.exec(text || '')
  if (!m) return { body: text, route: null }
  return { body: text.slice(0, m.index), route: safePaneRoute(m[1]) }
}
// audit 2026-11-13 (cc-reply-pane-marker-unvalidated-iframe-src): a pane is only ever a path on this console.
function safePaneRoute(r) {
  const s = String(r || '')
  return /^\/(?![\/\\])[^\s<>"']*$/.test(s) ? s : null
}
function VisualChip({ route }) {
  if (!route) return null
  let label = route.split('?')[0].replace(/^\//, '') || 'pane'
  const q = route.indexOf('path=')
  if (q >= 0) { try { label = decodeURIComponent(route.slice(q + 5).split('&')[0]).split('/').filter(Boolean).pop() || label } catch {} }
  const title = route.startsWith('/files') ? 'Files' : label
  return (
    <div data-nopick="1" style={{ display: 'flex', alignItems: 'center', gap: '6px', marginTop: '8px', flexWrap: 'wrap' }}>
      <span style={{ ...mono, fontSize: '11px', color: C.faint }}>visual</span>
      <CardDoor accent onClick={() => ccEmit('cc-open-route', { route, title })} title={'Open ' + route + ' beside the chat'}>{label} ▸ open</CardDoor>
      <CardDoor onClick={() => ccEmit('cc-open-route', { route: fullRoute(route), title })} title="Full screen; Escape returns">full screen</CardDoor>
    </div>
  )
}
// Plain text (the person's own messages) with its paths made into links.
function LinkedText({ text }) {
  const att = useMemo(() => splitAttached(text), [text])
  const parts = useMemo(() => splitPaths(att.text), [att.text])
  const body = parts.length === 1 && parts[0].t === 'text' ? att.text
    : parts.map((p, i) => (p.t === 'path' ? <PathLink key={i} path={p.v} /> : <React.Fragment key={i}>{p.v}</React.Fragment>))
  if (!att.files.length) return <>{body}</>
  return <>{body}<span style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: att.text ? '8px' : 0, whiteSpace: 'normal' }}>{att.files.map(f => <AttachChip key={f} path={f} />)}</span></>
}
// An attachment of a sent message (2026-10-14, hbar: "a dropped screenshot can't be seen again"): a chip
// with a thumbnail for images; a click opens it again, an image full size in the pane beside, a .md as
// the pop-up card, anything else in the Files pane.
function AttachChip({ path }) {
  const name = String(path).split('/').filter(Boolean).pop() || path
  const img = isImagePath(path)
  const open = (e) => { e.stopPropagation(); if (isMdPath(path)) openMd(path); else openPath(path) }
  return (
    <a onClick={open} data-nopick="1" title={`${path} (click: open it again)`}
      style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', maxWidth: '100%', padding: img ? '3px 8px 3px 3px' : '3px 8px', borderRadius: '8px', cursor: 'pointer',
               border: `1px solid ${C.line}`, backgroundColor: C.card, color: C.gold, ...mono, fontSize: '11px', textDecoration: 'none' }}>
      {img && <img src={rawUrl(path)} alt="" loading="lazy" style={{ width: '40px', height: '40px', objectFit: 'cover', borderRadius: '5px', backgroundColor: '#000', flexShrink: 0 }} />}
      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{name}</span>
    </a>
  )
}
// A thumbnail for a file chosen in the composer (images only), made from the file itself, freed on removal.
function ChipThumb({ file }) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    if (!file || !/^image\//.test(file.type || '')) return undefined
    const u = URL.createObjectURL(file); setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [file])
  if (!url) return null
  return <img src={url} alt="" style={{ width: '28px', height: '28px', objectFit: 'cover', borderRadius: '4px', verticalAlign: 'middle', marginRight: '6px', backgroundColor: '#000' }} />
}
// Selection snapped to the whole paragraph (2026-10-09). The renderer's `components` used to be
// written inline in Md: new function identities on every render, so React unmounted and rebuilt
// every <p>, <code>, <li> of every message on each render (the 2.5 s state poll, the pick popup's
// own setState, a stream chunk). The DOM nodes holding the selection's ends were destroyed and the
// browser moved the ends up to the parent, which selects the paragraph or several blocks above.
// Now the components are built once per `base` (useMemo) and Md is memoised on its text, so a
// message's DOM is reused in place and a dragged selection stays exactly as dragged.
// the language a fenced block names (```bash -> 'bash'), from the <code> inside the <pre>; '' when none
function codeLang(node) {
  const c = node && Array.isArray(node.children) ? node.children.find(k => k && k.tagName === 'code') : null
  const cls = c && c.properties && c.properties.className
  const l = (Array.isArray(cls) ? cls : [cls]).map(x => String(x || '')).find(x => x.startsWith('language-'))
  return l ? l.slice(9) : ''
}
function mdComponents(marks) {
  // the folder a bare name belongs to: the nearest one named before it in the message (LINK-FIX-1)
  const baseOf = (node) => baseAt(marks, node && node.position && node.position.start ? node.position.start.offset : undefined)
  return {
    a: ({ node, ...props }) => {
      const base = baseOf(node)
      // a path on the box (found in the text by remarkPathLinks, or written as a markdown link to a file)
      // opens in the Files pane; a web address opens in a new tab
      const cc = props['data-ccpath']
      const fp = cc || hrefToPath(props.href) || rawHrefToMdPath(props.href)
      if (fp) {
        const target = fp.startsWith('/') ? fp : (base && !fp.includes('/') ? `${base}/${fp}` : fp)
        return <PathLink path={target}>{props.children}</PathLink>
      }
      return <a {...props} target="_blank" rel="noreferrer" style={{ color: C.gold }} />
    },
    // Spacing comes from CSS variables set on the conversation (density: compact | comfortable), so
    // changing it does not rebuild any message. `.cc-md li > p` carries no margin (see the style tag).
    strong: ({ node, ...props }) => <Highlight node={node}>{props.children}</Highlight>,
    p: ({ node, ...props }) => <p {...props} style={{ margin: '0 0 var(--cc-gap, 6px) 0' }} />,
    ul: ({ node, ...props }) => <ul {...props} style={{ margin: '0 0 var(--cc-gap, 6px) 0', paddingLeft: '18px' }} />,
    ol: ({ node, ...props }) => <ol {...props} style={{ margin: '0 0 var(--cc-gap, 6px) 0', paddingLeft: '18px' }} />,
    li: ({ node, ...props }) => <li {...props} style={{ margin: 'var(--cc-li, 2px) 0' }} />,
    h1: ({ node, ...props }) => <h1 {...props} style={{ fontSize: '1.2em', fontWeight: 600, margin: '8px 0 4px 0', lineHeight: 1.3 }} />,
    h2: ({ node, ...props }) => <h2 {...props} style={{ fontSize: '1.13em', fontWeight: 600, margin: '8px 0 4px 0', lineHeight: 1.3 }} />,
    h3: ({ node, ...props }) => <h3 {...props} style={{ fontSize: '1.06em', fontWeight: 600, margin: '6px 0 3px 0', lineHeight: 1.3 }} />,
    h4: ({ node, ...props }) => <h4 {...props} style={{ fontSize: '1em', fontWeight: 600, margin: '6px 0 3px 0', lineHeight: 1.3 }} />,
    blockquote: ({ node, ...props }) => <blockquote {...props} style={{ margin: '4px 0 var(--cc-gap, 6px) 0', padding: '0 0 0 10px', borderLeft: `2px solid ${C.line}`, color: C.dim }} />,
    // react-markdown 9 no longer passes `inline`; a code block arrives wrapped in <pre>,
    // so the block look lives on pre and every <code> stays inline (observed 2026-09-20:
    // inline code rendered as full-width boxes and broke sentences apart).
    // every code block carries its own copy button (2026-09-29: "we need things to have a copyable button")
    // TERM-PANE-1 (2026-12-22): a shell line also carries "run in terminal" beside copy (blockRuns: not for json, python, ...)
    pre: ({ node, ...props }) => {
      const text = hastText(node)
      const runs = blockRuns(codeLang(node))
      return (
        <div style={{ position: 'relative', margin: '4px 0 var(--cc-gap, 6px) 0' }}>
          <pre {...props} style={{ ...mono, fontSize: '0.88em', backgroundColor: C.codeBg, color: C.codeFg, padding: '8px 52px 8px 10px', borderRadius: '6px', margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-word', overflowX: 'auto' }} />
          <CopyLink text={text} style={{ position: 'absolute', top: '6px', right: '8px' }} />
          {/* on its own line under the block: two presses in the corner covered the command's first line */}
          {runs && <TermRunRow text={text} />}
        </div>
      )
    },
    code: ({ node, ...props }) => {
      // An absolute path on the box opens the Files pane at that file or folder.
      const s = typeof props.children === 'string' ? props.children : (Array.isArray(props.children) && typeof props.children[0] === 'string' ? props.children[0] : null)
      // a bare name or a relative path (ops/x.md) with a file suffix: the nearest folder named before it in
      // the message if any, else the world (the bridge searches by name when the guess misses)
      if (s && looksLikeSha(s.trim())) return <CommitLink sha={s.trim()} />
      const target = s ? codeTarget(s, baseOf(node)) : null
      if (target) {
        return <PathLink path={target} copy={s.trim()} style={{ ...mono, fontSize: '0.88em', backgroundColor: C.codeBg, padding: '1px 5px', borderRadius: '4px' }}>{s}</PathLink>
      }
      return <InlineCode {...props} />
    },
    // an amount with a currency (remarkMoney, 2026-10-13): a quiet chip, so the costs in an answer stand out
    span: ({ node, ...props }) => (props['data-ccmoney']
      ? <span {...props} style={{ ...mono, fontSize: '0.9em', color: C.gold, border: `1px solid ${C.gold}`, borderRadius: '5px', padding: '0 4px', whiteSpace: 'nowrap' }} />
      : props['data-ccact'] ? <ActPhrase>{props.children}</ActPhrase>
      : props['data-ccagent'] ? <AgentTag tag={props['data-ccagent']}>{props.children}</AgentTag>
      : <span {...props} />),
    table: ({ node, ...props }) => <table {...props} style={{ borderCollapse: 'collapse', fontSize: '0.93em', margin: '4px 0 var(--cc-gap, 6px) 0' }} />,
    th: ({ node, ...props }) => <th {...props} style={{ textAlign: 'left', padding: '4px 8px', borderBottom: `1px solid ${C.line}`, color: C.dim, fontWeight: 500 }} />,
    td: ({ node, ...props }) => <td {...props} style={{ padding: '4px 8px', borderBottom: `1px solid ${C.line}` }} />,
  }
}
// Agents named in an answer (2026-10-17, hbar: "whenever you name an agent, make it clickable and a card
// appears: what it is, what it is responsible for, its record, who it is under, its rights"). The roster
// is fetched once and refreshed each minute; a tag not on the roster stays plain text.
const AGENT_ROSTER = { at: 0, map: null, wait: null }
function agentRoster() {
  if (AGENT_ROSTER.map && Date.now() - AGENT_ROSTER.at < 60000) return Promise.resolve(AGENT_ROSTER.map)
  if (AGENT_ROSTER.wait) return AGENT_ROSTER.wait
  AGENT_ROSTER.wait = fetch('/cc/agents', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => {
    const m = {}
    for (const a of (d && d.agents) || []) if (a.tag) m[String(a.tag).split(' ')[0]] = a
    AGENT_ROSTER.map = m; AGENT_ROSTER.at = Date.now(); AGENT_ROSTER.wait = null
    return m
  }).catch(() => { AGENT_ROSTER.wait = null; return AGENT_ROSTER.map || {} })
  return AGENT_ROSTER.wait
}
function AgentTag({ tag, children }) {
  const [a, setA] = useState(() => (AGENT_ROSTER.map ? AGENT_ROSTER.map[tag] || null : undefined))
  useEffect(() => { let live = true; agentRoster().then(m => { if (live) setA(m[tag] || null) }); return () => { live = false } }, [tag])
  if (!a) return <span>{children}</span>
  return (
    <a onClick={(e) => { e.preventDefault(); ccEmit('cc-open-agent', a) }} title={`${a.name}: open its card`}
      style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline dotted', textUnderlineOffset: '3px' }}>{children}</a>
  )
}
const AGENT_LEVELS = {
  0: 'propose: writes only its state and reports; every change is a proposal',
  1: 'branch: commits on its own branch in its own worktree; never pushes',
  2: 'ship: may push its own branch onto main of its own repo when tests pass; never force or delete',
}
function agentRank(a) {
  const c = (a.code || '').toUpperCase()
  if (c === 'COMMAND' || c === 'CMD') return ['General', 'the Czar-General']
  if (c === 'INSPECTOR' || c === 'IG') return ['Inspector General', 'the Czar-General']
  return ['Captain', 'COMMAND-1, the General']
}
function AgentPopup() {
  const [a, setA] = useState(null)
  useEffect(() => {
    const on = (e) => { if (e.detail) setA(e.detail) }
    const esc = (e) => { if (e.key === 'Escape') setA(null) }
    window.addEventListener('cc-open-agent', on); document.addEventListener('keydown', esc)
    return () => { window.removeEventListener('cc-open-agent', on); document.removeEventListener('keydown', esc) }
  }, [])
  if (!a) return null
  const close = () => setA(null)
  const [rank, under] = agentRank(a)
  const lv = a.level ?? 1
  const every = !a.every_minutes ? 'on call' : a.every_minutes >= 10080 ? 'weekly' : a.every_minutes >= 1440 ? 'daily' : a.every_minutes >= 60 ? `every ${Math.round(a.every_minutes / 60)} h` : `every ${a.every_minutes} min`
  const row = (k, v) => (
    <div style={{ display: 'flex', gap: '10px', padding: '3px 0' }}>
      <span style={{ ...mono, fontSize: '11px', color: C.dim, width: '108px', flex: 'none', textTransform: 'uppercase', letterSpacing: '0.06em' }}>{k}</span>
      <span style={{ fontSize: '13px', color: C.ink, minWidth: 0, overflowWrap: 'anywhere' }}>{v}</span>
    </div>
  )
  return (
    <div data-nopick="1" onClick={close} style={{ position: 'fixed', inset: 0, zIndex: 200, backgroundColor: 'rgba(0,0,0,0.55)', display: 'flex', alignItems: 'flex-start', justifyContent: 'center', padding: '8vh 16px', boxSizing: 'border-box' }}>
      <div onClick={(e) => e.stopPropagation()} role="dialog" aria-label={a.tag}
        style={{ width: 'min(620px, 100%)', maxHeight: '84vh', overflow: 'auto', backgroundColor: C.card, border: `1px solid ${C.gold}`, borderRadius: '12px', boxShadow: '0 12px 40px rgba(0,0,0,0.6)', padding: '14px 16px' }}>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          <Face a={a} size={58} />
          <span style={{ flex: 1, minWidth: 0 }}>
            <span style={{ display: 'block', ...mono, color: C.gold, fontSize: '14px' }}>{a.tag}</span>
            <span style={{ display: 'block', color: C.ink, fontWeight: 600, fontSize: '15px' }}>{a.name}</span>
            <span style={{ display: 'block', ...mono, color: C.dim, fontSize: '11px' }}>{rank} · {a.post || 'no unit'} · A-{String(a.serial || 0).padStart(3, '0')} · {a.enabled ? 'on' : 'paused'}</span>
          </span>
          <a onClick={close} title="Close (Escape)" aria-label="close" style={{ ...mono, fontSize: '16px', color: C.dim, cursor: 'pointer', padding: '2px 4px', alignSelf: 'flex-start' }}>×</a>
        </div>
        <p style={{ fontSize: '13.5px', lineHeight: 1.55, color: C.ink, margin: '12px 0 8px' }}>{a.mission}</p>
        {row('reports to', under)}
        {row('rights', `level ${lv}, ${AGENT_LEVELS[lv] || AGENT_LEVELS[1]}`)}
        {row('may write in', (a.ground || []).length ? a.ground.join(', ') : 'its report folder only')}
        {row('never', 'force-push, delete branches, touch secrets, pay, send or publish outside its level, raise other agents')}
        {row('schedule', `${every}, up to ${a.budget_usd} USD a run${a.model ? `, model ${a.model}` : ''}`)}
        {row('record', `${a.runs || 0} runs; last ${a.last_run ? a.last_run.replace('T', ' ').replace('Z', ' UTC') : 'never'}${a.last_job ? ` (job ${a.last_job})` : ''}${a.last_error ? `; last start failed: ${a.last_error}` : ''}`)}
        {row('next', a.next_due ? a.next_due.replace('T', ' ').replace('Z', ' UTC') : (a.enabled ? 'on call' : 'paused'))}
        {row('raised', a.created ? a.created.slice(0, 10) : '?')}
        {a.sitrep && <div style={{ marginTop: '8px' }}>
          <div style={{ ...mono, fontSize: '11px', color: C.dim, textTransform: 'uppercase', letterSpacing: '0.06em', margin: '4px 0' }}>last report ({a.sitrep.name})</div>
          <pre style={{ ...mono, fontSize: '12px', whiteSpace: 'pre-wrap', backgroundColor: C.codeBg, color: C.codeFg, borderRadius: '8px', padding: '8px 10px', margin: 0 }}>{a.sitrep.text}</pre>
        </div>}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '12px' }}>
          <CardDoor accent onClick={() => { close(); ccEmit('cc-open-route', { route: '/agents', title: 'Agents' }) }} title="The agents page beside the chat: pause, run now, level, retire">open on the agents page</CardDoor>
          <CardDoor onClick={() => { close(); ccEmit('cc-send-text', `Tell me about ${a.tag}: what it did in its last runs, its score trend, and anything it owes or proposes.`) }} title="Ask about it in this thread">ask about it</CardDoor>
        </div>
      </div>
    </div>
  )
}

const Md = React.memo(function Md({ text }) {
  // The reasoner answers in markdown. Render it, but keep it plain: no raw HTML,
  // links open in a new tab, code stays monospace.
  // A bare filename takes the nearest absolute folder named before it in the message, so "index.html"
  // after "/home/cc/out/.../" opens as that file (2026-09-22; nearest, not last: LINK-FIX-1 2026-11-28).
  const marks = useMemo(() => folderMarks(text), [text])
  const components = useMemo(() => mdComponents(marks), [marks])
  return (
    <div className="cc-md">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkTidyLinks, remarkPathLinks, remarkMoney, remarkActions, remarkAgents]} skipHtml urlTransform={(u) => (/^file:/i.test(u) ? u : defaultUrlTransform(u))} components={components}>{text || ''}</ReactMarkdown>
    </div>
  )
})

// The markdown card (2026-10-14): any .md named in a message, attached, or linked as the console's raw
// address opens here, rendered, over the conversation; Escape or a click outside closes it. Doors as on
// the path card; "open beside" is still there for editing in the Files pane.
const MD_CARD_MAX = 400000
function MdPopup() {
  const [path, setPath] = useState(null)
  const [doc, setDoc] = useState(null)        // null: reading; { text } or { error }
  useEffect(() => {
    const on = (e) => { if (e.detail) { setPath(e.detail); setDoc(null) } }
    window.addEventListener('cc-open-md', on)
    return () => window.removeEventListener('cc-open-md', on)
  }, [])
  useEffect(() => {
    if (!path) return undefined
    let live = true
    fetch(rawUrl(path), { cache: 'no-store' })
      .then(r => (r.ok ? r.text() : Promise.reject(r.status === 404 ? 'file not found' : `the bridge answered ${r.status}`)))
      .then(t => { if (live) setDoc({ text: t.length > MD_CARD_MAX ? t.slice(0, MD_CARD_MAX) + '\n\n(cut here; open beside for the rest)' : t }) })
      .catch(e => { if (live) setDoc({ error: typeof e === 'string' ? e : 'the bridge did not answer' }) })
    const esc = (e) => { if (e.key === 'Escape') setPath(null) }
    document.addEventListener('keydown', esc)
    return () => { live = false; document.removeEventListener('keydown', esc) }
  }, [path])
  if (!path) return null
  const name = String(path).split('/').filter(Boolean).pop() || path
  const close = () => setPath(null)
  return (
    <div data-nopick="1" onClick={close} style={{ position: 'fixed', inset: 0, zIndex: 200, backgroundColor: 'rgba(0,0,0,0.55)', display: 'flex', alignItems: 'flex-start', justifyContent: 'center', padding: '6vh 16px', boxSizing: 'border-box' }}>
      <div onClick={(e) => e.stopPropagation()} role="dialog" aria-label={name}
        style={{ width: 'min(760px, 100%)', maxHeight: '88vh', display: 'flex', flexDirection: 'column', backgroundColor: C.card, border: `1px solid ${C.gold}`, borderRadius: '12px', boxShadow: '0 12px 40px rgba(0,0,0,0.6)' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px', padding: '12px 16px 8px', borderBottom: `1px solid ${C.line}` }}>
          <span style={{ flex: 1, minWidth: 0 }}>
            <span style={{ display: 'block', color: C.ink, fontWeight: 600, fontSize: '14px', overflowWrap: 'anywhere' }}>{name}</span>
            <span style={{ display: 'block', ...mono, color: C.faint, fontSize: '10.5px', overflowWrap: 'anywhere' }}>{path}</span>
          </span>
          <a onClick={close} title="Close (Escape)" aria-label="close" style={{ ...mono, fontSize: '16px', lineHeight: 1, color: C.dim, cursor: 'pointer', padding: '2px 4px' }}>×</a>
        </div>
        <div style={{ flex: 1, overflow: 'auto', padding: '12px 16px', fontSize: '14px', lineHeight: 1.55, color: C.ink }}>
          {doc === null ? <span style={{ color: C.dim, fontStyle: 'italic' }}>reading…</span>
            : doc.error ? <span style={{ color: '#d08a7a' }}>Could not read it: {doc.error}.</span>
            : <Md text={doc.text} />}
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', padding: '8px 16px 12px', borderTop: `1px solid ${C.line}` }}>
          <CardDoor accent onClick={() => { close(); openPath(path) }} title="Open it in the Files pane beside the chat, to edit">open beside</CardDoor>
          <CopyDoor text={path} />
          <CardDoor onClick={() => { close(); ccEmit('cc-send-text', `Tell me about ${path}: what it is, its state, and the next step.`) }} title="Ask about it in this thread">ask about it</CardDoor>
          <CardDoor onClick={() => { close(); ccEmit('cc-agent', { label: 'on ' + name, send: `Take this on: ${path}. Read it, say its state, and do the next step it names if it is small and yours to do. Bring the repository up to date with safe-pull first, commit by exact path, never push, never touch another thread's work. If you need my decision, end with a <choices> block.` }) }} title="Start a thread of its own on this">send an agent ↗</CardDoor>
        </div>
      </div>
    </div>
  )
}

// An answer that ends in a decision carries its choices as buttons (2026-10-13, ui/lib/choices.js).
// "reply" sends the text as the next message here; "agent" starts it as a thread of its own.
// Every choice stays live after a click (2026-10-14, hbar: "why keep only one available"): a used one
// is filled, the rest stay pressable, and each reply choice has a small ↗ that sends an agent on it instead.
function Choices({ choices, onChoice }) {
  const [used, setUsed] = useState(() => new Set())
  if (!choices || choices.length === 0) return null
  const mark = i => setUsed(u => new Set(u).add(i))
  const pill = { ...mono, fontSize: '12px', padding: '5px 12px', borderRadius: '14px', cursor: 'pointer', border: `1px solid ${C.gold}` }
  return (
    <div data-nopick="1" style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
      {choices.map((c, i) => (
        <span key={i} style={{ display: 'inline-flex', gap: '2px' }}>
          <button onClick={() => { mark(i); onChoice(c, i) }}
            title={(c.mode === 'agent' ? 'starts a new thread beside this one: ' : 'sends: ') + c.send}
            style={{ ...pill, backgroundColor: used.has(i) ? C.gold : 'transparent', color: used.has(i) ? C.onAccent : C.gold }}>
            {c.label}{c.p ? <span style={{ opacity: 0.7 }}>{' · ' + c.p + '%'}</span> : null}{c.mode === 'agent' ? ' ↗' : ''}
          </button>
          {c.mode !== 'agent' && (
            <button onClick={() => { mark(i); onChoice({ ...c, mode: 'agent' }, i) }}
              title={'send an agent on this, in a thread of its own: ' + c.send}
              style={{ ...pill, padding: '5px 8px', backgroundColor: 'transparent', color: C.gold }}>↗</button>
          )}
        </span>
      ))}
    </div>
  )
}
// A steer line (BOARD-5, 2026-11-23): the reasoner proposed a turn for another system's standing thread. The
// person's press sends it (POST /cc/systems/thread, then /cc/threads/<id>/say with this thread as "from"); the
// steered thread reports back here through REPORT-1. Nothing is sent without the press.
function SteerLines({ steers, cur }) {
  const [st, setSt] = useState({})               // system -> { phase: 'sending' | 'sent' | 'err', text }
  if (!steers || steers.length === 0) return null
  const put = (sid, v) => setSt(m => ({ ...m, [sid]: v }))
  const go = async (s) => {
    put(s.system, { phase: 'sending', text: 'sending' })
    try {
      const r = await fetch('/cc/systems/thread', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ system: s.system }) })
      const d = await r.json().catch(() => ({}))
      if (!r.ok || !d.thread) { put(s.system, { phase: 'err', text: d.error || `the bridge answered ${r.status}` }); return }
      const r2 = await fetch(sayUrl(d.thread), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(steerBody(s, cur)) })
      const d2 = await r2.json().catch(() => ({}))
      if (!r2.ok || !d2.ok) { put(s.system, { phase: 'err', text: d2.error || `the bridge answered ${r2.status}` }); return }
      put(s.system, { phase: 'sent', text: d2.reports_to ? 'sent; it reports back here' : 'sent', thread: d.thread })
    } catch { put(s.system, { phase: 'err', text: 'the bridge did not answer' }) }
  }
  return (
    <div data-nopick="1" style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '10px' }}>
      {steers.map(s => {
        const v = st[s.system] || {}
        return (
          <div key={s.system} data-steer={s.system} style={{ display: 'flex', alignItems: 'baseline', gap: '10px', padding: '8px 12px', borderRadius: '12px', backgroundColor: C.card }}>
            <span style={{ ...mono, fontSize: '12px', color: C.gold, whiteSpace: 'nowrap' }}>{s.system}</span>
            <span style={{ flex: 1, minWidth: 0, fontSize: '14px', color: C.ink, overflowWrap: 'anywhere' }}>{s.say}</span>
            {v.phase === 'sent' ? (
              <a href={`/talk?thread=${encodeURIComponent(v.thread)}`} style={{ ...mono, fontSize: '12px', color: C.dim, whiteSpace: 'nowrap' }}>{v.text}</a>
            ) : (
              <button onClick={() => go(s)} disabled={v.phase === 'sending'} title={`sends this to the ${s.system} thread`}
                style={{ ...mono, fontSize: '12px', padding: '4px 12px', borderRadius: '14px', cursor: 'pointer', border: `1px solid ${C.gold}`, backgroundColor: 'transparent', color: C.gold, whiteSpace: 'nowrap' }}>
                {v.phase === 'sending' ? 'sending' : 'send'}
              </button>
            )}
            {v.phase === 'err' ? <span role="status" style={{ fontSize: '12px', color: '#d08a7a' }}>{v.text}</span> : null}
          </div>
        )
      })}
    </div>
  )
}
function BrainText({ text, live, onChoice, pane, cur }) {
  // the thread tree (TREE-1, 2026-11-22) is cut out first: it sits before the choices, which stay anchored to the end;
  // the steer lines (BOARD-5) sit before the choices too
  const { body, choices, route, tree, steers } = useMemo(() => {
    const p = splitPane(text); const t = splitTree(p.body); const s = splitSteer(t.body)
    return { ...splitChoices(s.body), route: p.route, tree: t.tree, steers: s.steers }
  }, [text])
  const r = route || (pane && (pane.route || pane)) || null
  return <><Md text={body} />{!live && tree && <ThreadTree tree={tree} cur={cur} />}{!live && <SteerLines steers={steers} cur={cur} />}{!live && <Choices choices={choices} onChoice={onChoice} />}{!live && <VisualChip route={typeof r === 'string' ? r : null} />}</>
}

// A finished job's card (2026-11-13, JOBCARD-1, hbar: "I WANT LINK/VISUAL/RESULT SEEN IMMEDIATELY AFTER AGENTS
// COMPLETE"): the bridge hands the job over with its result (final text, rc, measured seconds, the files it made),
// so the card shows it at once: the first lines as markdown, image thumbnails, each file opening in the pane, the
// result's own file as the one link. "more" reads the whole text in place; "talk" is the only press that writes
// into the chat, and only into the composer, prefilled with the job's id.
const JOB_LINES = 6
const fmtSecs = (s) => (s == null ? '' : s < 60 ? `${s} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`)

// A thread this conversation started (a choice button, mode agent) finished a turn (REPORT-1, 2026-11-22):
// its title, how it ended, the first three lines of its answer, and the link that opens it. It shows only
// here, in the thread that started it (the 2026-10-11 rule), and says where it came from.
// INLINE-1: a logged card's state, under it: open (with a press to mark it answered) or answered.
function CardState({ answered, onAnswered }) {
  return (
    <p data-cardstate={answered ? 'answered' : 'open'} style={{ ...mono, fontSize: '10px', letterSpacing: '0.12em', textTransform: 'uppercase', color: answered ? C.faint : C.gold, margin: '8px 0 0 0' }}>
      {answered ? 'answered' : <>waits for you · <a onClick={onAnswered} title="mark this card answered (writing into the thread does it too)" style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>answered</a></>}
    </p>
  )
}

const DRAFT_NEW = 'cc.draft.new'
const draftKey = (cur) => (cur && !String(cur).startsWith('new:') ? 'cc.draft.' + cur : DRAFT_NEW)

function ReportCard({ report, onOpenHere }) {
  const tone = reportTone(report.state)
  const url = reportHref(report)
  const ls = reportLines(report)
  const link = { color: C.gold, cursor: 'pointer', textDecoration: 'underline' }
  return (
    <div data-reportcard={report.id}>
      <p style={{ ...mono, color: tone === 'bad' ? '#d08a7a' : tone === 'ask' ? C.gold : C.dim, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: '0 0 6px 0' }}>
        {report.steered ? 'thread you steered' : 'thread you started'} · {report.state || 'done'}
      </p>
      <p style={{ margin: '0 0 8px 0', color: C.ink, fontSize: '1em' }}>{report.title}</p>
      {ls.length ? <div className="cc-md" style={{ fontSize: '0.92em', color: C.dim }}>{ls.map((l, i) => <Md key={i} text={l} />)}</div>
                 : <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '0 0 8px 0' }}>no text came back</p>}
      {url ? (
        <p style={{ ...mono, fontSize: '11px', color: C.faint, margin: '8px 0 0 0', display: 'flex', flexWrap: 'wrap', gap: '4px 12px' }}>
          <a href={url} target="_blank" rel="noreferrer" title={'opens the thread in a tab of its own: ' + url} style={link}>open the thread ↗</a>
          <a onClick={() => onOpenHere(report)} title="show that thread here, in place of this one" style={{ ...link, color: C.dim }}>open here</a>
        </p>
      ) : <p style={{ ...mono, fontSize: '11px', color: C.faint, margin: '8px 0 0 0' }}>it ended before it was saved, so it has no page; send it again</p>}
    </div>
  )
}

function JobCard({ job, onOpen, onTalk }) {
  const [res, setRes] = useState(job.result || null)
  const [full, setFull] = useState(null)        // the whole text once "more" was pressed
  const [open, setOpen] = useState(false)
  useEffect(() => {                              // a card restored from before results were kept asks for its own
    if (res || !job.id) return undefined
    let stop = false
    fetch('/cc/jobs/' + encodeURIComponent(job.id) + '?tail=600', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null)).then(d => { if (!stop && d && d.result) setRes(d.result) }).catch(() => {})
    return () => { stop = true }
  }, [job.id])   // eslint-disable-line react-hooks/exhaustive-deps
  const more = async () => {
    if (open) { setOpen(false); return }
    setOpen(true)
    if (full !== null) return
    try {
      const r = await fetch('/cc/jobs/' + encodeURIComponent(job.id) + '?tail=1&full=1', { cache: 'no-store' })
      const d = r.ok ? await r.json() : null
      setFull((d && d.result && d.result.text) || (res && res.text) || '')
    } catch { setFull((res && res.text) || '') }
  }
  const rc = res && res.rc !== undefined ? res.rc : job.rc
  const secs = res && res.secs != null ? res.secs : (job.ended && job.started ? job.ended - job.started : null)
  const text = (res && res.text) || ''
  const lines = text.split('\n')
  const cut = lines.length > JOB_LINES || (res && res.more)
  const shown = open && full !== null ? full : (lines.length > JOB_LINES ? lines.slice(0, JOB_LINES).join('\n') : text)
  const files = (res && res.files) || []
  const imgs = files.filter(f => f.kind === 'image')
  const link = { color: C.dim, cursor: 'pointer', textDecoration: 'underline' }
  return (
    <div data-jobcard={job.id}>
      <p style={{ ...mono, color: rc === 0 ? C.dim : '#d08a7a', fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: '0 0 6px 0' }}>
        job finished · {rc === 0 ? 'ok' : rc == null ? 'ended' : `exit ${rc}`}{secs != null ? ` · ${fmtSecs(secs)}` : ''}
      </p>
      <p style={{ margin: '0 0 8px 0', color: C.ink, fontSize: '1em' }}>{job.title}</p>
      {res ? (text ? <div className="cc-md cc-jobtext" style={{ fontSize: '0.92em', maxHeight: open ? 'none' : '12em', overflow: 'hidden', ...(open ? {} : { WebkitMaskImage: 'linear-gradient(to bottom, #000 70%, transparent)', maskImage: 'linear-gradient(to bottom, #000 70%, transparent)' }) }}><Md text={shown} /></div>
                   : <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '0 0 8px 0' }}>no text came back</p>)
           : <pre style={{ ...mono, fontSize: '11px', color: C.faint, whiteSpace: 'pre-wrap', wordBreak: 'break-word', margin: '0 0 8px 0', maxHeight: '120px', overflow: 'auto' }}>{(job.tail || '').trim().split('\n').slice(-6).join('\n')}</pre>}
      {imgs.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', margin: '8px 0' }}>
          {imgs.map(f => (
            <a key={f.path} onClick={() => onOpen(f.path)} title={f.path} style={{ cursor: 'pointer', display: 'block', lineHeight: 0 }}>
              <img src={rawUrl(f.path)} alt={f.name} loading="lazy" style={{ width: '120px', height: '80px', objectFit: 'cover', borderRadius: '6px', border: `1px solid ${C.line}`, backgroundColor: C.card }} />
            </a>
          ))}
        </div>
      )}
      {files.length > 0 && (
        <p style={{ ...mono, fontSize: '11px', color: C.faint, margin: '6px 0', display: 'flex', flexWrap: 'wrap', gap: '4px 10px' }}>
          {files.map(f => <a key={f.path} onClick={() => onOpen(f.path)} title={f.path} style={{ ...link, maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.name}</a>)}
        </p>
      )}
      {res && res.source ? (
        <p style={{ ...mono, fontSize: '11px', color: C.faint, margin: '6px 0', wordBreak: 'break-all' }}>
          <a onClick={() => onOpen(res.source)} title="the whole result, in the pane" style={link}>{res.source}</a>
        </p>
      ) : null}
      <div style={{ display: 'flex', gap: '6px', marginTop: '8px' }}>
        {cut ? <Btn small onClick={more}>{open ? 'less' : 'more'}</Btn> : null}
        <Btn small onClick={() => onTalk(job)} title="put this job into the composer as an ask in this thread">talk</Btn>
      </div>
    </div>
  )
}

function ProposalCard({ p, onDecide }) {
  // One proposed write, waiting for the person. The summary names platform,
  // action and target; Send mints the permit and runs exactly that. Nothing
  // happens without the click; Cancel is audited too.
  if (p.error) {
    return (
      <div style={{ marginTop: '10px', padding: '10px 12px', borderRadius: '10px', border: `1px solid ${C.bad}`, color: '#d08a7a', fontSize: '13px' }}>
        Write refused: {p.error}
      </div>
    )
  }
  const [remember, setRemember] = useState(false)
  const [showFull, setShowFull] = useState(false)
  // the card's clock (PERMIT-SAY-1): minutes left, "expired" at zero, so a dead card is not pressed
  const seenRef = useRef(Date.now())
  const [now, setNow] = useState(Date.now())
  const waiting = !p.decided && !p.auto
  useEffect(() => {
    if (!waiting) return undefined
    const t = setInterval(() => setNow(Date.now()), 10000)
    return () => clearInterval(t)
  }, [waiting])
  const clock = cardClock(p.expires_at, p.ttl_seconds, now, seenRef.current)
  const decided = p.decided
  const box = p.platform === 'box'
  const run = p.platform === 'box-run'   // the Local seat's one command (2026-10-26): the card shows the exact command
  if (p.auto) {
    const ok = p.outcome && p.outcome.ok
    return (
      <div style={{ marginTop: '10px', padding: '10px 14px', borderRadius: '10px', border: `1px solid ${ok ? C.line : C.bad}`, backgroundColor: C.card }}>
        <p style={{ ...mono, color: C.dim, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: '0 0 6px 0' }}>
          {ok ? 'done without asking' : 'tried without asking, failed'} · {p.method || 'POST'} · {p.platform || ''}
        </p>
        <p style={{ margin: 0, color: C.ink, fontSize: '14px', lineHeight: 1.5 }}>{p.summary}</p>
        <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '6px 0 0 0' }}>{p.why || 'you allowed this action earlier'} · permit {p.id}{ok ? '' : ` · ${(p.outcome && p.outcome.result && p.outcome.result.error) || 'error'}`}</p>
      </div>
    )
  }
  return (
    <div style={{ marginTop: '10px', padding: '12px 14px', borderRadius: '10px', border: `1px solid ${clock.expired && !decided ? C.bad : C.gold}`, backgroundColor: C.card, opacity: clock.expired && !decided ? 0.75 : 1 }}>
      <p style={{ ...mono, color: C.gold, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: '0 0 6px 0' }}>
        {box ? `on this box · ${p.method || 'action'}` : run ? 'local seat proposes · one command on this box, run as the hands' : `proposed write · ${p.method || 'POST'} · ${p.platform || ''}`}
      </p>
      <p style={{ margin: '0 0 10px 0', color: C.ink, fontSize: '14px', lineHeight: 1.5, whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontFamily: box || run ? "'JetBrains Mono', ui-monospace, monospace" : 'inherit' }}>{p.summary || 'an action in a connected app'}</p>
      {p.full ? (
        <div style={{ margin: '-4px 0 10px 0' }}>
          <span onClick={() => setShowFull(!showFull)} style={{ ...mono, color: C.gold, fontSize: '11px', cursor: 'pointer' }}>{showFull ? 'hide the full command' : `cut above: show the full command (${p.full_length || p.full.length} characters)`}</span>
          {showFull ? <p style={{ margin: '6px 0 0 0', color: C.ink, fontSize: '13px', lineHeight: 1.5, whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontFamily: "'JetBrains Mono', ui-monospace, monospace" }}>{p.full}</p> : null}
        </div>
      ) : null}
      {run && p.why ? <p style={{ margin: '-4px 0 10px 0', color: C.dim, fontSize: '12px' }}>the model says: {p.why}</p> : null}
      {decided ? (
        <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: 0 }}>{p.said || (decided === 'approve' ? (box ? 'allowed' : 'sent') : (box ? 'refused' : 'cancelled'))} · permit {p.id}</p>
      ) : clock.expired ? (
        <p style={{ ...mono, color: '#d08a7a', fontSize: '11px', margin: 0 }}>expired · the job was told no; if it still needs this it asks again with a fresh card · permit {p.id}</p>
      ) : (
        <>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            <Btn primary onClick={() => onDecide(p.id, 'approve', remember)} disabled={p.busy}>{p.busy ? '…' : (box ? 'Allow' : 'Send')}</Btn>
            <Btn onClick={() => onDecide(p.id, 'deny')} disabled={p.busy}>{box ? 'Refuse' : 'Cancel'}</Btn>
            <span style={{ ...mono, color: C.faint, fontSize: '11px' }}>permit {p.id}{clock.known ? ` · ${clock.label}` : (p.ttl_seconds ? ` · valid ${Math.round(p.ttl_seconds / 60)} min` : '')}{p.judge ? ` · judged:${p.judge.safe != null ? ` safe ${p.judge.safe.toFixed(2)},` : ''} on request ${p.judge.intent.toFixed(2)}, risk ${p.judge.risk.toFixed(1)}` : ''}</span>
          </div>
          {p.held && <p style={{ ...mono, color: C.gold, fontSize: '11px', margin: '8px 0 0 0' }}>{p.held}</p>}
          {p.remember_ok !== false && (
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '10px', color: C.dim, fontSize: '12px', cursor: 'pointer' }}>
            <input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} disabled={p.busy} style={{ accentColor: C.gold }} />
            {box ? (String(p.action_id || '').startsWith('exact:') ? `don't ask again for exactly this command; still recorded in the audit, you can undo it below` : `don't ask again for "${p.action_id}"; still recorded in the audit, you can undo it below`) : `don't ask again for this action (${p.platform}, ${p.method || 'POST'}); still recorded in the audit, you can undo it below`}
          </label>
          )}
        </>
      )}
    </div>
  )
}

// The pages a pane can switch to from its own header (hbar 2026-10-26: "change the tab WITHIN one of
// these windows"): the same surfaces the reasoner may open with <pane>. Alphabetical by label
// (hbar 2026-11-06), so a page is found by its name, not remembered by its place.
const PANE_ROUTES = [
  ['/agents', 'Agents'], ['/apps', 'Apps'], ['/board', 'Board'], ['/boxes', 'Boxes'], ['/cortex', 'Cortex'],
  ['/dashboard', 'Dashboard'], ['/economy', 'Economy'], ['#export', 'Export'], ['/federation', 'Federation'], ['/files', 'Files'],
  ['/future', 'Future'], ['/guide', 'Guide'], ['/integrations', 'Integrations'], ['/upload', 'Knowledge'],
  ['/layout', 'Layout'], ['/map', 'Map'], ['/graph', 'Memory graph'], ['/permits', 'Permits'], ['/persona', 'Persona'],
  ['/profile', 'Profile'], ['/research', 'Research'], ['/settings', 'Settings'], ['/systems', 'Systems'], ['/tasks', 'Tasks'],
  ['/terminal', 'Terminal'], ['#threads', 'Threads'], ['/trace', 'Trace'], ['/update', 'Update'], ['/usage', 'Usage'],
]
// '#…' routes are the console's own panels (PANE-1, hbar 2026-11-13: "the threads, board, agents,
// export ... like side panel"): drawn by this page in the pane, not loaded in a frame, because they
// act on the conversation beside them (a thread pressed there switches the chat on the left).
const isPanel = (route) => String(route || '').startsWith('#')

// Export in the pane: the choices, then the file itself as it will be saved, one control per action.
const EXPORT_KINDS = [['md', 'markdown'], ['txt', 'plain text'], ['json', 'json']]
function exportText(turns, kind) {
  const rows = (turns || []).filter(x => x.text)
  if (!rows.length) return ''
  if (kind === 'json') return JSON.stringify(rows.map(x => ({ who: x.who === 'me' ? 'me' : x.who === 'note' ? 'note' : 'brain', text: x.text })), null, 2)
  if (kind === 'txt') return rows.map(x => `${x.who === 'me' ? 'me' : x.who === 'note' ? 'note' : 'brain'}:\n${x.text}`).join('\n\n')
  return rows.map(x => (x.who === 'note' ? `_${x.text}_` : `**${x.who === 'me' ? 'me' : 'brain'}**\n\n${x.text}`)).join('\n\n---\n\n')
}
function ExportPanel({ turns, title }) {
  const [kind, setKind] = useState('md')
  const [said, setSaid] = useState('')
  const text = exportText(turns, kind)
  const name = `cc-thread-${new Date().toISOString().slice(0, 10)}.${kind}`
  const chip = (on) => ({ ...mono, fontSize: '11px', padding: '4px 10px', borderRadius: '999px', cursor: 'pointer', border: `1px solid ${on ? C.gold : C.line}`, color: on ? C.gold : C.dim, background: 'transparent' })
  const download = () => {
    try { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: kind === 'json' ? 'application/json' : kind === 'md' ? 'text/markdown' : 'text/plain' })); a.download = name; a.click(); setSaid('downloaded') } catch { setSaid('the browser did not save it') }
  }
  const copy = () => { copyText(text); setSaid('copied') }
  if (!text) return <p style={{ color: C.dim, fontSize: '14px', padding: '16px' }}>Nothing to export yet: this conversation has no messages.</p>
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '14px', height: '100%', boxSizing: 'border-box', minHeight: 0 }}>
      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
        {EXPORT_KINDS.map(([k, label]) => <button key={k} type="button" onClick={() => { setKind(k); setSaid('') }} style={chip(kind === k)}>{label}</button>)}
      </div>
      <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: 0, display: 'flex', gap: '10px', alignItems: 'baseline', flexWrap: 'wrap' }}>
        <span style={{ color: C.dim }}>{name}</span>
        <span>{(turns || []).filter(x => x.text).length} messages{title ? ` · ${title}` : ''}</span>
        <span style={{ flex: 1 }} />
        <Btn small onClick={download} title="Save this file to your computer">download</Btn>
        <Btn small onClick={copy} title="Copy the whole file">copy</Btn>
        {said && <span role="status" style={{ color: C.gold }}>{said}</span>}
      </p>
      <pre aria-label="the exported file" style={{ ...mono, flex: 1, minHeight: 0, overflow: 'auto', margin: 0, padding: '12px', fontSize: '12px', lineHeight: 1.55, color: C.ink, background: C.card, border: `1px solid ${C.line}`, borderRadius: '8px', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{text}</pre>
    </div>
  )
}

function Pane({ pane, onClose, side, onSide, onRoute, panel, quiet }) {
  // A summoned surface (D54): an existing console page, same origin and auth, shown
  // beside the conversation and dismissed with one click. Pages hide their own nav
  // when embedded (see _app.js). Narrow screens get it as an overlay; "wide" covers
  // the whole console; the page itself may go fullscreen (allowFullScreen).
  const [narrow, setNarrow] = useState(false)
  // a member's start page opens covering the console (MEMBER-SCREEN-2); its close is the way to the chat
  const [wide, setWide] = useState(!!pane.cover)
  useEffect(() => { setWide(!!pane.cover) }, [pane.route, pane.cover])
  // The width is the owner's: drag the divider on the pane's inner edge. Remembered in cc.paneW (px).
  const [w, setW] = useState(null)
  const [drag, setDrag] = useState(false)
  useEffect(() => { try { const v = parseInt(localStorage.getItem('cc.paneW') || '', 10); if (v >= 280) setW(v) } catch {} }, [])
  const startDrag = (e) => {
    e.preventDefault()
    const x0 = e.clientX, w0 = w || Math.min(window.innerWidth * 0.48, 760), dir = side === 'left' ? 1 : -1
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch {}
    setDrag(true)
    let last = w0
    const move = (ev) => { last = Math.round(Math.max(280, Math.min(window.innerWidth - 320, w0 + dir * (ev.clientX - x0)))); setW(last) }
    const up = () => { setDrag(false); try { localStorage.setItem('cc.paneW', String(last)) } catch {}; window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up) }
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up)
  }
  useEffect(() => {
    const f = () => setNarrow(window.innerWidth < 960)
    f(); window.addEventListener('resize', f); return () => window.removeEventListener('resize', f)
  }, [])
  // Full screen (hbar 2026-10-13: "the actual thing to read, always able to go full screen"): the pane
  // covers everything, nav included; Escape returns, here or from inside the pane (it posts cc-pane-esc).
  const [full, setFull] = useState(false)
  useEffect(() => {
    if (!full) return undefined
    const k = (e) => { if (e.key === 'Escape') setFull(false) }
    const m = (e) => { if (e.origin === window.location.origin && e.data && e.data.type === 'cc-pane-esc') setFull(false) }
    window.addEventListener('keydown', k); window.addEventListener('message', m)
    return () => { window.removeEventListener('keydown', k); window.removeEventListener('message', m) }
  }, [full])
  const box = full
    ? { position: 'fixed', inset: 0, zIndex: 1000, backgroundColor: C.brain, display: 'flex', flexDirection: 'column' }
    : (narrow || wide)
    ? { position: 'fixed', top: 'calc(var(--nav-h, 52px) + env(safe-area-inset-top, 0px))', right: 0, bottom: 0, left: 0, zIndex: 150, backgroundColor: C.brain, display: 'flex', flexDirection: 'column' }
    : { width: w ? `${w}px` : 'min(48vw, 760px)', flexShrink: 0, backgroundColor: C.brain, display: 'flex', flexDirection: 'column', position: 'relative' }
  const inline = !(narrow || wide || full)
  return (
    <div style={box}>
      {inline && <div onPointerDown={startDrag} onDoubleClick={() => { setW(null); try { localStorage.removeItem('cc.paneW') } catch {} }} title="Drag to resize; double-click to reset"
           style={{ position: 'absolute', top: 0, bottom: 0, [side === 'left' ? 'right' : 'left']: '-4px', width: '9px', cursor: 'col-resize', zIndex: 5, touchAction: 'none', display: 'flex', justifyContent: 'center' }}>
        <div style={{ width: '1px', height: '100%', backgroundColor: drag ? C.gold : C.line }} />
      </div>}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 14px', borderBottom: `1px solid ${C.line}` }}>
        {quiet ? (
          <span style={{ color: C.ink, fontSize: '16px', fontFamily: 'var(--font-display)' }}>{quiet.title || ''}</span>
        ) : onRoute ? (
          <select value={pane.route} onChange={e => { const r = PANE_ROUTES.find(x => x[0] === e.target.value); onRoute({ route: e.target.value, title: r ? r[1] : e.target.value }) }}
                  title="Show another page in this pane"
                  style={{ ...mono, color: C.gold, fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase', background: 'transparent', border: `1px solid ${C.line}`, borderRadius: '4px', padding: '3px 6px', cursor: 'pointer', maxWidth: '45%' }}>
            {!PANE_ROUTES.some(x => x[0] === pane.route) && <option value={pane.route}>{pane.title || pane.route}</option>}
            {PANE_ROUTES.map(([r, label]) => <option key={r} value={r}>{label}</option>)}
          </select>
        ) : <span style={{ ...mono, color: C.gold, fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase' }}>{pane.title || pane.route}</span>}
        <span style={{ display: 'flex', gap: '8px' }}>
          {quiet ? (
            <>
              <button type="button" className="cc-pane-q" onClick={() => { try { document.activeElement && document.activeElement.blur() } catch {}; setFull(x => !x) }}>{full ? quiet.words.paneBack : quiet.words.paneFull}</button>
              <button type="button" className="cc-pane-q" onClick={onClose}>{quiet.words.paneClose}</button>
            </>
          ) : (<>
          {inline && <Btn small onClick={onSide} title="Put it on the other side of the conversation">{side === 'left' ? 'to right' : 'to left'}</Btn>}
          <Btn small onClick={() => { try { document.activeElement && document.activeElement.blur() } catch {}; setFull(x => !x) }} title={full ? 'Back (Escape)' : 'The pane alone, the whole screen; Escape comes back'}>{full ? 'exit full' : 'full screen'}</Btn>
          {!narrow && !full && <Btn small onClick={() => setWide(x => !x)} title={wide ? 'Back beside the conversation' : 'Cover the whole console'}>{wide ? 'beside' : 'wide'}</Btn>}
          <Btn small onClick={onClose} title="Put it away">close</Btn>
          </>)}
        </span>
      </div>
      {isPanel(pane.route)
        ? <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', backgroundColor: C.brain }}>{panel}</div>
        : <iframe src={pane.route} title={pane.title || pane.route} allowFullScreen allow="fullscreen" style={{ flex: 1, width: '100%', border: 0, backgroundColor: C.brain, pointerEvents: drag ? 'none' : 'auto' }} />}
    </div>
  )
}

// The terminal dock (TERM-PANE-1, 2026-12-22, hbar: "I have to close it but then I lose where I am and I don't know how to
// get back to the terminal"). Its own place, apart from the side pane: the shell's frame (/claude/, ttyd on one tmux
// session) is never unmounted by "hide". Hidden, the whole dock moves off screen at the size it had, so the shell is
// not resized, the socket stays, the scrollback and the folder are as he left them; the bar under the tools row brings
// it back with one press. Open, it takes the lower half of the chat column (a side-by-side slot, a narrow window,
// a phone; drag the divider) or sits beside the chat on the console's own wide page. "full screen" stays.
// Copy out: ttyd copies a selection by itself (its own copy-on-select, a ✂ flashes); ⌘C after selecting copies too
// (xterm's own copy); "copy selection" here copies the last selection with a real press (the way that always works,
// Safari included). Copy in: "run in terminal" on a code block types it in through the shell page's window.term.
function termOf(frame) {
  try { const w = frame && frame.contentWindow; return w && w.term && typeof w.term.paste === 'function' ? w.term : null } catch { return null }
}
function TermDock({ state, where, side, frac, onFrac, colRef, feed, onHide, onClose, narrow }) {
  const frameRef = useRef(null)
  const boxRef = useRef(null)
  const sizeRef = useRef({ w: 720, h: 420 })
  const selRef = useRef('')
  const fedRef = useRef(0)
  const [door, setDoor] = useState(null)        // null unknown, true the door answers, false not installed
  const [full, setFull] = useState(false)
  const [w, setW] = useState(null)              // beside: the owner's width (cc.termW)
  const [drag, setDrag] = useState(false)
  const [note, setNote] = useState('')
  const [menu, setMenu] = useState(false)
  const hidden = state === 'hidden'
  useEffect(() => { fetch('/claude/', { method: 'HEAD', cache: 'no-store' }).then(r => setDoor(r.ok)).catch(() => setDoor(false)) }, [])
  useEffect(() => { try { const v = parseInt(localStorage.getItem('cc.termW') || '', 10); if (v >= 280) setW(v) } catch {} }, [])
  // the size it has while shown, kept for the hidden state (off screen at the same size: no resize reaches the shell)
  useEffect(() => {
    const el = boxRef.current
    if (!el || typeof ResizeObserver === 'undefined') return undefined
    const ro = new ResizeObserver(() => { if (state === 'open') { const r = el.getBoundingClientRect(); if (r.width > 40 && r.height > 40) sizeRef.current = { w: r.width, h: r.height } } })
    ro.observe(el)
    return () => ro.disconnect()
  }, [state])
  useEffect(() => { if (hidden) { setFull(false); setMenu(false) } }, [hidden])
  useEffect(() => {
    if (!full) return undefined
    const k = (e) => { if (e.key === 'Escape') setFull(false) }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [full])
  const flash = (t) => { setNote(t); setTimeout(() => setNote(n => (n === t ? '' : n)), 3200) }
  // the last selection made in the shell, kept for "copy selection" (a press outside the frame may clear it there)
  const watch = () => {
    let tries = 0
    const hook = () => {
      const t = termOf(frameRef.current)
      if (t && t.onSelectionChange) { try { t.onSelectionChange(() => { const s = t.getSelection(); if (s) selRef.current = s }) } catch {} return }
      if (++tries < 60) setTimeout(hook, 250)
    }
    hook()
  }
  // copy in: a fed text goes into the shell's input line once the shell page is ready (no Enter is sent)
  useEffect(() => {
    if (!feed || !feed.n || feed.n === fedRef.current || !feed.text) return undefined
    fedRef.current = feed.n
    let tries = 0, stop = false
    const put = () => {
      if (stop) return
      const t = termOf(frameRef.current)
      if (t) {
        try { t.paste(feed.text); t.focus(); if (frameRef.current) frameRef.current.focus() } catch {}
        flash('typed in. Read it, then press Enter in the terminal.')
        return
      }
      if (++tries < 60) setTimeout(put, 200); else flash('the terminal did not answer; copy it instead')
    }
    put()
    return () => { stop = true }
  }, [feed && feed.n])
  const copySel = async () => {
    let s = ''
    const t = termOf(frameRef.current)
    try { s = (t && t.getSelection()) || '' } catch {}
    s = s || selRef.current
    if (!s) { flash('select text in the terminal first, then press copy selection'); return }
    try { await navigator.clipboard.writeText(s); flash('copied ' + s.length + ' characters') } catch { flash('the browser refused; select, then ⌘C inside the terminal') }
  }
  const startDrag = (e) => {
    e.preventDefault()
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch {}
    setDrag(true)
    if (where === 'below') {
      const col = colRef && colRef.current
      const r = col ? col.getBoundingClientRect() : { top: 0, height: window.innerHeight, bottom: window.innerHeight }
      let last = frac
      const move = (ev) => { last = clampFrac((r.bottom - ev.clientY) / Math.max(1, r.height)); onFrac(last, false) }
      const up = () => { setDrag(false); onFrac(last, true); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up) }
      window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up)
      return
    }
    const x0 = e.clientX, w0 = w || Math.min(window.innerWidth * 0.46, 720), dir = side === 'left' ? 1 : -1
    let last = w0
    const move = (ev) => { last = Math.round(Math.max(280, Math.min(window.innerWidth - 320, w0 + dir * (ev.clientX - x0)))); setW(last) }
    const up = () => { setDrag(false); try { localStorage.setItem('cc.termW', String(last)) } catch {}; window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up) }
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up)
  }
  const box = hidden
    ? { position: 'fixed', left: '-20000px', top: 0, width: sizeRef.current.w + 'px', height: sizeRef.current.h + 'px', visibility: 'hidden', pointerEvents: 'none', display: 'flex', flexDirection: 'column' }
    : full
    ? { position: 'fixed', inset: 0, zIndex: 1000, backgroundColor: C.brain, display: 'flex', flexDirection: 'column' }
    : where === 'below'
    ? { flex: `0 0 ${Math.round(clampFrac(frac) * 100)}%`, minHeight: '160px', display: 'flex', flexDirection: 'column', position: 'relative', marginTop: '4px', backgroundColor: C.brain, borderTop: `1px solid ${C.line}` }
    : { width: w ? `${w}px` : 'min(46vw, 720px)', flexShrink: 0, backgroundColor: C.brain, display: 'flex', flexDirection: 'column', position: 'relative', height: 'calc(100vh - 60px)' }
  const press = { ...mono, fontSize: '11px', color: C.dim, background: 'transparent', border: `1px solid ${C.line}`, borderRadius: '8px', padding: '3px 9px', cursor: 'pointer', whiteSpace: 'nowrap' }
  return (
    <div ref={boxRef} data-term-dock={hidden ? 'hidden' : full ? 'full' : where} aria-hidden={hidden ? 'true' : undefined} style={box}>
      {!hidden && !full && where === 'below' && (
        <div onPointerDown={startDrag} onDoubleClick={() => onFrac(0.5, true)} title="Drag to give the chat or the terminal more room; double-click for half and half"
             style={{ position: 'absolute', left: 0, right: 0, top: '-6px', height: '11px', cursor: 'row-resize', zIndex: 5, touchAction: 'none', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ width: '42px', height: '3px', borderRadius: '2px', backgroundColor: drag ? C.gold : C.line }} />
        </div>
      )}
      {!hidden && !full && where === 'beside' && (
        <div onPointerDown={startDrag} onDoubleClick={() => { setW(null); try { localStorage.removeItem('cc.termW') } catch {} }} title="Drag to resize; double-click to reset"
             style={{ position: 'absolute', top: 0, bottom: 0, [side === 'left' ? 'right' : 'left']: '-4px', width: '9px', cursor: 'col-resize', zIndex: 5, touchAction: 'none', display: 'flex', justifyContent: 'center' }}>
          <div style={{ width: '1px', height: '100%', backgroundColor: drag ? C.gold : C.line }} />
        </div>
      )}
      <div style={{ display: 'flex', alignItems: 'center', gap: narrow ? '6px' : '8px', padding: narrow ? '5px 8px' : '6px 10px', borderBottom: `1px solid ${C.line}`, flexWrap: 'nowrap', position: 'relative' }}>
        <span style={{ ...mono, color: C.gold, fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase' }}>terminal</span>
        <span data-term-note="1" style={{ ...mono, fontSize: '11px', color: C.faint, flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{note || (narrow ? '' : 'select to copy · ▸ terminal on a code block types it in')}</span>
        <button type="button" data-term="copy" onMouseDown={e => e.preventDefault()} onClick={copySel} style={press} title="Copy what you selected in the terminal (works in Safari and Chrome)">{narrow ? 'copy' : 'copy selection'}</button>
        <button type="button" data-term="hide" onClick={onHide} style={{ ...press, color: C.gold, borderColor: C.gold }} title="Fold it into a bar under the tools row; the shell, its scrollback and its folder stay (Ctrl+`)">hide</button>
        <button type="button" data-term="full" onClick={() => setFull(x => !x)} style={press} title={full ? 'Back (Escape, outside the shell)' : 'The terminal alone, the whole screen'}>{full ? 'exit full' : 'full screen'}</button>
        <button type="button" data-term="more" onClick={() => setMenu(m => !m)} style={press} aria-label="more" title="More: open in its own tab, close the window">···</button>
        {menu && (
          <div style={{ position: 'absolute', right: '10px', top: '100%', zIndex: 20, marginTop: '4px', backgroundColor: C.card, border: `1px solid ${C.line}`, borderRadius: '8px', padding: '6px', display: 'flex', flexDirection: 'column', gap: '4px', boxShadow: '0 4px 18px rgba(0,0,0,0.45)' }}>
            <a href="/claude/" target="_blank" rel="noreferrer" onClick={() => setMenu(false)} style={{ ...mono, fontSize: '11px', color: C.dim, padding: '4px 8px', textDecoration: 'none' }}>open in its own tab</a>
            <a data-term="close" onClick={() => { setMenu(false); onClose() }} title="Disconnects this window. The shell on the box keeps running in its tmux session and comes back on the next open; type exit in it to end it."
               style={{ ...mono, fontSize: '11px', color: C.faint, padding: '4px 8px', cursor: 'pointer' }}>close the window</a>
          </div>
        )}
      </div>
      {door === false ? (
        <p style={{ padding: '16px', fontSize: '14px', color: C.dim, margin: 0 }}>The terminal door is not installed on this brain. It comes with CC: bash scripts/cc/install.sh on the box (docs/CC.md).</p>
      ) : (
        <iframe ref={frameRef} src="/claude/" title="Terminal" onLoad={watch} tabIndex={hidden ? -1 : 0}
                style={{ flex: 1, minHeight: 0, width: '100%', border: 0, backgroundColor: C.brain, pointerEvents: drag ? 'none' : 'auto' }} />
      )}
    </div>
  )
}
// The folded terminal: one line under the tools row, one press brings the same shell back.
function TermBar({ onShow, onClose }) {
  const [menu, setMenu] = useState(false)
  return (
    <div data-term-bar="1" style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '3px 8px', marginBottom: '6px', border: `1px solid ${C.line}`, borderRadius: '8px', position: 'relative', flexShrink: 0 }}>
      <a onClick={onShow} title="Bring the terminal back: the same shell, scrollback and folder (Ctrl+`)"
         style={{ ...mono, fontSize: '11px', color: C.gold, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '7px', flex: 1, letterSpacing: '0.08em' }}>
        <span style={{ width: '7px', height: '7px', borderRadius: '50%', backgroundColor: C.gold, display: 'inline-block' }} />
        terminal · running ▸
      </a>
      <a onClick={() => setMenu(m => !m)} aria-label="more" title="More: close the window" style={{ ...mono, fontSize: '11px', color: C.faint, cursor: 'pointer', padding: '0 4px' }}>···</a>
      {menu && (
        <div style={{ position: 'absolute', right: '6px', top: '100%', zIndex: 20, marginTop: '4px', backgroundColor: C.card, border: `1px solid ${C.line}`, borderRadius: '8px', padding: '6px', boxShadow: '0 4px 18px rgba(0,0,0,0.45)' }}>
          <a data-term="close" onClick={() => { setMenu(false); onClose() }} title="Disconnects this window. The shell on the box keeps running in its tmux session and comes back on the next open; type exit in it to end it."
             style={{ ...mono, fontSize: '11px', color: C.faint, padding: '4px 8px', cursor: 'pointer', display: 'block' }}>close the window</a>
        </div>
      )}
    </div>
  )
}

function FirstRun({ steps, onOpen, lang }) {
  // The first-use steps as sentences from the brain, on the home screen (D54). The
  // reasoner sign-in card covers the key step, so it is not repeated here.
  const rows = (steps || []).filter(s => s.key !== 'key')
  if (rows.length === 0) return null
  return (
    <div style={{ margin: '0 0 16px 0' }}>
      {rows.map(s => (
        <p key={s.key} style={{ margin: '0 0 6px 0', color: s.done ? C.faint : C.dim, fontSize: '14px', lineHeight: 1.6 }}>
          {s.done ? '\u2713 ' : ''}{stepLabel(lang, s)}{!s.done && stepSub(lang, s) ? `. ${stepSub(lang, s)}` : ''}
          {!s.done && s.href ? <> <a onClick={() => onOpen({ route: s.href, title: s.cta || s.label })} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>{s.cta || 'open'}</a></> : null}
        </p>
      ))}
    </div>
  )
}

function SignIn({ onDone, onRecheck, health, onOpenPane }) {
  const [state, setState] = useState({ phase: 'idle' })
  const [code, setCode] = useState('')
  const [method, setMethod] = useState(null)
  const [apiKey, setApiKey] = useState('')
  const [apiErr, setApiErr] = useState(null)
  const timer = useRef(null)

  async function useKey() {
    setApiErr(null)
    try {
      const r = await fetch('/cc/login/apikey', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: apiKey.trim() }) })
      const d = await r.json().catch(() => ({}))
      if (r.ok && d.ok) { setApiKey(''); onDone() } else setApiErr(d.error || 'the key was not accepted')
    } catch { setApiErr('the bridge did not answer') }
  }

  const poll = async () => {
    try {
      const r = await fetch('/cc/login/state', { cache: 'no-store' })
      const s = await r.json()
      setState(s)
      if (s.phase === 'done' || s.loggedIn) { stop(); onDone() }
      if (s.phase === 'error') stop()
    } catch { /* keep polling */ }
  }
  const stop = () => { if (timer.current) { clearInterval(timer.current); timer.current = null } }
  useEffect(() => () => stop(), [])

  async function start(m) {
    setMethod(m); setCode('')
    setState({ phase: 'starting' })
    await fetch('/cc/login/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ method: m }) })
    stop(); timer.current = setInterval(poll, 1500)
  }
  async function finish() {
    if (!code.trim()) return
    await fetch('/cc/login/code', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: code.trim() }) })
    setState(s => ({ ...s, phase: 'code_sent' }))
  }

  const busy = state.phase === 'starting' || state.phase === 'code_sent'
  return (
    <div style={{ padding: '22px 24px', backgroundColor: C.card, border: `1px solid ${C.line}`, borderRadius: '12px', marginBottom: '16px' }}>
      <p style={{ ...mono, color: C.gold, fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: '0 0 6px 0' }}>connect</p>
      <h2 style={{ fontSize: '20px', color: C.ink, margin: '0 0 8px 0', fontWeight: 600 }}>Give your brain a reasoner</h2>
      <p style={{ color: C.dim, fontSize: '14px', lineHeight: 1.6, margin: '0 0 16px 0' }}>
        This brain thinks with a reasoner that runs on your own server. It needs your own account, once.
        Your credentials stay on your server; this brain never sees your password.
      </p>

      {(state.phase === 'idle' || state.phase === 'error') && (
        <>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap', marginBottom: '12px' }}>
            <input value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="paste your Anthropic API key (sk-ant-…)" type="password"
                   style={{ flex: '1 1 280px', padding: '10px 12px', borderRadius: '10px', backgroundColor: C.brain, color: C.ink, border: `1px solid ${C.line}`, ...mono, fontSize: '13px', outline: 'none' }} />
            <Btn primary onClick={useKey} disabled={!apiKey.trim()}>Use this key</Btn>
          </div>
          <p style={{ color: C.faint, fontSize: '12px', lineHeight: 1.6, margin: '0 0 12px 0' }}>
            The key is stored on your server only and billed to your own account. Get one at console.anthropic.com.
          </p>
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'center' }}>
            {health && health.signin_proxy ? (
              <>
                <Btn onClick={() => start('claudeai')}>Sign in with a Claude subscription</Btn>
                <Btn onClick={() => start('console')}>Sign in with an Anthropic Console account</Btn>
              </>
            ) : (
              <Btn onClick={() => onOpenPane && onOpenPane({ route: '/claude/?arg=login', title: 'Sign in' })}>Sign in with a Claude subscription</Btn>
            )}
            {/* only while Codex is installed and not signed in: a second device login drops the first (2026-11-07, Alexander) */}
            {codexCanSignIn(health && health.codex) && (
              <Btn onClick={() => onOpenPane && onOpenPane(CODEX_LOGIN)} title="the Codex seat; OpenAI's own device-code sign-in in the panel beside this one">Sign in with ChatGPT</Btn>
            )}
            <Btn onClick={onRecheck} title="look again whether Claude or Codex is signed in">recheck</Btn>
          </div>
          <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '8px 0 0 0' }}>
            {codexWords(health && health.codex)}. Either one is enough: sign in with Claude or with ChatGPT, and the chat opens. With only ChatGPT, every thread starts on Codex.
          </p>
          {health && health.codex && !health.codex.installed && (
            <p style={{ color: C.faint, fontSize: '12px', lineHeight: 1.6, margin: '8px 0 0 0' }}>
              {codexMissing(health.codex)}
            </p>
          )}
          {health && health.codex && !health.codex.installed && <div style={{ marginTop: '8px' }}><AskOperator kind="codex-install" words={CODEX_ASK} /></div>}
          {!(health && health.signin_proxy) && (
            <p style={{ color: C.faint, fontSize: '12px', lineHeight: 1.6, margin: '10px 0 0 0' }}>
              A subscription signs in through the provider's own flow, in a panel beside this one: open the link it shows, sign in, paste the code where it asks. Nothing about your account passes through this page; when it says signed in, close the panel; this page looks again when it closes, or press recheck.
            </p>
          )}
          {apiErr && <p style={{ color: '#d08a7a', fontSize: '13px', margin: '10px 0 0 0' }}>{apiErr}</p>}
        </>
      )}

      {state.phase === 'starting' && (
        <p style={{ color: C.dim, fontSize: '13px', fontStyle: 'italic', margin: '8px 0 0 0' }}>preparing the sign-in link…</p>
      )}

      {(state.phase === 'url' || state.phase === 'code_sent') && state.url && (
        <div style={{ marginTop: '6px' }}>
          <ol style={{ color: C.dim, fontSize: '14px', lineHeight: 1.7, paddingLeft: '20px', margin: '0 0 12px 0' }}>
            <li>Open the sign-in page and log in to your account.
              <div style={{ margin: '8px 0' }}>
                <a href={state.url} target="_blank" rel="noreferrer"
                   style={{ display: 'inline-block', padding: '10px 16px', borderRadius: '10px', backgroundColor: C.gold, color: C.onAccent, fontWeight: 600, textDecoration: 'none', fontSize: '14px' }}>
                  Open the sign-in page
                </a>
              </div>
            </li>
            <li>It shows a code. Paste it here and press Finish.</li>
          </ol>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            <input value={code} onChange={e => setCode(e.target.value)} placeholder="paste the code" disabled={state.phase === 'code_sent'}
                   style={{ flex: '1 1 260px', padding: '10px 12px', borderRadius: '10px', backgroundColor: C.brain, color: C.ink, border: `1px solid ${C.line}`, ...mono, fontSize: '13px', outline: 'none' }} />
            <Btn primary onClick={finish} disabled={!code.trim() || state.phase === 'code_sent'}>Finish</Btn>
          </div>
          {state.phase === 'code_sent' && (
            <p style={{ color: C.dim, fontSize: '13px', fontStyle: 'italic', margin: '10px 0 0 0' }}>checking the sign-in…</p>
          )}
        </div>
      )}

      {state.phase === 'error' && (
        <p style={{ color: '#d08a7a', fontSize: '13px', margin: '12px 0 0 0' }}>
          {state.error || 'The sign-in did not complete.'} Try again, or use the terminal at <a href="/claude/" target="_blank" rel="noreferrer" style={{ color: C.gold }}>/claude/</a>.
        </p>
      )}
      {busy && state.tail && !state.url && (
        <pre style={{ ...mono, color: C.faint, fontSize: '11px', whiteSpace: 'pre-wrap', margin: '12px 0 0 0', maxHeight: '90px', overflow: 'hidden' }}>{state.tail.slice(-300)}</pre>
      )}
      <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '14px 0 0 0' }}>
        {method === 'console' ? 'billed per use to your own Console account' : method === 'claudeai' ? 'uses your own subscription; this is your account on your server' : 'your own key or your own subscription; nothing is ours'}
        {health && health.reasoner ? ` · ${health.reasoner}` : ''}
      </p>
    </div>
  )
}

// Press, do not drag (2026-10-09). A message's rendered text nodes, flattened to one string with a
// "\n" where one block ends and the next begins, plus where each node sits in that string. Read-only:
// nothing here changes the DOM React owns; the underline is a CSS highlight over a Range.
const PICK_BLOCK = 'p,li,h1,h2,h3,h4,h5,h6,blockquote,td,th,pre,tr'
function flattenText(root) {
  const nodes = [], segs = []
  let text = '', prev = null
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement && n.parentElement.closest('button,textarea,style,script,[data-nopick]') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  })
  let n
  while ((n = w.nextNode())) {
    const v = n.nodeValue
    if (!v) continue
    const b = (n.parentElement && n.parentElement.closest(PICK_BLOCK)) || root
    if (prev && b !== prev) text += '\n'
    segs.push({ start: text.length, len: v.length }); nodes.push(n); text += v; prev = b
  }
  return { text, nodes, segs }
}
// where a click landed: { node, offset } in a text node, or null
function caretAt(x, y) {
  try {
    if (document.caretPositionFromPoint) { const c = document.caretPositionFromPoint(x, y); if (c && c.offsetNode) return { node: c.offsetNode, offset: c.offset } }
    if (document.caretRangeFromPoint) { const r = document.caretRangeFromPoint(x, y); if (r) return { node: r.startContainer, offset: r.startOffset } }
  } catch {}
  return null
}
const HL_OK = () => { try { return !!(window.CSS && CSS.highlights && window.Highlight) } catch { return false } }

function CC() {
  const [turns, setTurns] = useState([])       // { who: 'me' | 'brain', text, ms, error }
  const [draft, setDraft] = useState('')
  const surfacesRef = useRef([])                    // the surfaces register (GET /cc/surfaces, SURFACES-1 2026-11-24)
  const [surfHit, setSurfHit] = useState(null)      // {turn, i}: the pad a number key just pressed, for its flash
  const [files, setFiles] = useState([])            // attachments chosen for the next message
  const [thoughts, setThoughts] = useState(false)   // just thoughts: what is sent is filed to the memo tape, not acted on (2026-10-24)
  const [attaching, setAttaching] = useState(0)     // files uploading for the message just sent (2026-10-22)
  const [attachProg, setAttachProg] = useState('')  // "412 of 640 MB" while a big file goes up in pieces (VIDEO-DOOR-1)
  const sendingRef = useRef(false)                  // one press, one message: set while a send hands off
  const autoAskRef = useRef(null)                   // ?ask= from the brain's own pages: sent once the console is up (2026-11-13)
  // ?continue=<conversation document> (MOVE-IN-2, 2026-11-16): a new thread seeded with an imported
  // conversation (title, summary, last turns, GET /documents/chats/continue). From the brain's own pages
  // it is sent on arrival; from anywhere else, or when the import's scan flagged it, it only prefills.
  const [contSeed, setContSeed] = useState(null)
  // Margin remarks (2026-09-28): select a span in one of the brain's messages, a note opens in the
  // right margin anchored to that message (below it on a narrow screen), typed at leisure, kept
  // per thread in this browser, and sent with the next message as a structured block: which
  // message, the exact span, the remark. Replaces retyping quotes into the composer.
  const [notes, setNotes] = useState([])            // { id, turn, quote, text }
  const [pick, setPick] = useState(null)            // a selection waiting for its "remark" button: { turn, quote, x, y }
  const spanRef = useRef(null)                  // the pressed span: { turn, bubble, anchor, level }
  const downRef = useRef(null)                  // where the mouse went down, and whether text was already selected
  const [room, setRoom] = useState(false)           // is there a margin to the right of the column?
  const notesKeyRef = useRef('cc.notes.new')
  const [jobs, setJobs] = useState([])              // recent jobs on the box (cc-job)
  // Finished jobs of other conversations (2026-10-11): shown once in a strip under the conversation,
  // never as a tile here. Dismissed ids are kept in this browser (cc.jobs.hidden).
  const [otherJobs, setOtherJobs] = useState([])
  const [hiddenJobs, setHiddenJobs] = useState(() => { try { return JSON.parse(localStorage.getItem('cc.jobs.hidden') || '[]') } catch { return [] } })
  const hideJob = (item) => {
    if (dismissAction(item) === 'seen') { fetch('/cc/jobs/seen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: item.id }) }).catch(() => {}) }
    setHiddenJobs(h => { const n = [...h.filter(x => x !== item.id), item.id].slice(-200); try { localStorage.setItem('cc.jobs.hidden', JSON.stringify(n)) } catch {} return n })
    setOtherJobs(o => o.filter(j => j.id !== item.id))
  }
  const [latest, setLatest] = useState([])          // the newest files the brain made, shown above the composer
  const loadLatest = () => fetch('/cc/files/recent', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => { if (d) setLatest((d.recent || []).slice(0, 4)) }).catch(() => {})
  const fileRef = useRef(null)
  const [busy, setBusy] = useState(false)
  // The state line (2026-09-29): "is it working right now?" answered above the composer and in the
  // tab title: a dot, how long the thread shown has been answering, its step count and last step.
  const [busySince, setBusySince] = useState(null)
  const [tick, setTick] = useState(0)
  // The bridge's own answer to "is it working" (2026-10-09): polled every 2.5 s for the thread shown.
  // `busy` alone is what THIS page started or follows; a turn started elsewhere (another tab, a pane,
  // Telegram, a queued message that just began) or a stream a proxy cut left the line saying idle
  // while the bridge refused the next message. The line, the dot and the composer read `active`.
  const [srv, setSrv] = useState(null)                // { running, run:{seconds,steps,agents,last}, queue:[{id,message}], jobs_running:[{id,title,started}] }
  const srvAtRef = useRef(0)
  const pollRef = useRef(null)
  const srvRunning = !!(srv && srv.running)
  const active = busy || srvRunning
  useEffect(() => { if (!active) { setBusySince(null); return } setBusySince(Date.now()); const t = setInterval(() => setTick(x => x + 1), 1000); return () => clearInterval(t) }, [active])
  useEffect(() => { try { document.title = (active ? '● ' : '') + 'CC · BrainFoundry' } catch {} }, [active])
  const fmtElapsed = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s` }
  // The brain speaks (2026-09-23): when the bridge has a voice, answers are read aloud as
  // they finish while this is on. Remembered per browser. One player at a time.
  const [speak, setSpeak] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const audioRef = useRef(null)
  const sayRef = useRef(0)
  const speechQ = useRef({ run: 0, items: [], playing: false })
  const spokenRef = useRef(0)
  const cueRef = useRef(null)   // the "thinking" cue: spoken when voice is on and no words have come after a few seconds (2026-09-29)
  useEffect(() => { try { setSpeak(localStorage.getItem('cc.speak') === '1') } catch {} }, [])
  const setSpeakSaved = (v) => { setSpeak(v); try { localStorage.setItem('cc.speak', v ? '1' : '0') } catch {} }
  const stopSpeaking = () => { sayRef.current++; if (speechQ.current) { speechQ.current.run++; speechQ.current.items = []; speechQ.current.playing = false } const a = audioRef.current; if (a) { try { a.pause() } catch {} audioRef.current = null } setSpeaking(false) }
  // Streamed speech (2026-09-26): while the answer is still arriving, each finished paragraph
  // (or a long enough run of sentences) is sent for speech at once and played in order, so
  // the brain starts talking a second or two after it starts writing, not after it finishes.
  const playUrl2 = (url) => new Promise((resolve) => {
    const a = new Audio(url)
    audioRef.current = a
    a.onended = () => resolve(true)
    a.onerror = () => resolve(false)
    a.play().catch(() => resolve(false))
  })
  const drainSpeech = async (run) => {
    const q = speechQ.current
    q.playing = true; setSpeaking(true)
    while (q.items.length && q.run === run) {
      const it = q.items.shift()
      const url = await it.p
      if (!url || q.run !== run) continue
      await playUrl2(url)
      URL.revokeObjectURL(url)
    }
    q.playing = false
    if (q.run === run) { audioRef.current = null; setSpeaking(false) }
  }
  const enqueueSpeech = (fragment) => {
    const f = (fragment || '').trim()
    if (!f) return
    const q = speechQ.current
    const p = fetch('/cc/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: f, part: 0 }) })
      .then(async r => (r.ok ? URL.createObjectURL(await r.blob()) : null)).catch(() => null)
    q.items.push({ p })
    if (!q.playing) drainSpeech(q.run)
  }
  // Given the text so far, speak what is complete beyond what was already spoken.
  const speakProgress = (full, final) => {
    let from = spokenRef.current
    if (from >= full.length) return
    const rest = full.slice(from)
    let cut = -1
    if (final) cut = rest.length
    else {
      const para = rest.lastIndexOf('\n\n')
      if (para > 40) cut = para
      else if (rest.length > 320) { const m = rest.slice(0, 320).lastIndexOf('. '); if (m > 60) cut = m + 1 }
    }
    if (cut <= 0) return
    // never cut inside a code block or a pane tag
    const piece = rest.slice(0, cut)
    if ((piece.split('```').length - 1) % 2 === 1 || (piece.includes('<pane>') && !piece.includes('</pane>'))) return
    spokenRef.current = from + cut
    enqueueSpeech(piece)
  }
  const say = async (text) => {
    // Speech arrives a part at a time: the first part plays while the next is fetched, so a
    // long answer starts within a couple of seconds instead of after the whole was made.
    if (!text) return
    stopSpeaking()
    const run = ++sayRef.current
    setSpeaking(true)
    const fetchPart = async (i) => {
      const r = await fetch('/cc/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, part: i }) })
      if (!r.ok) return null
      return { n: Number(r.headers.get('X-Speak-Parts') || 1), url: URL.createObjectURL(await r.blob()) }
    }
    const playUrl = (url) => new Promise((resolve) => {
      const a = new Audio(url)
      audioRef.current = a
      a.onended = () => resolve(true)
      a.onerror = () => resolve(false)
      a.play().catch(() => resolve(false))
    })
    try {
      let next = fetchPart(0)
      for (let i = 0; ; i++) {
        const cur = await next
        if (!cur || run !== sayRef.current) break
        if (i + 1 < cur.n) next = fetchPart(i + 1); else next = null
        await playUrl(cur.url)
        URL.revokeObjectURL(cur.url)
        if (!next || run !== sayRef.current) break
      }
    } catch {}
    if (run === sayRef.current) { audioRef.current = null; setSpeaking(false) }
  }
  const chooseVoice = async (name) => {
    const r = await fetch('/cc/voice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voice: name }) })
    const d = await r.json().catch(() => ({}))
    setTurns(t => [...t, { who: 'brain', text: r.ok ? `Voice on: ${d.voice}. Answers are read aloud from now; /voice off to stop.` : (d.error || 'not set'), error: !r.ok }])
    if (r.ok) { setSpeakSaved(true); say(`This is ${d.voice}. I will read your answers in this voice.`) }
    loadHealth()
  }
  const [showTools, setShowTools] = useState(false)
  // The footer is one line by default (2026-09-27: "I don't want to see all these things");
  // thread, tools, memory, hands, posture and the account sit behind "details".
  const [showDetails, setShowDetails] = useState(false)
  // The width of the conversation (2026-09-28): the column was capped at 860px whatever the screen.
  // Three widths, chosen from the footer, kept in this browser; the default stays 860.
  const WIDTHS = ['860px', '1180px', 'none']
  const [width, setWidth] = useState('860px')
  useEffect(() => { try { const w = localStorage.getItem('cc.width'); if (w && WIDTHS.includes(w)) setWidth(w) } catch {} }, [])
  // Layout the owner chose (2026-10-09): hide the title block or the hints, put the side pane left or right.
  // Saved in the browser; "reset layout" in the footer line clears all of it (and the pane width).
  const [hidden, setHidden] = useState({})           // { hero: true, hint: true }
  const [paneSide, setPaneSide] = useState('right')
  useEffect(() => { try { setHidden(JSON.parse(localStorage.getItem('cc.hidden') || '{}') || {}); if (localStorage.getItem('cc.paneSide') === 'left') setPaneSide('left') } catch {} }, [])
  // Reading density (2026-10-09): compact (default) or comfortable, a footer link, kept in this browser.
  const [density, setDensity] = useState('compact')
  useEffect(() => { try { if (localStorage.getItem('cc.density') === 'comfortable') setDensity('comfortable') } catch {} }, [])
  // Text size of the conversation (2026-10-12, memo 10-11 bit 3: "i keep reading it twice ... the ui for this is
  // too small"): 16 px by default (was 14), 18 or 14 on the footer link, kept in this browser under cc.text.
  const TEXTS = ['16px', '18px', '14px']
  const [textSize, setTextSize] = useState('16px')
  useEffect(() => { try { const t = localStorage.getItem('cc.text'); if (t && TEXTS.includes(t)) setTextSize(t) } catch {} }, [])
  const cycleText = () => setTextSize(t => { const n = TEXTS[(TEXTS.indexOf(t) + 1) % TEXTS.length]; try { if (n !== '16px') localStorage.setItem('cc.text', n); else localStorage.removeItem('cc.text') } catch {}; return n })
  const toggleDensity = () => setDensity(d => { const n = d === 'compact' ? 'comfortable' : 'compact'; try { if (n === 'comfortable') localStorage.setItem('cc.density', n); else localStorage.removeItem('cc.density') } catch {}; return n })
  // The title block shrinks to one slim line once the thread has more than two messages (more height
  // for the messages). "show title" is an explicit choice (cc.heroShow) and keeps the full title.
  const [heroShow, setHeroShow] = useState(false)
  useEffect(() => { try { if (localStorage.getItem('cc.heroShow') === '1') setHeroShow(true) } catch {} }, [])
  const setHeroPref = (v) => { setHeroShow(v); try { if (v) localStorage.setItem('cc.heroShow', '1'); else localStorage.removeItem('cc.heroShow') } catch {} }
  const hide = (k, v) => setHidden(h => { const n = { ...h, [k]: v }; if (!v) delete n[k]; try { localStorage.setItem('cc.hidden', JSON.stringify(n)) } catch {}; return n })
  // The quiet console (2026-11-06): with the footer hidden its lines fold behind one "···"; this unfolds them for now.
  const [footOpen, setFootOpen] = useState(false)
  const flipSide = () => setPaneSide(s => { const n = s === 'left' ? 'right' : 'left'; try { localStorage.setItem('cc.paneSide', n) } catch {}; return n })
  const resetLayout = () => { setHidden({}); setPaneSide('right'); setWidth('860px'); setDensity('compact'); setTextSize('16px'); setHeroShow(false); try { ['cc.hidden', 'cc.paneSide', 'cc.paneW', 'cc.width', 'cc.density', 'cc.text', 'cc.heroShow', 'cc.panes.layout'].forEach(k => localStorage.removeItem(k)) } catch {}; if (pane) { const p = pane; setPane(null); setTimeout(() => setPane(p), 0) } }
  const layoutChanged = Object.keys(hidden).length > 0 || paneSide === 'left'
  // The owner's layout file (2026-10-09), kept on the box by the bridge (GET /cc/layout). A layout the
  // browser has not applied yet is applied once: it is written into the keys above and the states are
  // set, so dragging, hiding and the font picker still work afterwards and stay in this browser until
  // "save layout" writes them back to the file. Colours, zoom and weight are applied in _app.js.
  const [layoutBase, setLayoutBase] = useState(null)
  // the pages behind the decisions and tape surfaces, when this brain has them (GET /cc/layout pages, 2026-11-13)
  const [surfacePages, setSurfacePages] = useState({})
  const [doors, setDoors] = useState(null)
  const doorsView = !!(layoutBase && layoutBase.view === 'doors')
  const [layoutNote, setLayoutNote] = useState('')
  // the console's own words (2026-11-12): the bridge's lang key beside the layout, English when unset
  const [lang, setLang] = useState('en')
  const W = words(lang)
  // the quiet home (PARENTS-HOME-1, 2026-11-15): the owner's first asks, from <desk>/week/asks.json
  const quietHome = isQuiet(layoutBase)
  const [asks, setAsks] = useState([])
  // the first sign-in order (SWITCH-1, 2026-11-16): once on a member brain's quiet home, state on the bridge
  const [signinOrder, setSigninOrder] = useState(null)
  // a start pressed before the sign-in (MEMBERS-14 2026-11-23: MEMBERS-13 saw every one fail with an English error):
  // kept here and in this browser for 30 minutes, the sign-in screen says so, and it is sent once a reasoner is in
  const [pendingStart, setPendingStartState] = useState(null)
  const setPendingStart = (t) => {
    setPendingStartState(t)
    try { if (t) localStorage.setItem('cc.pendingStart', JSON.stringify({ text: t, at: Date.now() })); else localStorage.removeItem('cc.pendingStart') } catch {}
  }
  useEffect(() => {
    try {
      const p = JSON.parse(localStorage.getItem('cc.pendingStart') || 'null')
      if (p && typeof p.text === 'string' && Date.now() - (p.at || 0) < 30 * 60 * 1000) setPendingStartState(p.text)
      else localStorage.removeItem('cc.pendingStart')
    } catch {}
  }, [])
  useEffect(() => {
    if (!quietHome) return
    fetch('/cc/first-run', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null).then(j => { if (j) setSigninOrder(j) })
  }, [quietHome])
  const [startLabel, setStartLabel] = useState(null)
  // the address as it arrived: the home's ?threads=1 is dropped from it before the layout answers (NAV-1)
  const firstSearch = useRef(typeof window !== 'undefined' ? window.location.search : '')
  useEffect(() => {
    let on = true
    fetch('/cc/layout', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => {
      if (on && d && d.lang) setLang(d.lang)
      if (on && d && d.pages) setSurfacePages(d.pages)
      if (!on || !d || !d.layout) return
      setLayoutBase(d.layout)
      // the start pane (2026-11-04): a brain app or screen beside the conversation, on the bare console page only.
      // MEMBER-SCREEN-2 (2026-11-27): a member's quiet home opens on it every time, covering the console; the
      // chat is its close. It runs before the applied-layout check below, which used to end here on every load
      // after the first in a browser, so a member's start page never opened again. ?start=1 is the menu's entry.
      try {
        const how = startOpens(d.layout, firstSearch.current)
        if (how) openPane({ route: d.layout.start, title: d.layout.start.split('/').pop(), cover: how === 'cover' })
        const q = new URLSearchParams(window.location.search)
        if (q.has('start')) { const u = new URL(window.location.href); u.searchParams.delete('start'); window.history.replaceState(window.history.state, '', u.href) }
      } catch {}
      let seen = null
      try { seen = localStorage.getItem('cc.layout.applied') } catch {}
      const st = stamp(d.layout)
      if (seen === st) return
      const plan = localPlan(d.layout)
      try {
        Object.keys(plan.set).forEach(k => localStorage.setItem(k, plan.set[k]))
        plan.remove.forEach(k => localStorage.removeItem(k))
        localStorage.setItem('cc.layout.applied', st)
      } catch {}
      try { setHidden(JSON.parse(plan.set['cc.hidden'] || '{}')) } catch {}
      setPaneSide(plan.set['cc.paneSide'] === 'left' ? 'left' : 'right')
      setWidth(plan.set['cc.width'] || '860px')
      setDensity(plan.set['cc.density'] === 'comfortable' ? 'comfortable' : 'compact')
      setTextSize(plan.set['cc.text'] || '16px')
      setFont(plan.set['cc.font'] || '')
      setSpeak(plan.set['cc.speak'] === '1'); setHandsfree(plan.set['cc.handsfree'] === '1')
      // the default view: once per browser session, only from the bare console page
      try {
        const q = new URLSearchParams(window.location.search)
        if (d.layout.view !== 'talk' && d.layout.view !== 'doors' && !q.has('pane') && !q.has('thread') && !sessionStorage.getItem('cc.layout.view')) {
          sessionStorage.setItem('cc.layout.view', '1')
          window.location.href = d.layout.view === 'gallery' ? '/gallery' : '/panes'
        }
      } catch {}
    }).catch(() => {})
    return () => { on = false }
  }, [])
  const saveLayout = async () => {
    let lay
    try { lay = capture(k => localStorage.getItem(k), layoutBase) } catch { return }
    try {
      const r = await fetch('/cc/layout/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ layout: lay }) })
      const d = await r.json().catch(() => ({}))
      if (r.ok && d.layout) { setLayoutBase(d.layout); try { localStorage.setItem('cc.layout.applied', stamp(d.layout)) } catch {}; setLayoutNote('layout saved') }
      else setLayoutNote(d.error || 'could not save the layout')
    } catch { setLayoutNote('could not save the layout') }
    setTimeout(() => setLayoutNote(''), 4000)
  }
  const cycleWidth = () => { const w = WIDTHS[(WIDTHS.indexOf(width) + 1) % WIDTHS.length]; setWidth(w); try { localStorage.setItem('cc.width', w) } catch {} }
  // The font of the conversation (2026-09-30): the Chat tab's six fonts, offered under "details";
  // each row of the picker is drawn in its own font, so the choice is seen before it is made.
  // Kept in this browser under cc.font; the default stays the theme's display font.
  const FONTS = [
    { value: 'system', label: 'System sans', family: 'system-ui, -apple-system, sans-serif' },
    { value: 'inter', label: 'Inter', family: '"Inter", system-ui, sans-serif' },
    { value: 'lora', label: 'Lora', family: 'Lora, Georgia, serif' },
    { value: 'crimson', label: 'Crimson Pro', family: '"Crimson Pro", Georgia, serif' },
    { value: 'dm-mono', label: 'DM Mono', family: '"DM Mono", ui-monospace, monospace' },
    { value: 'jetbrains', label: 'JetBrains Mono', family: '"JetBrains Mono", ui-monospace, monospace' },
  ]
  const [font, setFont] = useState('')
  const [showFonts, setShowFonts] = useState(false)
  useEffect(() => { try { const f = localStorage.getItem('cc.font'); if (f && FONTS.some(x => x.value === f)) setFont(f) } catch {} }, [])
  const setFontSaved = (v) => { setFont(v); setShowFonts(false); try { if (v) localStorage.setItem('cc.font', v); else localStorage.removeItem('cc.font') } catch {} }
  const fontPick = FONTS.find(x => x.value === font)
  // The console default skin and font (SKIN-3), as the tool line shows them; another tab changing the default
  // reaches here through lib/skin.js (storage event, then bf-skin).
  const [defaults, setDefaults] = useState({ skin: 'gold', font: 'system' })
  useEffect(() => { const on = () => setDefaults({ skin: consoleTheme(), font: consoleFont() }); on(); window.addEventListener('bf-skin', on); return () => window.removeEventListener('bf-skin', on) }, [])
  // the default font: the console's, and the conversation font of this browser cleared so it follows the default
  const pickFont = (v) => { setSkinFont(v, document.documentElement); setFontSaved('') }
  const pickDefaultSkin = (t) => setConsoleTheme(t, document.documentElement)
  // SKIN-4: "this thread" every time a page opens or another thread shows; "default" lasts only while it is on
  // screen. SKIN-3 remembered it in the browser, so once set, a press in any thread changed every thread without
  // its own skin (hbar 2026-11-24: changing one thread's colour changed other threads).
  const [skinScope, setSkinScope] = useState('thread')
  // The technical surface's warnings, one line in the footer (2026-09-24): the api's view
  // (disk, memory, load, containers, backups) and the host's (failed services, units).
  const [sysWarn, setSysWarn] = useState([])
  useEffect(() => {
    let on = true
    const load = async () => {
      const out = []
      try { const r = await fetch('/api/bf/admin/system'); if (r.ok) { const d = await r.json(); out.push(...(d.warnings || [])) } } catch {}
      try { const r = await fetch('/cc/system'); if (r.ok) { const d = await r.json(); out.push(...(d.warnings || [])) } } catch {}
      if (on) setSysWarn(out)
    }
    load(); const t = setInterval(load, 300000)
    return () => { on = false; clearInterval(t) }
  }, [])
  const queueRef = useRef([])                      // messages typed while a NEW thread's first turn runs (it has no id to queue on yet): [{ qid, text }]
  const sendRef = useRef(null)
  const chooseRef = useRef(null)
  const switchRef = useRef(null)
  const [health, setHealth] = useState(null)   // null unknown, false down, object ok
  const [opened, setOpened] = useState(false)    // the first health answer has set the thread (PANES-FIX-1)
  const activity = useActivity()                // the activity lights (2026-10-25): /cc/activity every 5 s while visible
  const lightOf = (brain) => (activity && activity.threads && activity.threads[brain]) || null
  const [usage, setUsage] = useState(null)        // today's totals for the footer (2026-09-29; declared 2026-10-01, the footer read it undeclared and crashed under details)
  const [pending, setPending] = useState([])    // permits proposed earlier, still waiting (survive reload)
  const [auto, setAuto] = useState([])          // actions the owner allowed to run without a card
  const [showAuto, setShowAuto] = useState(false)
  const [pane, setPane] = useState(null)         // a summoned surface beside the conversation (D54)
  // The terminal dock (TERM-PANE-1): null off, 'open', or 'hidden' (folded to the bar, the shell kept). Kept per window
  // (each side-by-side slot its own) for the tab's life, so a reload comes back to the same state.
  const [term, setTerm] = useState(null)
  const [termFeed, setTermFeed] = useState({ n: 0, text: '' })
  const [termFrac, setTermFrac] = useState(0.5)
  const [termDoor, setTermDoor] = useState(false)
  const [winW, setWinW] = useState(1440)
  const colRef = useRef(null)
  useEffect(() => {
    let k = termKey(null)
    try { k = termKey(new URLSearchParams(window.location.search).get('pane')) } catch {}
    try { const v = readState(sessionStorage.getItem(k)); if (v) setTerm(v) } catch {}
    // a phone's composer is tall: the terminal starts a little under half there, so the answer above stays readable
    try { const f = parseFloat(localStorage.getItem('cc.termFrac') || ''); if (f) setTermFrac(clampFrac(f)); else if (window.innerWidth < 600) setTermFrac(0.42) } catch {}
    fetch('/claude/', { method: 'HEAD', cache: 'no-store' }).then(r => setTermDoor(!!r.ok)).catch(() => setTermDoor(false))
    const f = () => setWinW(window.innerWidth)
    f(); window.addEventListener('resize', f)
    // a code block's "run in terminal": open (or unfold) the dock and type the words in, never Enter
    const onType = (e) => { const t = forTerminal(e.detail); if (!t) return; setTerm('open'); setTermFeed(x => ({ n: x.n + 1, text: t })) }
    window.addEventListener('cc-term-type', onType)
    return () => { window.removeEventListener('resize', f); window.removeEventListener('cc-term-type', onType) }
  }, [])
  useEffect(() => {
    let k = termKey(null)
    try { k = termKey(new URLSearchParams(window.location.search).get('pane')) } catch {}
    try { if (term) sessionStorage.setItem(k, term); else sessionStorage.removeItem(k) } catch {}
  }, [term])
  const onTermFrac = (f, keep) => { setTermFrac(f); if (keep) { try { localStorage.setItem('cc.termFrac', String(f)) } catch {} } }
  const paneRoute = pane && pane.route
  // The private usage log (USAGE-1): every pane that opens, by its route without the query.
  useEffect(() => { if (paneRoute) press('pane', routeName(paneRoute), curRef.current) }, [paneRoute])
  const [firstRun, setFirstRun] = useState(null) // first-use steps from the api, until complete
  const [threads, setThreads] = useState([])       // CC threads the brain remembers
  const [showThreads, setShowThreads] = useState(false)
  const [threadQuery, setThreadQuery] = useState('')
  const threadQueryRef = useRef('')
  const threadRequest = useRef(0)
  const [threadSearchError, setThreadSearchError] = useState('')
  const [threadSearching, setThreadSearching] = useState(false)
  useEffect(() => {
    threadQueryRef.current = threadQuery
    if (!showThreads && !(pane && pane.route === '#threads')) return
    const timer = setTimeout(() => loadThreads(), 300)
    return () => clearTimeout(timer)
  }, [threadQuery, showThreads, pane])
  // The shape of threads (2026-09-30): pinned on top, then day groups; rename, pin, archive on
  // each row; archived ones hidden until "show". `renaming` is the brain id whose title is an
  // input right now ('header' for the line under the page title).
  const [archivedCount, setArchivedCount] = useState(0)
  // THREADS-1 (2026-11-18): `showArchived` is the archive view: the archived threads alone (?archived=only),
  // grouped by week, searchable the same way; a thread quiet for three days moves there by itself (the bridge).
  const [showArchived, setShowArchived] = useState(false)
  const [legendOpen, setLegendOpen] = useState(false)
  // Thread verdicts (2026-10-12): the central thread rules each thread in the world file
  // ops/threads/verdicts.tsv; the bridge merges verdict, verdict_date, verdict_note into each row.
  // A finished one (done, let go, folded, superseded) is dimmed and hidden while "hide finished"
  // is on (remembered in localStorage); "continue" gets an accent tag; hover on the tag shows the note.
  const [hideFinished, setHideFinished] = useState(() => { try { return localStorage.getItem('cc.threads.hideFinished') !== '0' } catch { return true } })
  const toggleHideFinished = () => setHideFinished(h => { try { localStorage.setItem('cc.threads.hideFinished', h ? '0' : '1') } catch {}; return !h })
  const FINISHED = { done: 1, 'let-go': 1, fold: 1, superseded: 1 }
  const verdictTag = (th) => {
    const v = th.verdict
    if (!v) return null
    if (v === 'done') return 'done' + (th.verdict_date ? ' ' + String(th.verdict_date).slice(5, 10) : '')
    return { 'let-go': 'let go', fold: 'folded', superseded: 'superseded', continue: 'continue', keep: 'keep' }[v] || v
  }
  const showArchivedRef = useRef(false)
  const [renaming, setRenaming] = useState(null)
  const [renameVal, setRenameVal] = useState('')
  const endRef = useRef(null)
  const boxRef = useRef(null)
  const freshRef = useRef(false)   // the next message must start a new thread, whatever happened to /cc/new
  // Several conversations at once (2026-09-28). `cur` is the thread this page shows (a brain
  // session id, or a temporary key while a new thread's first turn runs). A stream updates the
  // page only while its thread is the one shown; switching away detaches it, switching back
  // attaches through /cc/live, which replays the whole turn so far. `running` is what this
  // browser knows to be answering, by thread key.
  const [cur, setCur] = useState(null)
  const curRef = useRef(null)
  // Telegram on the laptop (2026-10-12): the bridge marks the threads the phone is in (`telegram`
  // on each row). A Telegram thread that moved since this page last saw one (localStorage
  // cc.telegram.seen) is announced in a strip above the conversation, with "open"; and the thread
  // shown reloads its turns when the 20 s list says it moved while nothing was answering here.
  const [tgNews, setTgNews] = useState(null)   // { brain, title, last } the strip announces, or null
  const threadLastRef = useRef({})             // brain -> `last` this page has shown; null = adopt the next one without a reload
  // Side by side (2026-10-06): /panes tiles this page in iframes, each opened as
  // /cc?pane=<n>&thread=<brain id | new>. A pane holds its own thread: it never moves the
  // box's current thread (no /cc/threads/switch, no /cc/new), so panes do not pull each other.
  const paneModeRef = useRef(null)
  const [paneMode, setPaneMode] = useState(null)
  const [paneBig, setPaneBig] = useState(false)   // /systems says this pane is in focus ('cc-pane-focus', PANES-FOCUS-1)
  const [paneDone, setPaneDone] = useState([])     // /systems: the system's three newest finished lines ('cc-pane-done', SYSTEMS-PAGES-1)
  // Reading space in a pane (2026-10-06): the stream is the pane. The pane's title bar on /panes
  // carries the title, the state and the one menu; this page tells it its state and takes its
  // commands (export, details). The rows of links under the composer open only with "details".
  const [paneDetails, setPaneDetails] = useState(false)
  const exportRef = useRef(null)
  const runningRef = useRef({})
  const [hist, setHist] = useState(null)   // { key, state: reading | again | failed | ready, why, wait } (COLUMN-1)
  const histReady = useRef(null)           // the thread whose record has been read once
  const histRequest = useRef(0)
  const histTimer = useRef(null)
  const runIdRef = useRef({})     // thread key -> run id from the stream's 'begin', to re-follow a broken stream
  const showThread = (key) => {
    curRef.current = key; setCur(key); setBusy(!!runningRef.current[key])
    // the address carries the thread shown, so a reload stays in it while a bare open starts a new one (2026-11-04)
    if (!paneModeRef.current) {
      try {
        const u = new URL(window.location.href)
        if (key && !String(key).startsWith('new:')) u.searchParams.set('thread', key); else u.searchParams.delete('thread')
        if (u.href !== window.location.href) window.history.replaceState(window.history.state, '', u.href)
      } catch {}
    }
    // a pane on /panes tells its host which thread it shows, so the layout survives a reload
    if (paneModeRef.current && key && !String(key).startsWith('new:')) { try { window.parent.postMessage({ type: 'cc-pane-thread', pane: paneModeRef.current, thread: key }, window.location.origin) } catch {} }
  }
  // INLINE-1 (2026-11-23): the typing box keeps its draft per thread across a reload or a crash
  // (localStorage cc.draft.<thread>, cleared when the box empties on send). A brand new conversation's
  // draft moves with it when the bridge names the thread.
  const draftKeyRef = useRef(null)
  const earlyTypedRef = useRef(false)
  const draftCurRef = useRef(null)
  useEffect(() => {
    const key = draftKey(cur)
    const prev = draftKeyRef.current
    const wasSending = String(draftCurRef.current || '').startsWith('new:')
    draftKeyRef.current = key; draftCurRef.current = cur
    if (prev === key) return
    let stored = ''
    try { stored = localStorage.getItem(key) || '' } catch {}
    if (wasSending && key !== DRAFT_NEW && !stored) { setDraft(d => { try { if (d) localStorage.setItem(key, d); localStorage.removeItem(DRAFT_NEW) } catch {} return d }); return }
    // PANES-FIX-1: words typed into a pane while it was still opening stay, after the thread's kept draft
    if (earlyTypedRef.current) { earlyTypedRef.current = false; setDraft(d => (d && d !== stored ? (stored ? stored + '\n' + d : d) : stored)); return }
    setDraft(stored)
  }, [cur])
  useEffect(() => {
    const key = draftKeyRef.current
    if (!key) return undefined
    const tm = setTimeout(() => { try { if (draft) localStorage.setItem(key, draft); else localStorage.removeItem(key) } catch {} }, draft ? 250 : 0)
    return () => clearTimeout(tm)
  }, [draft])
  // notes follow the thread shown
  useEffect(() => {
    notesKeyRef.current = `cc.notes.${cur && !String(cur).startsWith('new:') ? cur : 'new'}`
    try { const raw = localStorage.getItem(notesKeyRef.current); setNotes(raw ? JSON.parse(raw) : []) } catch { setNotes([]) }
  }, [cur])
  useEffect(() => { try { if (notes.length) localStorage.setItem(notesKeyRef.current, JSON.stringify(notes)); else localStorage.removeItem(notesKeyRef.current) } catch {} }, [notes])
  useEffect(() => {
    const measure = () => { try { setRoom(!!convRef.current && convRef.current.clientWidth >= 860) } catch { setRoom(false) } }  // margin inside the column, never past its clip edge (a side pane open left the cards cut off and the thread scrolled sideways, hbar 2026-11-22)
    measure(); window.addEventListener('resize', measure); const t = setInterval(measure, 2000)
    return () => { window.removeEventListener('resize', measure); clearInterval(t) }
  }, [])
  // In the gallery the front card is this page in a frame, so keys typed here never reach the deck.
  // Outside a text field, left/right/[/] and Esc go up to it ('cc-pane-key'); /panes ignores them.
  // Capture phase and the span check: Esc that clears an underlined span stays inside the page.
  useEffect(() => {
    if (!paneMode) return
    const fwd = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const t = e.target
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
      if (e.key === 'Escape' && spanRef.current) return
      if (!['ArrowLeft', 'ArrowRight', '[', ']', 'Escape'].includes(e.key)) return
      try { window.parent.postMessage({ type: 'cc-pane-key', key: e.key }, window.location.origin) } catch {}
    }
    document.addEventListener('keydown', fwd, true)
    return () => document.removeEventListener('keydown', fwd, true)
  }, [paneMode])
  // SWIPE-PAGES-1: inside a /systems pane a clearly sideways two-finger slide goes up ('cc-pane-swipe', dx in px) so the
  // pages slide under his hand; anything under the pointer that scrolls sideways itself keeps it, vertical is untouched.
  useEffect(() => {
    if (!paneMode || !String(paneMode).startsWith('sys-')) return undefined
    const wheel = (e) => {
      if (e.ctrlKey) return                       // a pinch
      const chain = []
      for (let n = e.target; n && n.nodeType === 1 && chain.length < 40; n = n.parentElement) {
        let ox = ''
        try { ox = window.getComputedStyle(n).overflowX } catch {}
        chain.push({ sw: n.scrollWidth, cw: n.clientWidth, ox })
      }
      const dx = wheelPx(e.deltaX, e.deltaMode, window.innerWidth), dy = wheelPx(e.deltaY, e.deltaMode, window.innerHeight)
      if (!forwardSwipe(dx, dy, chain)) return
      e.preventDefault()                          // no history swipe of the browser
      try { window.parent.postMessage({ type: 'cc-pane-swipe', dx }, window.location.origin) } catch {}
    }
    window.addEventListener('wheel', wheel, { passive: false })
    // the pane says it listens (tests wait for it: under load the listener came after the frame had painted, SEQ-1203-ed33c2)
    document.documentElement.dataset.paneSwipe = 'on'
    return () => { window.removeEventListener('wheel', wheel, { passive: false }); delete document.documentElement.dataset.paneSwipe }
  }, [paneMode])
  useEffect(() => {
    // Esc, or a press outside the conversation, clears the underlined span
    const key = (e) => { if (e.key === 'Escape' && spanRef.current) clearSpan() }
    const down = (e) => { if (spanRef.current && convRef.current && !convRef.current.contains(e.target)) clearSpan() }
    document.addEventListener('keydown', key); document.addEventListener('mousedown', down)
    return () => { document.removeEventListener('keydown', key); document.removeEventListener('mousedown', down); unpaintSpan() }
  }, [])
  function onPick() {
    // a mouse-up inside the conversation: a non-empty selection inside one of the brain's messages offers a remark
    try {
      const sel = window.getSelection(); const q = sel ? sel.toString().replace(/\s+/g, ' ').trim() : ''
      if (!q || !sel.rangeCount) { setPick(null); return }
      let node = sel.anchorNode; if (node && node.nodeType === 3) node = node.parentElement
      const host = node && node.closest ? node.closest('[data-turn]') : null
      if (!host || !convRef.current) { setPick(null); return }
      const i = parseInt(host.getAttribute('data-turn'), 10)
      if (!(turns[i] && (turns[i].who === 'brain' || turns[i].who === 'me'))) { setPick(null); return }
      const r = sel.getRangeAt(0).getBoundingClientRect(); const c = convRef.current.getBoundingClientRect()
      setPick({ turn: i, quote: q.slice(0, 400), raw: sel.toString(), press: false, x: Math.max(8, r.left - c.left), y: Math.max(0, r.top - c.top + convRef.current.scrollTop - 30) })
    } catch { setPick(null) }
  }
  // The press gesture (2026-10-09): a plain click (no drag distance, no text already selected, not on a
  // link, button, input or the pick popup) on a word of a message underlines the clause around it;
  // a click inside the underlined span widens it (phrase, sentence, paragraph); wider / narrower in
  // the popup do the same; Esc or a click elsewhere clears it. A real drag selection goes through
  // onPick exactly as before.
  function unpaintSpan() { try { if (window.CSS && CSS.highlights) CSS.highlights.delete('cc-span') } catch {} }
  function clearSpan() { unpaintSpan(); if (spanRef.current) { spanRef.current = null; setPick(p => (p && p.press ? null : p)) } }
  function showSpan(bubble, turn, fl, anchor, lad, level) {
    const [a, b] = lad[level]
    const la = locate(fl.segs, a, false), lb = locate(fl.segs, b, true)
    if (!la || !lb) return false
    const range = document.createRange()
    range.setStart(fl.nodes[la.i], la.off); range.setEnd(fl.nodes[lb.i], lb.off)
    // window.Highlight: the page's own Highlight component (2026-10-13) shadows the browser's class, and calling it threw
    // React's invalid-hook error on every clause press (found by LINE-TALK-1, 2026-11-25)
    if (HL_OK()) { CSS.highlights.set('cc-span', new window.Highlight(range)) }
    else { const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range) }   // no highlight support: a plain selection, same words
    const raw = fl.text.slice(a, b).replace(/\n{2,}/g, '\n')
    const quote = raw.replace(/\s+/g, ' ').trim()
    const r = range.getBoundingClientRect(); const c = convRef.current.getBoundingClientRect()
    const qd = quotedAt(fl.text, anchor)
    const quoted = !!(qd && qd[0] === a && qd[1] === b)
    spanRef.current = { turn, bubble, anchor, level, s: a, e: b, quote: quote.slice(0, 400), quoted }
    setPick({ turn, quote: quote.slice(0, 400), raw, press: true, quoted, level, max: lad.length - 1, x: Math.max(8, r.left - c.left), y: Math.max(0, r.top - c.top + convRef.current.scrollTop - 30) })
    return true
  }
  function stepSpan(d) {
    const cur = spanRef.current
    if (!cur || !cur.bubble.isConnected) { clearSpan(); return }
    const fl = flattenText(cur.bubble); const lad = pressSpans(fl.text, cur.anchor).lad
    const level = Math.max(0, Math.min(lad.length - 1, cur.level + d))
    if (!lad.length || !showSpan(cur.bubble, cur.turn, fl, cur.anchor, lad, level)) { clearSpan(); return }
    if (spanRef.current) talkAbout(spanRef.current.quote, true)   // the About line in the composer follows the span
  }
  function pressAt(e) {
    const bubble = e.target.closest ? e.target.closest('[data-bubble]') : null
    if (!bubble || !convRef.current) return false
    const host = bubble.closest('[data-turn]'); const i = host ? parseInt(host.getAttribute('data-turn'), 10) : -1
    const t = turns[i]
    if (!t || !t.text || t.job || (t.who !== 'brain' && t.who !== 'me')) return false
    const cp = caretAt(e.clientX, e.clientY)
    if (!cp || cp.node.nodeType !== 3 || !bubble.contains(cp.node)) return false
    const fl = flattenText(bubble)
    const idx = fl.nodes.indexOf(cp.node)
    if (idx < 0) return false
    const pos = positionOf(fl.segs, idx, cp.offset)
    // the click must be on the text itself, not the padding beside it
    try {
      const rg = document.createRange(); rg.setStart(cp.node, Math.max(0, cp.offset - 1)); rg.setEnd(cp.node, Math.min(cp.node.nodeValue.length, cp.offset + 1))
      const rs = Array.from(rg.getClientRects())
      if (rs.length && !rs.some(q => e.clientX >= q.left - 6 && e.clientX <= q.right + 6 && e.clientY >= q.top - 4 && e.clientY <= q.bottom + 4)) return false
    } catch {}
    const cur = spanRef.current
    const again = cur && cur.bubble === bubble && pos >= cur.s && pos < cur.e
    const anchor = again ? cur.anchor : pos
    // PRESS-TALK-1: a press takes the quoted phrase it sits in, else the sentence, and talks about it at once;
    // a press again inside it widens it (phrase, sentence, paragraph) and the About line follows
    const ps = pressSpans(fl.text, anchor)
    if (!ps.lad.length) return false
    const ok = showSpan(bubble, i, fl, anchor, ps.lad, Math.min(ps.lad.length - 1, again ? cur.level + 1 : ps.level))
    if (ok && spanRef.current) { ccEmit('cc-about', { id: 0 }); talkAbout(spanRef.current.quote, again) }   // id 0: every door disarms
    return ok
  }
  // Line talk (LINE-TALK-1, 2026-11-25, hbar: "if i can click the line ... and this automatically either does what the
  // ask button does or what note does.. but point is by clicking i can continue to talk without needing to press too
  // much"). One press on a line that starts a point of an answer (a list item, a heading, a table row, a paragraph
  // opening in bold; ui/lib/linetalk.js) opens a reply slot right under it: a margin remark of kind "line", kept with
  // the others, shown in place instead of the margin, the cursor in it. Enter sends it with every other filled remark
  // and the composer, as one message, the way a remark goes today. Holding the line for half a second (a mouse or a
  // pen) opens the slot and dictates into it until the release; the slot's mic does the same with two presses.
  // A press elsewhere in an answer still underlines the clause; a drag still selects; links and buttons are untouched.
  const holdRef = useRef(null)                      // a press held on a point line: { timer, x, y, fired }
  const [talkTo, setTalkTo] = useState(null)        // the line slot dictation writes into (null: the composer)
  const talkToRef = useRef(null)
  const [slotFocus, setSlotFocus] = useState(null)  // { id, n }: the slot that takes the cursor
  const hostsRef = useRef({})                       // slot id -> { host, remove, el }: where each slot sits in its answer
  const [, setHostTick] = useState(0)
  const notesRef = useRef(notes); notesRef.current = notes
  // `door`: a press on a bold phrase keeps opening its own card (a door, like a link); only a hold dictates there
  function linePoint(target, door) {
    if (!door && target && target.closest && target.closest('strong,[data-infocard]')) return null
    const bubble = target && target.closest ? target.closest('[data-bubble]') : null
    if (!bubble) return null
    const row = bubble.closest('[data-turn]'); const i = row ? parseInt(row.getAttribute('data-turn'), 10) : -1
    const t = turns[i]
    if (!t || t.who !== 'brain' || !t.text || t.job || t.live) return null
    const el = pointOf(target, bubble)
    const quote = el ? lineText(el) : ''
    if (!quote) return null
    return { turn: i, el, quote, idx: pointsIn(bubble).indexOf(el) }
  }
  function openLine(pt) {
    const have = notesRef.current.find(n => n.kind === 'line' && n.turn === pt.turn && n.quote === pt.quote)
    const id = have ? have.id : `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`
    if (!have) setNotes(ns => [...ns, { id, kind: 'line', turn: pt.turn, who: 'brain', idx: pt.idx, quote: pt.quote, text: '', mode: 'keep' }])
    setSlotFocus(f => ({ id, n: ((f && f.n) || 0) + 1 }))
    clearSpan(); setPick(null)
    return id
  }
  function endHold() { const h = holdRef.current; holdRef.current = null; if (h) clearTimeout(h.timer); return h }
  function onConvDown(e) {
    let had = false; try { const sel = window.getSelection(); had = !!(sel && sel.toString().trim()) } catch {}
    downRef.current = { x: e.clientX, y: e.clientY, had }
    endHold()
    if (e.button !== 0 || had || !canTalk || (e.target.closest && e.target.closest('[data-pickui],a,button,input,textarea,select,summary,[data-nopick]'))) return
    const pt = linePoint(e.target, true)
    if (!pt) return
    const h = { x: e.clientX, y: e.clientY, fired: false, timer: null }
    h.timer = setTimeout(() => {
      let sel = ''; try { sel = window.getSelection().toString().trim() } catch {}
      if (holdRef.current !== h || sel) return
      h.fired = true
      slotMic(openLine(pt))
    }, HOLD_MS)
    holdRef.current = h
  }
  function onConvMove(e) {
    const h = holdRef.current
    if (h && !h.fired && (Math.abs(e.clientX - h.x) > 4 || Math.abs(e.clientY - h.y) > 4)) endHold()
  }
  function onConvUp(e) {
    const d = downRef.current; downRef.current = null
    const h = endHold()
    if (h && h.fired) {
      if (listeningRef.current && talkToRef.current) stopListening(false)
      try { window.getSelection().removeAllRanges() } catch {}
      // the click that ends a hold is not a press: a bold door under it stays shut
      const eat = (c) => { c.stopPropagation(); c.preventDefault() }
      document.addEventListener('click', eat, { capture: true, once: true })
      setTimeout(() => document.removeEventListener('click', eat, { capture: true }), 0)
      return
    }
    if (e.target.closest && e.target.closest('[data-pickui]')) return
    let q = ''; try { const sel = window.getSelection(); q = sel ? sel.toString().trim() : '' } catch {}
    if (q) { clearSpan(); onPick(); return }          // a dragged selection: as before
    const moved = !d || Math.abs(e.clientX - d.x) > 3 || Math.abs(e.clientY - d.y) > 3
    const blocked = e.target.closest && e.target.closest('a,button,input,textarea,select,label,summary,[role="button"],[data-nopick],[data-press],[data-pressui]')
    // PRESS-TALK-1: a tap on any word (a point line too) talks about it; holding a point line still opens its slot
    if (!moved && !d.had && e.button === 0 && e.detail <= 1 && !blocked) {
      if (pressAt(e)) return
    }
    clearSpan(); setPick(null)
  }
  // SEAT-SWITCH-1 (2026-12-21): a hold ends on any release, also one outside the conversation (the slot opening under a
  // line at the bottom edge moves the layout, and the mic kept listening when the release landed outside)
  useEffect(() => {
    const up = (e) => {
      const conv = convRef.current
      if (conv && e.target && conv.contains(e.target)) return          // the conversation's own handler takes it
      const h = endHold()
      if (h && h.fired && listeningRef.current && talkToRef.current) stopListening(false)
    }
    window.addEventListener('mouseup', up, true)
    return () => window.removeEventListener('mouseup', up, true)
  })
  // the slot's mic: a press starts dictation into it, the next press (or the release of a hold) stops it
  function slotMic(id) {
    if (listeningRef.current) { stopListening(false); return }
    if (transcribing) return
    if (!canTalk) { setTalkNote(whyNoTalk || 'this browser cannot listen'); return }
    const n = notesRef.current.find(x => x.id === id)
    startListening((n && n.text) || '', id)
  }
  function slotClose(id, keep) {
    if (talkToRef.current === id && listeningRef.current) stopListening(true)
    if (keep) { try { document.activeElement && document.activeElement.blur() } catch {} return }
    dropNote(id)
  }
  // each line slot sits in a host right under its line (re-found by its index and words after a re-render)
  useLayoutEffect(() => {
    const conv = convRef.current
    const hs = hostsRef.current
    const want = new Set()
    let changed = false
    for (const n of notes) {
      if (n.kind !== 'line') continue
      want.add(n.id)
      const bubble = conv ? conv.querySelector(`[data-turn="${n.turn}"] [data-bubble]`) : null
      const h = hs[n.id]
      if (h && bubble && h.host.isConnected && h.el.isConnected && bubble.contains(h.host)) continue
      if (h) { try { h.remove() } catch {} delete hs[n.id]; changed = true }
      const f = bubble ? findPoint(bubble, n.idx, n.quote) : null
      const a = f ? anchorSlot(f.el) : null
      if (a) { hs[n.id] = { ...a, el: f.el }; changed = true }
    }
    for (const id of Object.keys(hs)) if (!want.has(id)) { try { hs[id].remove() } catch {} delete hs[id]; changed = true }
    if (changed) setHostTick(x => x + 1)
  })
  function addNote() {
    if (!pick) return
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`
    setNotes(n => [...n, { id, turn: pick.turn, who: (turns[pick.turn] && turns[pick.turn].who) || 'brain', quote: pick.quote, text: '', mode: 'keep' }])
    clearSpan(); setPick(null); try { window.getSelection().removeAllRanges() } catch {}
    setTimeout(() => { const el = document.getElementById(`note-${id}`); if (el) el.focus() }, 30)
  }
  const setNote = (id, text) => setNotes(n => n.map(x => (x.id === id ? { ...x, text } : x)))
  const setNoteMode = (id, mode) => setNotes(n => n.map(x => (x.id === id ? { ...x, mode } : x)))
  const dropNote = (id) => setNotes(n => n.filter(x => x.id !== id))
  // "send now": this remark alone, as its own message with the quoted span
  function sendNote(id) {
    const n = notes.find(x => x.id === id)
    if (!n || !n.text.trim()) return
    const block = notesBlock([n])
    setNotes(ns => ns.filter(x => x.id !== id))
    send(block)
  }
  // the block the reasoner receives: which message, the exact span, the remark
  function notesBlock(list) {
    const live = (list || notes).filter(n => n.text.trim())
    if (!live.length) return ''
    const lines = live.map((n, k) => {
      const t = turns[n.turn]; const head = t ? (t.text || '').replace(/\s+/g, ' ').trim().slice(0, 60) : ''
      const whose = n.who === 'me' ? 'my message' : 'your message'
      return `${k + 1}. ${whose} #${n.turn + 1}${head ? ` ("${head}${head.length >= 60 ? '…' : ''}")` : ''}, ${n.kind === 'line' ? 'the line I pressed' : 'the span I marked'}: "${n.quote}"\n   my remark: ${n.text.trim()}`
    })
    return `${live.some(n => n.kind === 'line') ? '[remarks, each on a line I pressed or a span I marked in the conversation]' : '[remarks in the margin, each on a span I marked in the conversation]'}\n${lines.join('\n')}`
  }
  const margin = notes.filter(n => n.kind !== 'line')   // line slots sit under their line, not in the margin
  const noteCard = (n) => (
      <div key={n.id} style={{ width: room ? '250px' : '100%', border: `1px solid ${C.gold}55`, borderLeft: `3px solid ${C.gold}`, borderRadius: '8px', backgroundColor: C.card, padding: '8px 10px', boxSizing: 'border-box' }}>
        <p style={{ margin: '0 0 6px 0', fontSize: '12px', color: C.dim, fontStyle: 'italic', lineHeight: 1.4, overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical' }}>“{n.quote}”</p>
        <textarea id={`note-${n.id}`} value={n.text} onChange={e => setNote(n.id, e.target.value)} rows={2} placeholder="your remark on this span"
          onKeyDown={e => { if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); if (n.mode === 'send') sendNote(n.id); else boxRef.current && boxRef.current.focus() } }}
          style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', fontSize: '13px', lineHeight: 1.5, color: C.ink, backgroundColor: 'transparent', border: `1px solid ${C.line}`, borderRadius: '6px', padding: '6px 8px', outline: 'none', fontFamily: 'inherit' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginTop: '4px', flexWrap: 'wrap' }}>
          {[['keep', 'just note it', 'kept, and sent with your next message'], ['send', 'send now', 'sent at once as its own message, with the quoted span']].map(([m, label, tip]) => (
            <a key={m} onClick={() => setNoteMode(n.id, m)} title={tip}
               style={{ ...mono, fontSize: '10px', letterSpacing: '0.1em', textTransform: 'uppercase', cursor: 'pointer', color: (n.mode || 'keep') === m ? C.gold : C.faint, borderBottom: `1px solid ${(n.mode || 'keep') === m ? C.gold : 'transparent'}` }}>{label}</a>
          ))}
          {n.mode === 'send' && <a onClick={() => sendNote(n.id)} title="Send this remark now (Cmd/Ctrl+Enter)" style={{ ...mono, fontSize: '10px', letterSpacing: '0.1em', textTransform: 'uppercase', cursor: n.text.trim() ? 'pointer' : 'default', color: n.text.trim() ? '#141210' : C.faint, backgroundColor: n.text.trim() ? C.gold : 'transparent', border: `1px solid ${C.gold}`, padding: '1px 8px', borderRadius: '5px' }}>send</a>}
          <a onClick={() => dropNote(n.id)} style={{ ...mono, fontSize: '10px', color: C.faint, cursor: 'pointer', textDecoration: 'underline', marginLeft: 'auto' }}>remove</a>
        </div>
      </div>
  )
  const flushLocal = () => { const next = queueRef.current.shift(); if (!next) return; setTurns(t => t.filter(x => x.qid !== next.qid)); setTimeout(() => sendRef.current && sendRef.current(next.text), 0) }
  const markRunning = (key, on) => { if (on) runningRef.current[key] = true; else { delete runningRef.current[key]; threadLastRef.current[key] = null; if (curRef.current) threadLastRef.current[curRef.current] = null }; if (curRef.current === key) setBusy(!!on) }

  // Poll the bridge for the thread shown. If it is answering and this page is not following, follow
  // it (replays the turn so far). Queued messages are the bridge's, shown from here.
  useEffect(() => {
    let stop = false
    const tick = async () => {
      const k = curRef.current
      if (!k || String(k).startsWith('new:')) { if (!stop) setSrv(null); return }
      try {
        const r = await fetch(`/cc/state?thread=${encodeURIComponent(k)}`, { cache: 'no-store' })
        const d = r.ok ? await r.json() : null
        if (stop || !d || curRef.current !== k) return
        srvAtRef.current = Date.now(); setSrv(d)
        if (d.running && !runningRef.current[k]) attach(k)
      } catch {}
    }
    pollRef.current = tick
    setSrv(null)
    tick()
    const iv = setInterval(tick, 2500)
    return () => { stop = true; clearInterval(iv) }
  }, [cur])

  // A card that waited unanswered for 15 minutes on 2026-09-27 because the owner had left the
  // page: the footer now says so within 20 s and the browser shows a notification once per card.
  const cardsSeenRef = useRef(0)
  useEffect(() => {
    loadUsage()
    const t = setInterval(() => { loadHealth(); loadThreads(); loadUsage() }, 20000)
    return () => clearInterval(t)
  }, [])
  useEffect(() => {
    const n = (health && health.cards_waiting) || 0
    // side by side: the panes stay quiet, /panes notifies once for all of them
    if (n > cardsSeenRef.current && !paneModeRef.current) {
      try {
        if (typeof Notification !== 'undefined') {
          if (Notification.permission === 'granted') new Notification('Your brain needs a yes', { body: n === 1 ? 'A card waits for you.' : `${n} cards wait for you.` })
          else if (Notification.permission !== 'denied') Notification.requestPermission()
        }
      } catch {}
    }
    cardsSeenRef.current = n
  }, [health && health.cards_waiting])
  const loadUsage = () => fetch('/cc/usage', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => { if (d) setUsage(d) }).catch(() => {})
  // fresh: the bridge reads both sign-ins again instead of its 20 s caches (a sign-in panel closed, recheck pressed; 2026-11-08)
  // a pane keeps what it knew when one check fails and asks again in 3 s (PANES-FIX-1): a failed call is not a "no"
  const healthRetry = useRef(null)
  const loadHealth = (fresh) =>
    sharedHealth(fresh)
      .then(setHealth)
      .catch(() => {
        if (!paneModeRef.current) { setHealth(false); return }
        if (!healthRetry.current) healthRetry.current = setTimeout(() => { healthRetry.current = null; loadHealth() }, 3000)
      })
  // the sign-in screen's own look (step 3): a fresh check, kept stable for its timer
  const recheckSignIn = useCallback(() => { loadHealth(true) }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  const loadPending = () =>
    fetch('/cc/permits', { cache: 'no-store' }).then(r => r.ok ? r.json() : { pending: [] }).then(d => { setPending(d.pending || []); setAuto(d.auto || []) }).catch(() => {})
  const loadFirstRun = () =>
    fetch('/api/bf/onboarding/first-use', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => setFirstRun(d && Array.isArray(d.steps) ? d : null)).catch(() => {})
  // History: the current thread's turns come from the brain's own record, so a reload
  // shows the conversation instead of an empty screen.
  // INLINE-1 (2026-11-23): the thread's cards come from its log on the box (GET /cc/cards), merged in
  // time order between the messages with their state, so a reload or a crashed browser loses none.
  // COLUMN-1 (2026-12-02): the read has a time limit, the words never wait on the cards, and until the first read of
  // a thread succeeds the conversation says what happens ("reading this thread", or the reason and the next try).
  const loadHistory = (brainId, tries = 0) => {
    if (!brainId) return
    const request = ++histRequest.current
    clearTimeout(histTimer.current)
    if (histReady.current !== brainId) setHist({ key: brainId, state: tries ? 'again' : 'reading' })
    const now = () => curRef.current === brainId && request === histRequest.current
    const cards = readJson(`/cc/cards?thread=${encodeURIComponent(brainId)}`).then(d => (d && Array.isArray(d.cards) ? d.cards : [])).catch(() => [])
    readJson(`/api/bf/sessions/${encodeURIComponent(brainId)}/messages`)
      .then(async d => {
        if (!d || !Array.isArray(d.messages)) throw new Error('the record came back unreadable')
        // a hand-back is recorded as a bracketed line ("[agent report received: ...]"); it shows as a small line again
        const msgs = d.messages.map(m => ({ ...(m.role !== 'user' && /^\[agent report received[^\]]*\]$/.test((m.content || '').trim())
          ? { who: 'note', text: m.content.trim().slice(1, -1) }
          : { who: m.role === 'user' ? 'me' : 'brain', text: m.content }), ...(logWhen(m.created_at) != null ? { at: logWhen(m.created_at) } : {}) }))
        const soon = await Promise.race([cards, new Promise(r => setTimeout(() => r(null), CARDS_WAIT))])
        if (!now()) return
        const first = histReady.current !== brainId
        histReady.current = brainId; setHist({ key: brainId, state: 'ready' })
        let shown = null
        const put = (list) => setTurns(ts => (shown = first && ts.length ? underLive(list, ts) : list))
        put(logMerge(msgs, soon || []))
        if (!soon) cards.then(log => { if (log.length && now()) setTurns(ts => (ts === shown ? logMerge(msgs, log) : ts)) })
      })
      .catch(e => {
        if (!now() || histReady.current === brainId) return   // a later refresh that fails keeps what is shown
        const wait = retryIn(tries)
        setHist({ key: brainId, state: 'failed', why: (e && e.message) || 'no reason given', wait: Math.round(wait / 1000) })
        histTimer.current = setTimeout(() => { if (curRef.current === brainId) loadHistory(brainId, tries + 1) }, wait)
      })
  }
  const markAnswered = (t) => {
    if (!t || !t.logId || !curRef.current) return
    setTurns(ts => ts.map(x => (x.logId === t.logId ? { ...x, answered: true } : x)))
    fetch('/cc/cards/answered', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: curRef.current, id: t.logId }) }).catch(() => {})
  }
  const loadThreads = async () => {
    const request = ++threadRequest.current
    setThreadSearching(true)
    const params = new URLSearchParams({ q: threadQueryRef.current, archived: showArchivedRef.current ? 'only' : '0' })
    try {
      const response = await fetch('/cc/threads?' + params, { cache: 'no-store' })
      if (!response.ok) throw new Error('Thread list unavailable')
      const data = await response.json()
      if (request !== threadRequest.current) return
      setThreads(data.threads || []); setArchivedCount(data.archived_count || 0)
      setThreadSearchError(data.search_error ? 'Content search unavailable; showing title/ID matches only.' : '')
    } catch {
      if (request === threadRequest.current) { setThreads([]); setThreadSearchError('Thread search unavailable. Try again.') }
    } finally {
      if (request === threadRequest.current) setThreadSearching(false)
    }
  }
  const toggleArchived = () => { showArchivedRef.current = !showArchivedRef.current; setShowArchived(showArchivedRef.current); loadThreads() }
  // rename, pin, unpin, archive, unarchive: one call, then the list is read again (2026-09-30)
  async function updateThread(brain, patch) {
    try {
      await fetch('/cc/threads/update', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ brain, ...patch }) })
    } catch {}
    loadThreads()
  }
  const startRename = (key, current) => { setRenaming(key); setRenameVal(current || '') }
  const finishRename = (brain) => { const t = renameVal.trim(); setRenaming(null); if (t) updateThread(brain, { title: t }) }
  const curThread = threads.find(t => t.brain === cur) || null
  // The seat for this thread: the owner's pick for the thread on screen, else the seat the thread
  // last answered on (the bridge keeps it), else Claude.
  const [seatPick, setSeatPick] = useState(null)   // { key, seat, model? } (model: SEAT-SWITCH-1; absent = the thread's hold)
  const seatKey = cur || 'new'
  // A brain signed in only with ChatGPT starts its threads on Codex, not on a Claude that cannot answer (2026-11-07).
  const claudeIn = !!(health && health.auth && health.auth.loggedIn)
  const codexIn = !!(health && health.codex && health.codex.installed && health.codex.signedIn)
  // offered is not chosen (SEAT-3): a configured private seat opens the chat only once the person picked it
  const localIn = !!(health && health.local && health.local.configured && health.local.chosen)
  const defaultSeat = claudeIn ? 'claude' : codexIn ? 'codex' : localIn ? 'local' : 'claude'
  const seat = (seatPick && seatPick.key === seatKey) ? seatPick.seat : ((curThread && curThread.reasoner) || defaultSeat)
  const seatRef = useRef('claude'); seatRef.current = seat
  // the model inside the seat (SEAT-SWITCH-1): the pick on this page, else the one the thread holds for that seat
  const pickedModel = (seatPick && seatPick.key === seatKey && typeof seatPick.model === 'string') ? seatPick.model : undefined
  const seatModel = pickedModel !== undefined ? pickedModel : ((curThread && curThread.models && curThread.models[seat]) || '')
  const modelRef = useRef(undefined); modelRef.current = pickedModel
  const [seatOpen, setSeatOpen] = useState(false)
  const [seatNote, setSeatNote] = useState('')
  // One press switches this thread: the page at once, the bridge's thread entry too when the thread is saved, so the
  // choice holds after a reload and from the phone. A new thread carries it with its first message.
  const pickSeat = (s, m) => {
    const st = SEATS.includes(s) ? s : 'claude'
    // a seat pressed alone comes back on the model this thread held for it, else the seat's default
    const md = typeof m === 'string' ? m : ((curThread && curThread.models && curThread.models[st]) || '')
    setSeatPick({ key: seatKey, seat: st, model: md })
    setSeatNote('')
    if (cur && !String(cur).startsWith('new')) {
      fetch('/cc/seats/hold', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: cur, seat: st, model: md }) })
        .then(() => loadThreads()).catch(() => {})
    }
  }
  const lcSeat = health && health.local
  const seatSw = useSeatSwitch({ seat, model: seatModel, models: (curThread && curThread.models) || {}, thread: cur, onPick: pickSeat, small: !!paneMode && !paneBig,   // a focused pane shows every seat
    open: seatOpen, setOpen: (o) => { setSeatOpen(o); if (!o) setSeatNote('') }, note: seatNote,
    onOpen: (route) => { setSeatOpen(false); openPane(route === CODEX_LOGIN.route ? CODEX_LOGIN : { route, title: route === '/terminal' ? 'Terminal' : route }) },
    // the way back to the sign-in screen from the private brain (SEAT-3): the choice is undone, nothing else
    foot: lcSeat && lcSeat.chosen && lcSeat.engine === 'native' ? (
      <a onClick={() => fetch('/cc/seat/private', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ on: false }) }).then(() => loadHealth(true)).catch(() => {})}
        title="back to the sign-in screen: Claude or ChatGPT answer better" style={{ ...mono, fontSize: '11px', color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>sign in instead</a>) : null })
  // SEATS-2: the "/" list for this thread's seat (GET /cc/commands), the words at rest beside the seat, and the effort
  // and plan picked on a blank page (they ride with the new thread's first message)
  const [cmdTick, setCmdTick] = useState(0)
  const cmds = useCommands({ thread: cur, seat, fallback: SLASH, tick: cmdTick })
  const [slashSel, setSlashSel] = useState(0)
  const [slashShut, setSlashShut] = useState(null)   // the draft at which Esc closed the list
  const [newHeld, setNewHeld] = useState({})
  const newHeldRef = useRef({}); newHeldRef.current = newHeld
  const slashQ = slashQuery(draft)
  const slashItems = slashQ !== null && slashShut !== draft && (claudeIn || codexIn || localIn) ? filterCommands(cmds.items, slashQ) : []
  useEffect(() => { setSlashSel(0) }, [slashQ])
  useEffect(() => { if (slashShut !== null && draft !== slashShut) setSlashShut(null) }, [draft])   // Esc closes for this text only
  useEffect(() => { if (!active) setCmdTick(t => t + 1) }, [active])
  const runningJobs = jobs.filter(j => j.ended === null).length
  const restWords = [...cmds.rest.filter(w => !/ running$/.test(w)),
                     ...(!cur || String(cur).startsWith('new') ? [newHeld.effort && newHeld.effort[seat] ? `effort ${newHeld.effort[seat]}` : '', seat === 'claude' && newHeld.plan ? 'plan' : ''] : []),
                     runningJobs ? `${runningJobs} running` : ''].filter(Boolean)
  const takeSlash = (it) => { setDraft(it.c + ' '); setSlashShut(it.c + ' '); setTimeout(() => { const b = boxRef.current; if (b) { b.focus(); try { b.setSelectionRange(it.c.length + 1, it.c.length + 1) } catch {} } }, 0) }
  // The thread's look (the tool line, 2026-10-13): kept on the box with the thread, changed here at once, written
  // back a moment after the last touch so a drag round the wheel is one write.
  // SKIN-4 (2026-11-24): the thread id is the key everywhere. The look is read by id (GET /cc/threads/style), never
  // from the thread list: a searched list, the archive, a slow or failed list no longer turn the thread gold. This
  // browser caches it under bf-skin.<thread> so a reload or a switch paints it at once. A new conversation opened
  // from a thread (the new button) keeps that thread's skin, font and accent; a thread started by a choices button
  // gets its parent's on the box (cc_skin.child_style). The parent is never written.
  const [look, setLookState] = useState(() => cachedLook(cur) || {})
  const lookSave = useRef(null)      // { brain, go, timer }: the write waiting for the last touch
  const lookWrote = useRef({})       // brain -> when this page last wrote it: a list read before that is stale
  const lookCarry = useRef(null)     // { brain, look }: a look picked before the first message, waiting for its thread
  const curStyle = curThread ? JSON.stringify(curThread.style || {}) : null
  // A look picked before the first message (no thread yet) is kept and saved onto the thread the
  // message creates; before 2026-10-18 it was dropped there and the page fell back to gold.
  const lookRef = useRef({}); lookRef.current = look
  const lookCur = useRef(cur)
  const flushLook = () => { const p = lookSave.current; if (p) { clearTimeout(p.timer); p.go() } }
  // a page opened on ?thread=<id> wears that thread's cached skin from the first frame (lib/skin.js PREPAINT,
  // watchSkin); nothing here draws the default over it while the bridge is still naming the thread
  const pinWaiting = useRef(typeof window !== 'undefined' && (() => { try { return knownThread(new URLSearchParams(window.location.search).get('thread')) } catch { return false } })())
  // the look shown, drawn in the same step (the effect below runs only when the skin or font value changes)
  const showLook = (x) => { setLookState(x); showOwn({ skin: x.skin, font: x.font }, document.documentElement) }
  useEffect(() => {
    const was = lookCur.current; lookCur.current = cur
    flushLook()   // a touch in the thread just left is written to that thread, never carried to this one
    setSkinScope('thread')
    const pending = lookRef.current
    if (cur) pinWaiting.current = false
    if (!cur) { if (!pinWaiting.current) showLook(knownThread(was) ? childLook(pending) : {}); return undefined }
    if (!knownThread(cur)) return undefined   // a new conversation being named: keep what is on screen
    // carried when the page moves from no thread, or from a conversation the bridge just named
    const carry = (!was || !knownThread(was)) && Object.keys(pending).length > 0
    lookCarry.current = carry ? { brain: cur, look: pending } : null
    const cached = cachedLook(cur)
    if (!carry) showLook(cached || (curThread && curThread.style) || {})
    let on = true
    fetch('/cc/threads/style?brain=' + encodeURIComponent(cur), { cache: 'no-store' })
      .then(r => (r.status === 404 ? null : r.ok ? r.json() : undefined))
      .then(d => {
        if (!on || lookCur.current !== cur || lookSave.current || d === undefined) return   // gone, touched, or no answer: keep what is drawn
        const st = (d && d.style && typeof d.style === 'object') ? d.style : null
        if (!st) return   // the box has not registered this thread yet: a carried look waits for the list (below)
        if (carry && lookCarry.current && !Object.keys(st).length) { lookCarry.current = null; saveLook(pending, cur); return }
        lookCarry.current = null
        cacheLook(cur, st)
        showLook(st)
      })
      .catch(() => {})
    return () => { on = false }
  }, [cur])
  // another device changed this thread's look: the 20 s thread list carries it, when the list holds this thread
  useEffect(() => {
    if (curStyle === null || !knownThread(cur) || lookSave.current) return
    const c = lookCarry.current
    if (c && c.brain === cur) {
      lookCarry.current = null
      if (curStyle === '{}') { saveLook(c.look, cur); return }
    }
    if (Date.now() - (lookWrote.current[cur] || 0) < 25000) return
    if (curStyle === JSON.stringify(lookRef.current)) return
    const st = JSON.parse(curStyle)
    cacheLook(cur, st)
    showLook(st)
  }, [curStyle])
  // the same thread open in another tab or pane of this browser: follow its change at once (only this thread's key)
  useEffect(() => {
    if (!knownThread(cur)) return undefined
    const on = (e) => { if (e.key === THREAD_KEY + cur && !lookSave.current) { const c = cachedLook(cur); if (c) showLook(c) } }
    window.addEventListener('storage', on)
    return () => window.removeEventListener('storage', on)
  }, [cur])
  const setLook = (n) => {
    setLookState(n)
    if (cur) saveLook(n, cur)
  }
  function saveLook(n, brain) {
    if (lookSave.current) clearTimeout(lookSave.current.timer)
    if (!knownThread(brain)) { lookSave.current = null; return }
    cacheLook(brain, n)
    const go = () => {
      if (lookSave.current && lookSave.current.go === go) lookSave.current = null
      lookWrote.current[brain] = Date.now()
      fetch('/cc/threads/update', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ brain, style: n }) })
        .then(r => (r.ok ? r.json() : null)).then(d => { if (d && d.thread) { lookWrote.current[brain] = Date.now(); setThreads(ts => ts.map(t => (t.brain === brain ? { ...t, style: d.thread.style } : t))) } }).catch(() => {})
    }
    lookSave.current = { brain, go, timer: setTimeout(go, 500) }
  }
  // a page opened on ?thread=<id> wears that thread's cached skin from the first frame (lib/skin.js PREPAINT,
  // watchSkin); nothing here draws the default over it while the bridge is still naming the thread
  useEffect(() => {
    if (!cur && pinWaiting.current) return
    // this thread's own skin and font, drawn in this document only (SKIN-3): another tab or pane is untouched
    showOwn({ skin: look.skin, font: look.font }, document.documentElement)
  }, [look.skin, look.font])
  useEffect(() => () => showOwn(null, document.documentElement), [])
  // the conversation's font: the thread's own, else this browser's pick under details, else the skin's display font
  const fontFamily = (look.font && shapeFamily(look.font)) || (fontPick ? fontPick.family : 'var(--font-display, serif)')
  const learnCtx = useMemo(() => ({ on: !!look.learn, thread: cur }), [look.learn, cur])
  const lookText = look.text || textSize
  const lookDensity = look.density || density
  const setPosture = (p) => fetch('/cc/posture', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ posture: p }) })
    .then(r => r.json()).then(d => { if (!d.ok) setTurns(t => [...t, { who: 'brain', text: d.error || 'posture not changed' }]); loadHealth() }).catch(() => {})
  // day groups for the dropdown: pinned first, then today, yesterday, then the date
  const dayLabel = (ts) => {
    if (!ts) return 'earlier'
    const d = new Date(ts); if (isNaN(d)) return 'earlier'
    const k = x => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`
    const now = new Date(); const y = new Date(now); y.setDate(now.getDate() - 1)
    const key = k(d)
    return key === k(now) ? 'today' : key === k(y) ? 'yesterday' : key
  }
  const clock = (ts) => { try { const d = new Date(ts); return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) } catch { return '' } }
  // the archive groups by week (Monday first): this week, last week, then "week of <date>"
  const weekLabel = (ts) => {
    const d = new Date(ts || 0); if (!ts || isNaN(d)) return 'earlier'
    const monday = x => { const m = new Date(x.getFullYear(), x.getMonth(), x.getDate()); m.setDate(m.getDate() - ((m.getDay() + 6) % 7)); return m }
    const w = monday(d); const now = monday(new Date())
    const weeks = Math.round((now - w) / (7 * 86400000))
    if (weeks <= 0) return 'this week'
    if (weeks === 1) return 'last week'
    return `week of ${w.getFullYear()}-${String(w.getMonth() + 1).padStart(2, '0')}-${String(w.getDate()).padStart(2, '0')}`
  }
  const finishedCount = showArchived ? 0 : threads.filter(th => FINISHED[th.verdict]).length
  const threadGroups = (() => {
    const groups = []; const at = {}
    for (const th of threads) {
      if (!showArchived && !threadQuery.trim() && hideFinished && FINISHED[th.verdict]) continue
      const label = showArchived ? weekLabel(th.last || th.started) : th.pinned ? 'pinned' : dayLabel(th.last || th.started)
      if (!(label in at)) { at[label] = groups.length; groups.push({ label, items: [] }) }
      groups[at[label]].items.push(th)
    }
    return groups
  })()
  // pressing home while on home: the Nav says so and the thread list opens (NAV-1)
  useEffect(() => {
    const open = () => { if (paneModeRef.current) return; openThreads(false)
      try { const u = new URL(window.location.href); if (u.searchParams.has('threads')) { u.searchParams.delete('threads'); window.history.replaceState(window.history.state, '', u.href) } } catch {} }
    window.addEventListener('bf-home', open)
    return () => window.removeEventListener('bf-home', open)
  }, [])
  // the quiet menu's start entry, pressed while on the home: the start page opens beside the chat in place
  useEffect(() => {
    const open = () => { const st = layoutBase && layoutBase.start; if (st && !paneModeRef.current) openPane({ route: st, title: st.split('/').pop() }) }
    window.addEventListener('bf-start', open)
    return () => window.removeEventListener('bf-start', open)
  }, [layoutBase])
  // the asks live on the owner's desk; read once the bridge has named the desk and the layout is quiet
  useEffect(() => {
    if (!quietHome || !health || !health.out) return undefined
    let on = true
    fetch(asksUrl(health.out), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => { const a = parseAsks(d); if (on) { setAsks(a ? a.asks : []); setStartLabel(a ? a.startLabel : null) } }).catch(() => {})
    return () => { on = false }
  }, [quietHome, health && health.out])
  useEffect(() => {
    let pin = null
    try {
      const q = new URLSearchParams(window.location.search)
      if (q.get('pane')) { paneModeRef.current = q.get('pane'); setPaneMode(q.get('pane')) }
      pin = q.get('thread')
      // NAV-1 (2026-11-13): the home (the brand, the menu's Chat) arrives with ?threads=1: the thread
      // list opens over the page, and the address drops the flag so a reload is a plain home
      if (!q.get('pane') && wantsThreads(window.location.search)) {
        openThreads(false)   // SHIP-1: since PANE-1 the list opens in the side pane, like the threads button
        const u = new URL(window.location.href); u.searchParams.delete('threads')
        window.history.replaceState(window.history.state, '', u.href)
      }
    } catch {}
    // a pane's own thread is read at once; it does not wait for the sign-in check (COLUMN-1)
    const early = !!(paneModeRef.current && pin && pin !== 'new')
    if (early) { showThread(pin); loadHistory(pin) }
    const firstHealth = () => sharedHealth()
      .then(h => {
        setHealth(h); setOpened(true)
        // the bare console opens a NEW thread (hbar 2026-11-04); an old one opens from threads or ?thread=<id>
        if (pin === 'new' || (!pin && !paneModeRef.current)) { freshRef.current = true }
        else if (pin) {
          if (!early) { showThread(pin); loadHistory(pin) }
          if ((h.runs || []).some(r => r.thread === pin)) attach(pin)
        } else if (h && h.brain_session_id) {
          showThread(h.brain_session_id); loadHistory(h.brain_session_id)
          // the box's current thread may be answering already (another tab, the phone): follow it
          if ((h.runs || []).some(r => r.thread === h.brain_session_id)) attach(h.brain_session_id)
        }
      })
      .catch(() => { if (paneModeRef.current) setTimeout(firstHealth, 3000); else setHealth(false) })
    firstHealth()
    loadPending(); loadFirstRun(); loadThreads(); loadLatest()
    // SURFACES-1: a message that is only a system's say-word shows its card, with no model turn
    fetch('/cc/surfaces', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null))
      .then(d => { if (d && Array.isArray(d.surfaces)) surfacesRef.current = d.surfaces }).catch(() => {})
    // ?ask= prefills; from the brain's own desk pages (same origin, /cc/files/raw/: the court, the board)
    // it is sent on arrival, so one press there acts (hbar 2026-11-12 "i got sent back"). Any other
    // origin, or no referrer (Telegram, typed), keeps prefill only.
    try {
      const q = new URLSearchParams(window.location.search).get('ask')
      const own = (document.referrer || '').startsWith(window.location.origin + '/cc/files/raw/')
      if (q && own) autoAskRef.current = q
      else if (q) setDraft(q)
      const cont = new URLSearchParams(window.location.search).get('continue')
      if (cont) {
        const same = (document.referrer || '').startsWith(window.location.origin + '/')
        const ln = new URLSearchParams(window.location.search).get('lang') || ''
        fetch(`/api/bf/documents/chats/continue?name=${encodeURIComponent(cont)}&lang=${ln === 'ru' ? 'ru' : 'en'}`, { cache: 'no-store' })
          .then(r => (r.ok ? r.json() : null))
          .then(j => {
            if (!j || !j.seed) return
            const safe = ['', 'none', 'low'].includes(String(j.risk || '').toLowerCase())
            if (same && safe) setContSeed(j.seed); else setDraft(j.seed)
          })
          .catch(() => {})
      }
    } catch {}
  }, [])
  useEffect(() => {
    if (!health || !contSeed) return
    const q = contSeed; setContSeed(null)
    try { const u = new URL(window.location.href); u.searchParams.delete('continue'); u.searchParams.delete('lang'); window.history.replaceState(null, '', u.toString()) } catch {}
    freshRef.current = true
    send(q)
  }, [health, contSeed])
  useEffect(() => {
    if (!health || !autoAskRef.current) return
    const q = autoAskRef.current; autoAskRef.current = null
    try { const u = new URL(window.location.href); u.searchParams.delete('ask'); window.history.replaceState(null, '', u.toString()) } catch {}
    send(q)
  }, [health])
  // Telegram on the laptop (2026-10-12): read the 20 s list (no timer of its own). The thread shown
  // reloads its turns when its `last` moved and nothing was answering it here (a turn this page
  // sent or followed sets the slot to null first, so its own completion is adopted, not reloaded).
  // The newest Telegram thread newer than cc.telegram.seen, and not the one shown, feeds the strip.
  const tgSeen = () => { try { return localStorage.getItem('cc.telegram.seen') || '' } catch { return '' } }
  const tgMarkSeen = (last) => { try { if (last && last > tgSeen()) localStorage.setItem('cc.telegram.seen', last) } catch {} }
  useEffect(() => {
    const key = curRef.current
    const shown = key ? threads.find(t => t.brain === key) : null
    if (shown) {
      const prev = threadLastRef.current[key]
      if (prev === undefined || prev === null || shown.running || runningRef.current[key]) threadLastRef.current[key] = shown.last
      else if (shown.last && shown.last !== prev) { threadLastRef.current[key] = shown.last; loadHistory(key) }
      if (shown.telegram) tgMarkSeen(shown.last)
    }
    const seen = tgSeen()
    const moved = threads.filter(t => t.telegram && t.last && t.last > seen && t.brain !== key).sort((a, b) => (a.last < b.last ? 1 : -1))
    setTgNews(moved[0] ? { brain: moved[0].brain, title: moved[0].title, last: moved[0].last } : null)
  }, [threads, cur])
  const tgDismiss = () => { if (tgNews) tgMarkSeen(tgNews.last); setTgNews(null) }
  const tgOpen = () => { const th = tgNews && threads.find(t => t.brain === tgNews.brain); tgDismiss(); if (th) switchThread(th) }
  // /terminal never opens as a pane any more (TERM-PANE-1): every way to it (the header button, the pane's own list,
  // a reasoner's <pane>, the seat's door) opens the terminal dock, which keeps the shell when folded.
  const isTermRoute = (r) => /^\/terminal(\?|$)/.test(String(r || ''))
  const openPane = (p) => { if (!p) return; if (typeof p === 'string') p = { route: p, title: p.replace(/^\//, '').split('?')[0] || 'pane' }; if (isTermRoute(p.route)) { setTerm('open'); return } if (p.route) setPane(p) }
  // The terminal beside the chat (hbar 2026-11-06: "open the terminal here on the side, we should have a button"):
  // one press opens it, the next folds it into the bar under the tools row (TERM-PANE-1, 2026-12-22: it used to
  // close, and the shell's place was lost). Ctrl+` does the same while the focus is on this page (inside the
  // terminal the shell keeps every key).
  const termOpen = term === 'open'
  const toggleTerminal = () => setTerm(t => (t === 'open' ? 'hidden' : 'open'))
  // threads, board, agents and export open in the side pane (PANE-1, hbar 2026-11-13); the header
  // button toggles its own pane, the pane's selector switches between them. Inside /panes (no side
  // pane there) threads stay a pop-over and the others open the pane page.
  const togglePaneRoute = (route, title) => setPane(p => (p && p.route === route ? null : { route, title }))
  const openThreads = (toggle) => {
    loadThreads()
    if (paneModeRef.current) { setShowThreads(s => (toggle ? !s : true)); return }
    setShowThreads(false)
    if (toggle) togglePaneRoute('#threads', 'Threads'); else setPane({ route: '#threads', title: 'Threads' })
  }
  const onPaneRoute = (p) => { if (p && p.route === '#threads') loadThreads(); if (p && isTermRoute(p.route)) setPane(null); openPane(p) }
  // a new or switched conversation keeps the threads pane open (pressing a thread there is how he switches)
  // the quiet home's start page stays too (PARENTS-HOME-1): a first ask pressed beside it keeps it on a wide screen
  const keepListPane = () => setPane(p => (p && (p.route === '#threads' || (quietHome && layoutBase && p.route === layoutBase.start)) && !(typeof window !== 'undefined' && window.innerWidth < 960) ? p : null))
  useEffect(() => {
    if (hidden.tools) return undefined
    const k = (e) => { if (e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey && e.code === 'Backquote') { e.preventDefault(); toggleTerminal() } }
    document.addEventListener('keydown', k)
    return () => document.removeEventListener('keydown', k)
  }, [hidden.tools])

  // Jobs that outlive a turn: poll while any runs; a finished one lands as a small card, in the
  // conversation whose hands started it only (2026-10-11: the page names the thread it shows, the
  // bridge hands over that thread's finished jobs and lists the rest as `others` for the strip).
  useEffect(() => {
    let stop = false
    const tick = async () => {
      try {
        const cur = curRef.current
        const r = await fetch(jobsUrl(cur), { cache: 'no-store' })
        const d = r.ok ? await r.json() : null
        if (!d || stop) return
        setJobs(d.jobs || [])
        const { mine, others } = splitFinished(d.finished || [], cur)
        if (curRef.current === cur) {
          // INLINE-1: each card is also in the thread's log; one already drawn from the log is not drawn twice
          for (const j of mine) setTurns(t => logAddLive(t, 'job', j))
          // REPORT-1: the threads this one started report here, once each, and nowhere else
          for (const rp of reportsMine(d.reports, cur)) setTurns(t => logAddLive(t, 'report', rp))
        }
        setOtherJobs(stripItems(d.others || [], others, []))
      } catch {}
    }
    tick()
    const iv = setInterval(tick, 15000)
    return () => { stop = true; clearInterval(iv) }
  }, [])

  // A pane may hand a question to the conversation (the graph's "ask the brain about this").
  useEffect(() => {
    const onPath = (e) => { if (e.detail) openPane({ route: '/files?path=' + encodeURIComponent(e.detail), title: 'Files' }) }
    window.addEventListener('cc-open-path', onPath)
    // the cards' doors (2026-10-13): a route beside or full screen, a question here, an agent of its own
    const onRoute = (e) => { if (e.detail && e.detail.route) openPane(e.detail) }
    const onSendText = (e) => { if (typeof e.detail === 'string' && sendRef.current) sendRef.current(e.detail) }
    const onAgent = (e) => { if (e.detail && e.detail.send && chooseRef.current) chooseRef.current({ mode: 'agent', label: e.detail.label || 'agent', send: e.detail.send }) }
    // the tree's Talk (TREE-1): fills the box, never sends
    const onFillText = (e) => { if (typeof e.detail === 'string') { setDraft(e.detail); if (boxRef.current) boxRef.current.focus() } }
    window.addEventListener('cc-fill-text', onFillText)
    window.addEventListener('cc-open-route', onRoute); window.addEventListener('cc-send-text', onSendText); window.addEventListener('cc-agent', onAgent)
    const onMsg = (e) => {
      if (e.origin !== window.location.origin) return
      // a start page covering the console hands words to the chat: the chat shows (beside it on a wide screen,
      // instead of it on a phone), so the answer is never hidden behind the page (MEMBER-SCREEN-2)
      if (e.data && (e.data.type === 'cc-ask' || e.data.type === 'cc-send') && typeof e.data.text === 'string') {
        setPane(p => (p && p.cover ? (window.innerWidth < 960 ? null : { ...p, cover: false }) : p))
      }
      if (e.data && e.data.type === 'cc-ask' && typeof e.data.text === 'string') {
        setDraft(e.data.text)
        if (boxRef.current) boxRef.current.focus()
      }
      if (e.data && e.data.type === 'cc-send' && typeof e.data.text === 'string' && sendRef.current) {
        sendRef.current(e.data.text)
      }
      // A visual page (hbar.visual task sky) starts a cheap thread of its own (2026-10-13)
      // a conversation pressed in a page in the side pane (the board's tiles): the chat on the left switches (PANE-1)
      if (e.data && e.data.type === 'cc-open-thread' && typeof e.data.thread === 'string' && /^[\w:-]{1,80}$/.test(e.data.thread) && switchRef.current && !paneModeRef.current) {
        switchRef.current({ brain: e.data.thread })
      }
      if (e.data && e.data.type === 'cc-thread' && typeof e.data.text === 'string' && chooseRef.current) {
        chooseRef.current({ mode: 'agent', label: String(e.data.label || e.data.text).slice(0, 80), send: e.data.text })
      }
      if (e.data && e.data.type === 'cc-pane-focus') setPaneBig(!!e.data.focus)
      // SYSTEMS-PAGES-1 (hbar 2026-11-27: "I want to see the updates already made for the system so that I don't repeat
      // myself"): shown small above the box while it is empty, so he sees them before he asks; nothing pops up as he types
      if (e.data && e.data.type === 'cc-pane-done' && Array.isArray(e.data.lines)) {
        setPaneDone(e.data.lines.slice(0, 3).map(x => ({ when: String((x && x.when) || '').slice(0, 12), what: String((x && x.what) || '').slice(0, 160) })).filter(x => x.what))
      }
      // the pane's own menu on /panes (2026-10-06)
      if (e.data && e.data.type === 'cc-pane-cmd') {
        if (e.data.cmd === 'export' && exportRef.current) exportRef.current()
        if (e.data.cmd === 'details') { setShowDetails(true); setPaneDetails(v => !v) }
        if (e.data.cmd === 'focus' && boxRef.current) boxRef.current.focus()
      }
    }
    window.addEventListener('message', onMsg)
    // voice and hands-free are chosen once on /panes; the other panes hear the change
    const onStore = (e) => {
      if (e.key === 'cc.speak') setSpeak(e.newValue === '1')
      if (e.key === 'cc.handsfree') setHandsfree(e.newValue === '1')
    }
    window.addEventListener('storage', onStore)
    return () => { window.removeEventListener('message', onMsg); window.removeEventListener('cc-open-path', onPath); window.removeEventListener('cc-open-route', onRoute); window.removeEventListener('cc-send-text', onSendText); window.removeEventListener('cc-agent', onAgent); window.removeEventListener('cc-fill-text', onFillText); window.removeEventListener('storage', onStore) }
  }, [])

  // the whole conversation as markdown: copied, and downloaded as a file (the header's button, or the pane's menu)
  function exportThread() {
    const md = exportText(turns, 'md')
    if (!md) return
    copyText(md)
    try { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([md], { type: 'text/markdown' })); a.download = `cc-thread-${new Date().toISOString().slice(0, 10)}.md`; a.click() } catch {}
  }
  exportRef.current = exportThread

  async function switchThread(th) {
    // Allowed while another thread answers: that stream keeps running on the box and detaches
    // from this page; this thread's own turn, if one is in flight, is followed through /cc/live.
    if (th.brain === curRef.current) { setShowThreads(false); return }
    histReady.current = null; setTurns([]); keepListPane(); showThread(th.brain); loadHistory(th.brain)
    if (!paneModeRef.current) {
      try {
        await fetch('/cc/threads/switch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ brain: th.brain }) })
      } catch {}
    }
    if (th.running || runningRef.current[th.brain]) attach(th.brain)
    loadHealth()
    setShowThreads(false)
  }

  // Read one server-sent stream (a turn just sent, or one followed through /cc/live) into the
  // live bubble, while `key` is the thread shown. Returns the "done" payload, or null.
  async function consume(r, key, withBegin) {
    const mine = () => curRef.current === key
    // the live bubble is the LAST LIVE turn, not the last turn: a message queued behind it sits below it (a reply was lost to that on 2026-09-28)
    const liveIdx = c => { for (let i = c.length - 1; i >= 0; i--) if (c[i].live) return i; return -1 }
    const upd = f => { if (!mine()) return; setTurns(t => { const c = t.slice(); const i = liveIdx(c); if (i >= 0) c[i] = f(c[i]); return c }) }
    // Every assistant text block of a run is its own bubble, kept in order, never replaced by a later
    // one (2026-10-09: a long report vanished when a subagent handed back and the run's LAST text
    // became the whole reply). `runId` tags the run's bubbles so a replay (re-attach, the poll, a
    // broken stream followed through /cc/live) swaps them for the same ones instead of doubling them.
    let runId = null
    let curText = ''   // the text of the block being written, for the voice
    const newLive = model => ({ who: 'brain', text: '', live: true, steps: [], run: runId, model })
    if (!withBegin && mine()) setTurns(t => [...t, newLive()])
    const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = ''; let data = null
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buf += dec.decode(value, { stream: true })
      let idx
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, idx); buf = buf.slice(idx + 2)
        const ev = (chunk.match(/^event: (.*)$/m) || [])[1]; const dl = (chunk.match(/^data: (.*)$/m) || [])[1]
        if (!ev || !dl) continue
        let pl = {}; try { pl = JSON.parse(dl) } catch { continue }
        if (ev === 'begin') {
          if (pl.run) { runIdRef.current[key] = pl.run; runId = pl.run }
          if (withBegin && mine()) setTurns(t => {
            const mineOfRun = x => x.live || (runId && x.run === runId)
            const at = t.findIndex(mineOfRun)
            const rest = t.filter(x => !mineOfRun(x))
            const pos = at >= 0 ? at : rest.length
            const before = pos > 0 ? rest[pos - 1] : null
            const lastMe = before && before.who === 'me' && before.text === (pl.message || '')
            return [...rest.slice(0, pos), ...(lastMe ? [] : [{ who: 'me', text: pl.message || '' }]), newLive(), ...rest.slice(pos)]
          })
          else if (mine()) upd(x => ({ ...x, run: runId }))
        }
        else if (ev === 'start') {
          if (mine()) {
            spokenRef.current = 0; stopSpeaking()
            clearTimeout(cueRef.current)
            if (speak && health && health.voice) cueRef.current = setTimeout(() => { if (mine() && spokenRef.current === 0) enqueueSpeech('Thinking.') }, 3000)
          }
          upd(x => ({ ...x, model: pl.model }))
        }
        else if (ev === 'text') {
          clearTimeout(cueRef.current)
          curText += (pl.t || '')
          if (speak && health && health.voice && mine()) speakProgress(curText, false)
          upd(x => ({ ...x, text: x.text + (pl.t || '') }))
        }
        else if (ev === 'block') {
          // a new assistant text block: the one written so far stays as it is, the next gets its own bubble
          if (speak && health && health.voice && curText && mine()) speakProgress(curText, true)
          curText = ''; if (mine()) spokenRef.current = 0
          if (mine()) setTurns(t => {
            const c = t.slice(); const i = liveIdx(c)
            if (i < 0 || !c[i].text) return c
            c[i] = { ...c[i], live: false }
            c.splice(i + 1, 0, newLive(c[i].model))
            return c
          })
        }
        else if (ev === 'note') {
          // a hand-back (a background subagent reported in): a small labelled line, not the person's message
          if (mine()) setTurns(t => {
            const c = t.slice(); const i = liveIdx(c)
            const note = { who: 'note', text: pl.label || 'agent report received', run: runId }
            if (i < 0) { c.push(note); return c }
            if (c[i].text) { c[i] = { ...c[i], live: false }; c.splice(i + 1, 0, note, newLive(c[i].model)) }
            else c.splice(i, 0, note)
            return c
          })
          curText = ''; if (mine()) spokenRef.current = 0
        }
        else if (ev === 'tool') upd(x => ({ ...x, steps: [...x.steps, pl.brief || pl.name] }))
        else if (ev === 'ask') upd(x => ({ ...x, asks: [...(x.asks || []), pl] }))
        else if (ev === 'done') data = pl
      }
    }
    if (!data && !withBegin) {
      // the stream broke before "done" (a proxy closed it during a long silent tool run): the turn
      // goes on in the bridge; follow it through /cc/live, which replays and finishes it
      try {
        const r2 = await fetch(`/cc/live?${key.startsWith('new:') ? 'run=' + encodeURIComponent(runIdRef.current[key] || '') : 'thread=' + encodeURIComponent(key)}`, { cache: 'no-store' })
        if (r2.ok && r2.body) return await consume(r2, key, true)
      } catch {}
    }
    if (!data) {
      // the stream broke but the bridge may still be answering: say nothing, the poll re-attaches and replays it
      try { const rs = await fetch(`/cc/state?thread=${encodeURIComponent(key)}`, { cache: 'no-store' }); const ds = rs.ok ? await rs.json() : null; if (ds && ds.running) return null } catch {}
      data = { reply: 'The stream ended without an answer.', error: true }
    }
    const reply = data.reply || '(no answer)'
    if (mine()) {
      setTurns(t => {
        const c = t.slice(); const i = liveIdx(c); if (i < 0) return c
        const cur = c[i]
        const fin = { live: false, ms: data.ms, error: !!data.error, proposal: data.proposal || null, meta: (data.meta || data.reasoner) ? { ...(data.meta || {}), seat: data.reasoner || (data.meta && data.meta.reasoner) } : null, sources: data.sources || [] }
        // The reply is the run's LAST text. Earlier blocks stay as streamed; only the last bubble is
        // settled to the reply (it has the proposal and pane markers cut out). A stopped turn adds its note.
        if (!cur.text && !data.error && !data.stopped) {
          // the run ended with nothing written after the last hand-back: the reply is already the bubble above
          let k = i - 1
          while (k >= 0 && !(c[k].who === 'brain' && c[k].run && c[k].run === cur.run)) k--
          if (k >= 0) {
            c[k] = { ...c[k], ...fin, steps: [...(c[k].steps || []), ...(cur.steps || [])], asks: [...(c[k].asks || []), ...(cur.asks || [])] }
            c.splice(i, 1)
            return c
          }
        }
        const text = data.stopped && cur.text ? (cur.text + '\n\n(stopped by you)').trim() : reply
        c[i] = { ...cur, ...fin, text, pane: data.pane || cur.pane || null }
        return c
      })
      if (speak && health && health.voice && !data.error) { if (spokenRef.current > 0) speakProgress(reply, true); else say(reply) }
      spokenRef.current = 0
      if (data.pane) openPane(data.pane)
    }
    return data
  }

  // Follow a turn already in flight for `thread`: the bridge replays what happened, then streams.
  async function attach(thread) {
    if (runningRef.current[thread] === 'attached') return
    runningRef.current[thread] = 'attached'; if (curRef.current === thread) setBusy(true)
    try {
      const r = await fetch(`/cc/live?thread=${encodeURIComponent(thread)}`, { cache: 'no-store' })
      if (r.ok && r.body) await consume(r, thread, true)
      else if (r.status === 404 && curRef.current === thread) loadHistory(thread)
    } catch {}
    markRunning(thread, false)
    loadThreads(); loadLatest()
    if (curRef.current === thread && queueRef.current.length) flushLocal()
    setTimeout(() => pollRef.current && pollRef.current(), 400)
  }

  // The write gate: a proposal card's Send approves the permit and executes that one
  // action through One; Cancel denies it. Either way the audit log gets a line.
  function markCard(id, patch) {
    setTurns(t => t.map(x => {
      let y = x
      if (x.proposal && x.proposal.id === id) y = { ...y, proposal: { ...x.proposal, ...patch } }
      if (x.asks && x.asks.some(a => a.id === id)) y = { ...y, asks: x.asks.map(a => (a.id === id ? { ...a, ...patch } : a)) }
      return y
    }))
  }

  async function decide(id, action, remember) {
    const isBox = turns.some(x => (x.asks || []).some(a => a.id === id && a.platform === 'box')) || pending.some(p => p.id === id && p.platform === 'box')
    markCard(id, { busy: true })
    let data = {}
    try {
      const r = await fetch(`/cc/permits/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, remember: !!remember }) })
      data = await r.json().catch(() => ({}))
    } catch (e) { data = { ok: false, error: 'the bridge did not answer' } }
    setPending(p => p.filter(x => x.id !== id))
    if (remember && data.ok) loadPending()
    const said = pressWords(data, action)
    // the card says what happened to it (PERMIT-SAY-1): "already allowed", or the bridge's plain reason
    markCard(id, { busy: false, decided: action, said: data.ok ? (data.status === 'already allowed' ? 'already allowed' : '') : `not done: ${data.error || 'no reason given'}` })
    if (isBox) {   // the reasoner continues in the same live answer; a failed press is said, not swallowed (2026-10-18)
      if (said.error) setTurns(t => [...t, { who: 'brain', error: true, text: said.text }])
      return
    }
    if (data.ok && data.status === 'already allowed') { setTurns(t => [...t, { who: 'brain', text: said.text }]); return }
    if (action === 'approve') {
      const text = data.ok
        ? `Done: ${data.summary || 'the action ran'}.` + (data.result && data.result.status ? ` One answered ${data.result.status}.` : '') + (data.result && data.result.out ? `\n\n\`\`\`\n${data.result.out}\n\`\`\`` : '')
        : `Not done. ${(data.result && data.result.error) || data.error || 'the write failed'}`
      setTurns(t => [...t, { who: 'brain', text, error: !data.ok }])
    } else {
      setTurns(t => [...t, { who: 'brain', text: 'Cancelled. Nothing was sent.' }])
    }
  }

  // Scrolling (2026-09-26, the operator's complaint: "I have to scroll up"). The conversation is
  // its own scroll area under a fixed composer. A message of yours scrolls to the end; the brain's
  // answer scrolls so that its top is in view and stays there while it streams; you read down.
  const convRef = useRef(null)
  const lastCountRef = useRef(0)
  useEffect(() => {
    const el = convRef.current
    if (!el) return
    const n = turns.length
    if (n === lastCountRef.current) return
    const before = lastCountRef.current
    lastCountRef.current = n
    const last = turns[n - 1]
    if (!last) return
    if (paneModeRef.current && before === 0 && n > 1) {
      // a pane opening on an existing conversation shows its latest exchange, at once (2026-10-06)
      const bottom = () => { el.scrollTop = el.scrollHeight }
      bottom(); requestAnimationFrame(bottom); setTimeout(bottom, 120)
      return
    }
    if (last.who === 'brain') {
      const nodes = el.querySelectorAll('[data-turn]')
      const node = nodes[nodes.length - 1]
      if (node) el.scrollTo({ top: node.offsetTop - el.offsetTop - 8, behavior: 'smooth' })
    } else if (endRef.current) {
      endRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
  }, [turns])

  // Cards follow (2026-10-13, hbar: "messages appear and those aren't the last messages I see, I have to
  // scroll down"). A card arrives inside the running answer, so the turn count above does not move. When
  // the number of cards grows, bring the newest into view, unless you have scrolled well up to read.
  const askCountRef = useRef(0)
  useEffect(() => {
    const el = convRef.current
    const n = turns.reduce((k, t) => k + ((t.asks && t.asks.length) || 0) + (t.proposal ? 1 : 0), 0)
    const grew = n > askCountRef.current
    askCountRef.current = n
    if (!el || !grew) return
    const fromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    if (fromBottom > 900) return
    const end = () => { if (endRef.current) endRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' }) }
    requestAnimationFrame(end)
  }, [turns])

  // Any signed-in reasoner opens the chat: Claude, Codex (ChatGPT) or a configured local model (2026-11-07).
  const loggedIn = claudeIn || codexIn || localIn
  // PANES-FIX-1: a pane's box is open while the first check is out; what is sent meanwhile is held and goes
  // the moment the check says a reasoner is in. "connect a reasoner first" only after the check really said no.
  const healthKnown = !!(health && typeof health === 'object')
  const checking = !!paneMode && !healthKnown
  const canType = loggedIn || checking
  const [held, setHeld] = useState(null)
  useEffect(() => {
    if (!held || !healthKnown || !opened) return   // opened: the pane's thread is set, so it goes to the right thread
    const q = held; setHeld(null)
    if (loggedIn && sendRef.current) sendRef.current(q)
    else setDraft(d => (d ? q + '\n' + d : q))   // the check said no: the words go back into the box, never lost
  }, [held, healthKnown, loggedIn, opened])  // eslint-disable-line react-hooks/exhaustive-deps
  const firstOn = showFirstRun(signinOrder, quietHome) && !paneMode && turns.length === 0
  const firstStep = firstOn ? currentStep(signinOrder, loggedIn) : null
  // the start that waited for the sign-in runs once a reasoner is in (MEMBERS-14)
  useEffect(() => {
    if (!loggedIn || !pendingStart || !sendRef.current) return
    const q = pendingStart; setPendingStart(null)
    sendRef.current(q)
  }, [loggedIn, pendingStart])  // eslint-disable-line react-hooks/exhaustive-deps
  // The doors view: the doors once per page, and once per browser session the bare console opens on a blank
  // thread (the doors), not on the thread left open last time; ?thread= and panes keep their thread.
  useEffect(() => {
    if (!doorsView || doors) return
    fetch('/cc/layout/doors', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => setDoors((d && d.doors) || [])).catch(() => setDoors([]))
  }, [doorsView])
  useEffect(() => {
    if (!doorsView || paneMode) return
    try {
      const q = new URLSearchParams(window.location.search)
      if (q.has('thread') || q.has('pane') || sessionStorage.getItem('cc.doors.fresh')) return
      sessionStorage.setItem('cc.doors.fresh', '1')
    } catch { return }
    fresh()
  }, [doorsView])
  const pickDoor = (d) => {
    setDraft(d.prompt || '')
    setTimeout(() => { const el = boxRef.current; if (el) { el.focus(); try { el.setSelectionRange(el.value.length, el.value.length) } catch {} } }, 0)
  }
  // A pane tells the page that holds it what it is doing, for the one-line title bar (2026-10-06).
  useEffect(() => {
    if (!paneMode) return
    const live = [...turns].reverse().find(x => x.live)
    const lastDone = [...turns].reverse().find(x => x.who === 'brain' && !x.live && x.ms)
    const waiting = pending.length > 0 || turns.some(x => (x.asks || []).some(a => !a.decided && !a.auto))
    try {
      window.parent.postMessage({ type: 'cc-pane-state', busy: active, since: busySince, steps: live && live.steps ? live.steps.length : 0,
        last: live && live.steps && live.steps.length ? String(live.steps[live.steps.length - 1]).slice(0, 120) : '', writing: !!(live && live.text),
        waiting, lastMs: lastDone ? lastDone.ms : null, details: paneDetails, turns: turns.length }, window.location.origin)
    } catch {}
  }, [paneMode, active, busySince, turns, pending, paneDetails])
  // In a pane the composer is one line that grows with what is typed, up to six.
  useEffect(() => {
    if (!paneMode || !boxRef.current) return
    const el = boxRef.current
    el.style.height = 'auto'
    el.style.height = Math.min(132, Math.max(34, el.scrollHeight)) + 'px'
  }, [draft, paneMode])

  // Talking to the brain (2026-09-27): the owner speaks and the composer fills as the words
  // come. Chrome and Safari on iOS recognise speech in the browser and nothing leaves the
  // phone; a browser without that (Firefox) records a clip and the bridge transcribes it
  // (POST /cc/transcribe). Hands-free: a final result sends by itself and, once the answer has
  // finished speaking, listening restarts, so a conversation needs no touch. Listening never
  // starts while the brain is speaking; it would hear itself.
  const [srOk, setSrOk] = useState(false)       // the browser has SpeechRecognition
  const [recOk, setRecOk] = useState(false)     // the browser can record a clip (MediaRecorder)
  const [listening, setListening] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [talkNote, setTalkNote] = useState('')
  // The microphone meter (2026-09-29): Safari on the Mac hands words over only at the end, and a
  // recorded clip shows nothing until it is transcribed, so a level bar and a timer show that the
  // page is hearing you while you speak. Its own capture, closed when listening ends.
  const [mic, setMic] = useState({ level: 0, since: 0, tick: 0 })
  const meterRef = useRef(null)
  const startMeter = async () => {
    if (meterRef.current) return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const ctx = new (window.AudioContext || window.webkitAudioContext)()
      const an = ctx.createAnalyser(); an.fftSize = 512; ctx.createMediaStreamSource(stream).connect(an)
      const buf = new Uint8Array(an.fftSize); const since = Date.now()
      const timer = setInterval(() => {
        an.getByteTimeDomainData(buf)
        let sum = 0; for (let i = 0; i < buf.length; i++) { const v = (buf[i] - 128) / 128; sum += v * v }
        setMic({ level: Math.min(1, Math.sqrt(sum / buf.length) * 6), since, tick: Date.now() })
      }, 120)
      meterRef.current = { stream, ctx, timer }
    } catch { meterRef.current = null }
  }
  const stopMeter = () => {
    const m = meterRef.current; meterRef.current = null
    if (!m) return
    try { clearInterval(m.timer) } catch {}
    try { m.stream.getTracks().forEach(t => t.stop()) } catch {}
    try { m.ctx.close() } catch {}
    setMic({ level: 0, since: 0, tick: 0 })
  }
  useEffect(() => { if (listening) startMeter(); else stopMeter(); return () => {} }, [listening])   // eslint-disable-line react-hooks/exhaustive-deps
  const [handsfree, setHandsfree] = useState(false)
  const recRef = useRef(null)                   // the SpeechRecognition run while listening
  const mediaRef = useRef(null)                 // the MediaRecorder run while recording
  const pauseRef = useRef(null)                 // the 1.5 s pause timer after a final result
  const talkRef = useRef({ base: '', finals: '', cancel: false, err: '' })
  const armedRef = useRef(false)                // hands-free: listen again once the answer is done
  const listeningRef = useRef(false)
  const handsfreeRef = useRef(false); handsfreeRef.current = handsfree
  const speakingRef = useRef(false); speakingRef.current = speaking
  useEffect(() => {
    try { setSrOk(!!(window.SpeechRecognition || window.webkitSpeechRecognition)) } catch {}
    try { setRecOk(!!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder)) } catch {}
    try { setHandsfree(localStorage.getItem('cc.handsfree') === '1') } catch {}
  }, [])
  const canTalk = srOk || (recOk && !!(health && health.voice))
  const whyNoTalk = srOk ? '' : !recOk ? 'this browser cannot listen: no speech recognition and no microphone recording'
    : !(health && health.voice) ? 'this browser has no speech recognition; with ELEVENLABS_API_KEY in the bridge env the brain would transcribe a recording' : ''
  const setHandsfreeSaved = (v) => {
    setHandsfree(v); handsfreeRef.current = v
    try { localStorage.setItem('cc.handsfree', v ? '1' : '0') } catch {}
    if (v) armedRef.current = true
    else { armedRef.current = false; if (listeningRef.current) stopListening(true) }
  }
  const clearPause = () => { if (pauseRef.current) { clearTimeout(pauseRef.current); pauseRef.current = null } }
  // A run ended with `text`: it stays in the composer, or hands-free sends it at once.
  const finishTalk = (text) => {
    const st = talkRef.current
    const to = talkToRef.current; talkToRef.current = null; setTalkTo(null)
    if (st.cancel) { st.cancel = false; return }
    const t = (text || '').trim()
    if (to) { setNote(to, t); setSlotFocus(f => ({ id: to, n: ((f && f.n) || 0) + 1 })); return }   // a line slot: kept there, never sent by itself
    setDraft(t)
    if (!handsfreeRef.current) return
    const bad = st.err === 'not-allowed' || st.err === 'service-not-allowed' || st.err === 'audio-capture'
    if (t) { setDraft(''); armedRef.current = true; sendRef.current && sendRef.current(t) }
    else if (!bad) armedRef.current = true   // silence: keep waiting for the owner
  }
  const stopRecording = () => { const m = mediaRef.current; if (!m) return; try { m.recorder.stop() } catch {} }
  const stopListening = (cancel) => {
    talkRef.current.cancel = !!cancel
    clearPause()
    if (recRef.current) { try { cancel ? recRef.current.abort() : recRef.current.stop() } catch {} return }
    if (mediaRef.current) stopRecording()
  }
  const startRecording = async (base) => {
    // No recogniser in this browser: record until a pause (or 60 s), then the bridge transcribes.
    if (!recOk || !(health && health.voice)) { setTalkNote(whyNoTalk || 'this browser cannot listen'); return }
    if (speakingRef.current) stopSpeaking()
    let stream
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }) } catch { setTalkNote('the microphone is not allowed for this page'); return }
    const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'].find(t => { try { return MediaRecorder.isTypeSupported(t) } catch { return false } })
    let recorder
    try { recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream) } catch { stream.getTracks().forEach(t => t.stop()); setTalkNote('could not start recording'); return }
    const chunks = []
    const st = talkRef.current; st.base = base || ''; st.cancel = false; st.err = ''
    const m = { recorder, stream, ctx: null, timer: null, cap: null, heard: false, quiet: 0 }
    try {
      // a pause of about 1.5 s after speech ends the clip, as the recogniser does
      const ctx = new (window.AudioContext || window.webkitAudioContext)()
      const an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(stream).connect(an)
      const buf = new Uint8Array(an.fftSize)
      m.ctx = ctx
      m.timer = setInterval(() => {
        an.getByteTimeDomainData(buf)
        let sum = 0; for (let i = 0; i < buf.length; i++) { const v = (buf[i] - 128) / 128; sum += v * v }
        if (Math.sqrt(sum / buf.length) > 0.02) { m.heard = true; m.quiet = 0 }
        else if (m.heard) { m.quiet += 200; if (m.quiet >= 1500) stopRecording() }
      }, 200)
    } catch {}
    m.cap = setTimeout(stopRecording, 60000)
    recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data) }
    recorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop())
      if (m.timer) clearInterval(m.timer)
      if (m.cap) clearTimeout(m.cap)
      if (m.ctx) { try { m.ctx.close() } catch {} }
      mediaRef.current = null; listeningRef.current = false; setListening(false)
      if (st.cancel || !chunks.length) { st.cancel = false; return }
      const blob = new Blob(chunks, { type: recorder.mimeType || mime || 'audio/webm' })
      if (blob.size > 10 * 1024 * 1024) { setTalkNote('the clip is too long (over 10 MB)'); return }
      const ext = /mp4/.test(blob.type) ? 'm4a' : /ogg/.test(blob.type) ? 'ogg' : 'webm'
      const fd = new FormData(); fd.append('file', blob, 'clip.' + ext)
      setTranscribing(true); setTalkNote('')
      try {
        const r = await fetch('/cc/transcribe', { method: 'POST', body: fd })
        const d = await r.json().catch(() => ({}))
        if (!r.ok || !d.ok) { setTalkNote(d.error || `the bridge answered ${r.status}`); return }
        if (!d.text) setTalkNote('heard nothing')
        finishTalk([st.base, d.text || ''].filter(Boolean).join(' '))
      } catch { setTalkNote('the bridge did not answer') }
      finally { setTranscribing(false) }
    }
    mediaRef.current = m; listeningRef.current = true; setListening(true); setTalkNote('')
    try { recorder.start(250) } catch { mediaRef.current = null; listeningRef.current = false; setListening(false); setTalkNote('could not start recording') }
  }
  // `to`: a line slot's id (LINE-TALK-1): the words go into that slot instead of the composer
  const putTalk = (v) => { const to = talkToRef.current; if (to) setNote(to, v); else setDraft(v) }
  const startListening = (base, to) => {
    if (listeningRef.current || transcribing) return
    talkToRef.current = to || null; setTalkTo(to || null)
    const SR = (typeof window !== 'undefined') && (window.SpeechRecognition || window.webkitSpeechRecognition)
    if (!SR) { startRecording(base); return }
    if (speakingRef.current) stopSpeaking()
    const rec = new SR()
    rec.continuous = true; rec.interimResults = true
    try { rec.lang = navigator.language || 'en-US' } catch {}
    const st = talkRef.current; st.base = (base || '').trim(); st.finals = ''; st.cancel = false; st.err = ''
    rec.onresult = (e) => {
      let finals = '', interim = ''
      for (let i = 0; i < e.results.length; i++) {
        const r = e.results[i]; const t = (r[0] && r[0].transcript) || ''
        if (r.isFinal) finals += t + ' '; else interim += t
      }
      st.finals = finals.trim()
      putTalk([st.base, st.finals, interim.trim()].filter(Boolean).join(' '))
      clearPause()
      // a pause of about 1.5 s after a final result ends the run
      if (st.finals && !interim.trim()) pauseRef.current = setTimeout(() => { pauseRef.current = null; try { rec.stop() } catch {} }, 1500)
    }
    rec.onerror = (e) => {
      const k = (e && e.error) || ''
      st.err = k
      if (k === 'not-allowed' || k === 'service-not-allowed') setTalkNote('the microphone is not allowed for this page')
      else if (k === 'audio-capture') setTalkNote('no microphone found')
      else if (k === 'no-speech') setTalkNote('heard nothing')
      else if (k === 'network') setTalkNote('the browser\'s speech service did not answer')
      else if (k && k !== 'aborted') setTalkNote('listening failed: ' + k)
    }
    rec.onend = () => {
      clearPause(); recRef.current = null; listeningRef.current = false; setListening(false)
      finishTalk([st.base, st.finals].filter(Boolean).join(' '))
    }
    recRef.current = rec; listeningRef.current = true; setListening(true); setTalkNote('')
    try { rec.start() } catch { recRef.current = null; listeningRef.current = false; setListening(false); setTalkNote('could not start listening') }
  }
  const toggleTalk = (base) => {
    if (listening) { stopListening(false); return }
    if (transcribing) return
    if (!canTalk) { setTalkNote(whyNoTalk || 'this browser cannot listen'); return }
    startListening(base)
  }
  // Press to talk (PRESS-TALK-1, 2026-12-03, hbar: "I just press and then talk about it"). A press on an answer (a
  // word's sentence, a quoted phrase, a bold or action phrase via cc-about) puts About this: "<it>" in the composer,
  // the cursor at its end, and listens when this browser can (dictation adds the words after the line, never sends).
  // A second press while nothing else was typed replaces the line; otherwise the new line goes under what is there.
  // While listening, a press before any words were heard swaps the line in place; after words, the run ends (they
  // stay) and a new one starts under them. `swap`: wider / narrower move the same line, no new listening.
  const aboutRef = useRef('')
  const draftNowRef = useRef(''); draftNowRef.current = draft
  const caretEnd = () => setTimeout(() => { const b = boxRef.current; if (!b) return; try { b.focus(); const n = b.value.length; b.setSelectionRange(n, n) } catch {} }, 0)
  const talkAbout = (quote, swap) => {
    if (!quote || !String(quote).trim()) return
    const line = aboutLine(quote)
    const last = aboutRef.current
    aboutRef.current = line
    const place = swap ? swapAbout : placeAbout
    const fill = (base) => {
      const nd = place(base == null ? draftNowRef.current : base, last, line)
      setDraft(nd); draftNowRef.current = nd
      caretEnd()
      if (!swap && canTalk && !transcribing && !listeningRef.current) startListening(nd)
    }
    if (listeningRef.current) {
      const st = talkRef.current
      if (!talkToRef.current && (swap || !st.finals)) { st.base = place(st.base, last, line).trim(); setDraft([st.base, st.finals].filter(Boolean).join(' ') + ' '); caretEnd(); return }
      const said = talkToRef.current ? null : [st.base, st.finals].filter(Boolean).join(' ')
      stopListening(false)
      let n = 0
      const after = () => { if (listeningRef.current && n++ < 25) { setTimeout(after, 60); return } fill(said) }
      setTimeout(after, 60)
      return
    }
    fill(null)
  }
  // "send as is" on a quoted command phrase: the About line goes back out, listening stops, the words go as they are
  const sendAsIs = (text) => {
    const t = String(text || '').trim()
    if (!t) return
    const last = aboutRef.current; aboutRef.current = ''
    if (listeningRef.current && !talkToRef.current) stopListening(true)
    const nd = dropAbout(draftNowRef.current, last)
    setDraft(nd); draftNowRef.current = nd
    if (sendRef.current) sendRef.current(t)
  }
  const aboutFnRef = useRef(null); aboutFnRef.current = talkAbout
  const asIsRef = useRef(null); asIsRef.current = sendAsIs
  useEffect(() => {
    const onAbout = (e) => { if (e.detail && e.detail.quote && aboutFnRef.current) aboutFnRef.current(e.detail.quote) }
    const onAsIs = (e) => { if (typeof e.detail === 'string' && asIsRef.current) asIsRef.current(e.detail) }
    const onPermits = () => loadPending()   // a card allowed or denied from the dock leaves the thread too
    window.addEventListener('cc-about', onAbout); window.addEventListener('cc-send-as-is', onAsIs); window.addEventListener('cc-permits-changed', onPermits)
    return () => { window.removeEventListener('cc-about', onAbout); window.removeEventListener('cc-send-as-is', onAsIs); window.removeEventListener('cc-permits-changed', onPermits) }
  }, [])

  // Hands-free: once armed, listen again as soon as nothing is being said or thought.
  useEffect(() => {
    if (!handsfree || !armedRef.current || !loggedIn) return
    if (speaking || active || listening || transcribing) return
    const t = setTimeout(() => {
      if (!handsfreeRef.current || !armedRef.current || listeningRef.current || speakingRef.current) return
      armedRef.current = false
      startListening('')
    }, 400)
    return () => clearTimeout(t)
  }, [handsfree, speaking, active, listening, transcribing, loggedIn])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { clearPause(); const r = recRef.current; if (r) { try { r.abort() } catch {} } const m = mediaRef.current; if (m) { try { m.recorder.stop() } catch {} } }, [])

  // Typed with a slash: a few things the page handles itself, like the CLI's own commands.
  // Anything else starting with a slash goes to the reasoner (its custom commands still work).
  async function slash(text) {
    const [cmd, ...rest] = text.slice(1).split(/\s+/); const arg = rest.join(' ').trim()
    press('slash', slashName(text, [...SLASH, ...cmds.items]), curRef.current)   // the command word only, never its argument (USAGE-1)
    if (cmd === 'new') { fresh(); return true }
    if (cmd === 'stop') { await stopTurn(); return true }
    if (cmd === 'posture') {
      const r = await fetch('/cc/posture', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ posture: arg }) })
      const d = await r.json().catch(() => ({}))
      const said = d.posture === 'auto' ? 'Posture: auto. Ordinary edits and commands on this box run without a card; sudo and connected-app writes still ask. From the next turn.'
        : d.posture === 'judged' ? 'Posture: judged. Each action is scored by TypeSafe: safe, on request, risk. Above the thresholds it runs and the card shows the numbers; below, it asks. sudo always asks. From the next turn.'
        : 'Posture: cards. Every edit and command on this box asks. From the next turn.'
      setTurns(t => [...t, { who: 'brain', text: r.ok ? said : (d.error || 'not set'), error: !r.ok }])
      loadHealth(); return true
    }
    if (cmd === 'seat' || (cmd === 'model' && !arg)) {
      // SEAT-SWITCH-1: /model alone (and /seat alone) opens the switchboard; /seat <name> is the seat on its default model
      const sw = (arg || '').toLowerCase().trim()
      if (cmd === 'seat' && SEATS.includes(sw)) { pickSeat(sw, ''); setTurns(t => [...t, { who: 'brain', text: `Now ${SEAT_WORD[sw]}, on its default model, for this thread.` }]); return true }
      setSeatNote(cmd === 'seat' && sw ? `No seat called "${arg}". Press one below, or /seat claude, codex, local.` : '')
      setSeatOpen(true); return true
    }
    if (cmd === 'model') {
      // loose: a short name, a family, a seat word ("codex", "open"); the bridge matches against what this brain has
      const r = await fetch('/cc/seats/match', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ q: arg, seat: seatRef.current }) }).catch(() => null)
      const d = r && r.ok ? await r.json().catch(() => ({})) : {}
      const p = d.pick
      const om = !(p && p.usable) ? openMatch(seatSw.cat && seatSw.cat.open, arg) : null
      if (om && om.served) {   // MODELS-1: an open model that answers now switches like any model
        pickSeat('local', om.id)
        setTurns(t => [...t, { who: 'brain', text: `Now Open · ${om.label}, for this thread.` }])
      } else if (om) {         // one that does not runs on a GPU: its card, nothing starts without Da
        setSeatNote(''); seatSw.setFocus('local'); seatSw.setCard(om.id); setSeatOpen(true)
      } else if (p && p.usable) {
        pickSeat(p.seat, p.model)
        setTurns(t => [...t, { who: 'brain', text: `Now ${p.label}${p.model ? '' : ' (its default model)'}, for this thread.` }])
      } else if (p) {
        setSeatNote(`${p.label} cannot answer here yet: ${p.why || 'not set up'}. The step is below.`)
        seatSw.setFocus(p.seat); setSeatOpen(true)
      } else {
        setSeatNote(d.line || (r ? `No model called "${arg}" here.` : 'The bridge did not answer; nothing switched.'))
        setSeatOpen(true)
      }
      return true
    }
    if (cmd === 'pane' && arg) { openPane(arg.startsWith('/') ? arg : '/' + arg); return true }
    if (cmd === 'file') {
      if (!arg) { setTurns(t => [...t, { who: 'brain', text: 'Say which file: /file <path> [where it should go]. The Files pane has a "file this" link on anything under out or in.' }]); return true }
      const [p0, ...rest] = arg.trim().split(/\s+/)
      send(`File this into the world where it belongs and commit (do not push): ${p0}${rest.length ? ` (put it under ${rest.join(' ')})` : ''}`)
      return true
    }
    if (cmd === 'voice') {
      if (!(health && health.voice)) { setTurns(t => [...t, { who: 'brain', text: 'This brain has no voice yet: enter ELEVENLABS_API_KEY in the bridge env on the box and restart the bridge.' }]); return true }
      const a0 = (arg || '').trim()
      if (a0.toLowerCase() === 'list') {
        const r = await fetch('/cc/voices'); const d = await r.json().catch(() => ({}))
        if (!(d.voices || []).length) { setTurns(t => [...t, { who: 'brain', text: 'No voices listed; is the key valid?' }]); return true }
        setTurns(t => [...t, { who: 'brain', text: `Voices on your ElevenLabs account, model ${d.model}. Click one to use it:`, voices: d.voices, currentVoice: d.current_name }])
        return true
      }
      // "/voice <name>", "/voice on <name>", "/voice use <name>": choose by name, turn on, introduce
      const low = a0.toLowerCase()
      const nameArg = low.startsWith('use ') ? a0.slice(4).trim() : low.startsWith('on ') ? a0.slice(3).trim() : (a0 && !['on', 'off', 'list'].includes(low) ? a0 : '')
      if (nameArg) { await chooseVoice(nameArg); return true }
      const on = a0 ? low !== 'off' : !speak
      if (!on) stopSpeaking()
      setSpeakSaved(on)
      setTurns(t => [...t, { who: 'brain', text: on ? 'Voice on. Answers are read aloud as they finish; "listen" under any answer replays it, "stop" stops it.' : 'Voice off.' }])
      return true
    }
    if (cmd === 'thoughts') {
      const on = arg ? !/^(off|stop|no)$/i.test(arg.trim()) : !thoughts
      setThoughts(on)
      setTurns(t => [...t, { who: 'brain', text: on ? 'Just thoughts. Speak, type or attach; each message is filed to the memo tape as a memo and not acted on. You sign the bits on the tape later. /thoughts off to leave.' : 'Back to asking.' }])
      if (on && !listening && !transcribing && canTalk) startListening('')
      return true
    }
    if (cmd === 'talk') {
      const a0 = (arg || '').trim().toLowerCase()
      if (a0.startsWith('free') || a0.startsWith('hands')) {
        if (!canTalk) { setTurns(t => [...t, { who: 'brain', text: whyNoTalk || 'This browser cannot listen.' }]); return true }
        const w = a0.split(/\s+/)[1]; const on = w ? w !== 'off' : !handsfree
        setHandsfreeSaved(on)
        setTurns(t => [...t, { who: 'brain', text: on ? 'Hands-free on. What you say sends by itself; when the answer has finished I listen again. /talk free off to stop.' : 'Hands-free off.' }])
        return true
      }
      if (!canTalk) { setTurns(t => [...t, { who: 'brain', text: whyNoTalk || 'This browser cannot listen.' }]); return true }
      toggleTalk(''); return true
    }
    if (cmd === 'guide') { openPane({ route: '/guide' + (arg ? '?tab=' + encodeURIComponent(arg) : ''), title: 'Guide' }); return true }
    if (cmd === 'files') { openPane({ route: '/files' + (arg ? '?path=' + encodeURIComponent(arg) : (health && health.out ? '?path=' + encodeURIComponent(health.out) : '')), title: 'Files' }); return true }
    if (cmd === 'threads') { openThreads(false); return true }
    if (cmd === 'jobs') {
      const running = jobs.filter(j => j.ended === null), done = jobs.filter(j => j.ended !== null).slice(0, 5)
      const where = (j) => (j.thread && j.thread !== 'unknown' ? (j.thread === curRef.current ? '' : ' (another conversation)') : ' (no conversation)')
      setTurns(t => [...t, { who: 'brain', text: (running.length ? running.map(j => `running: ${j.id} ${j.title}${where(j)}`).join('\n') : 'No job running.') + (done.length ? '\n\nRecent: ' + done.map(j => `${j.id} exit ${j.rc}, ${j.title}${where(j)}`).join('; ') : '') }])
      return true
    }
    // SEATS-2: effort and plan are held on the thread; a new thread takes them with its first message
    const savedThread = cur && !String(cur).startsWith('new') ? cur : null
    const say = (text, error) => setTurns(t => [...t, { who: 'brain', text, ...(error ? { error: true } : {}) }])
    if (cmd === 'effort') {
      const st = seatRef.current
      const lv = (arg || '').toLowerCase().trim()
      if (!['claude', 'codex'].includes(st)) { say(`${SEAT_WORD[st] || st} has no effort setting.`); return true }
      const now = savedThread ? ((curThread && curThread.effort && curThread.effort[st]) || '') : ((newHeld.effort || {})[st] || '')
      if (!lv) { say(`Effort on ${SEAT_WORD[st]} here: ${now || 'its default'}. /effort low, medium, high, xhigh, max, or default.`); return true }
      if (!['low', 'medium', 'high', 'xhigh', 'max', 'default', 'auto'].includes(lv)) { say(`Effort is low, medium, high, xhigh, max or default; not "${arg}".`, true); return true }
      const dflt = lv === 'default' || lv === 'auto'
      if (!savedThread) {
        setNewHeld(h => { const e = { ...(h.effort || {}) }; if (dflt) delete e[st]; else e[st] = lv; return { ...h, effort: e } })
        say(dflt ? `Effort back to ${SEAT_WORD[st]}'s default.` : `Effort ${lv} on ${SEAT_WORD[st]}, from this thread's first message.`); return true
      }
      const r = await fetch('/cc/threads/effort', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: savedThread, seat: st, level: lv }) }).catch(() => null)
      const d = r ? await r.json().catch(() => ({})) : {}
      say(r && r.ok ? (d.effort ? `Effort ${d.effort} on ${SEAT_WORD[st]}, for this thread from its next turn.` : `Effort back to ${SEAT_WORD[st]}'s default for this thread.`) : (d.error || 'The bridge did not answer; nothing changed.'), !(r && r.ok))
      loadThreads(); setCmdTick(t => t + 1); return true
    }
    if (cmd === 'plan') {
      if (seatRef.current !== 'claude') { say('Plan mode is a Claude seat setting. /model claude switches this thread to it.'); return true }
      const off = /^(off|stop|no|build|done)$/i.test(arg)
      const ask = !off && arg && !/^(on|yes)$/i.test(arg) ? arg : ''
      if (!savedThread) setNewHeld(h => ({ ...h, plan: !off }))
      else {
        const r = await fetch('/cc/threads/plan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: savedThread, on: !off }) }).catch(() => null)
        if (!(r && r.ok)) { say('The bridge did not answer; plan mode did not change.', true); return true }
        loadThreads(); setCmdTick(t => t + 1)
      }
      say(off ? 'Plan mode off: the next turns may change things again, through your Allow as always.' : 'Plan mode: the next turns read and plan, and change nothing. /plan off when you want it built.')
      if (ask) setTimeout(() => send(ask), 0)
      return true
    }
    if (seatRef.current === 'claude' && ['context', 'usage', 'cost', 'compact', 'recap', 'mcp', 'goal', 'output-style'].includes(cmd)) {
      if (!savedThread) { say('This thread has no conversation yet; say something first.'); return true }
      const c2 = cmd === 'cost' ? 'usage' : cmd
      const wait = { who: 'brain', text: `/${c2}${c2 === 'compact' ? ': shortening this thread, about a minute' : ''}…`, seatcmd: true }
      setTurns(t => [...t, wait])
      const r = await fetch('/cc/seat-command', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: savedThread, text: `/${c2}${arg ? ' ' + arg : ''}` }) }).catch(() => null)
      const d = r ? await r.json().catch(() => ({})) : {}
      setTurns(t => t.map(x => (x === wait ? { who: 'brain', text: r && r.ok ? d.text : (d.error || 'The bridge did not answer.'), ...(r && r.ok && d.ok !== false ? {} : { error: true }) } : x)))
      setCmdTick(t => t + 1); return true
    }
    if (cmd === 'help' || cmd === '') {
      setTurns(t => [...t, { who: 'brain', text: 'Here: /new (new thread), /model (who answers this thread and on which model: /model alone lists them, /model opus|codex|open|<name> switches), /posture cards|auto|judged (how much your own box asks), /seat claude|codex|local (the seat on its default model), /files, /jobs, /talk (speak instead of typing; /talk free on for hands-free), /voice on|off|list, /guide (the guide and tutorial), /pane /graph (open a pane), /help. Other slash commands go to the reasoner.' }])
      return true
    }
    return false
  }

  // The brain-fix drop box (2026-10-13, hbar: "drop in screenshots and say fix it, in parallel, so we
  // don't get steered away from other systems"). Text and attachments go to a thread of their own whose
  // only scope is the brain's engine and console; this thread carries on untouched.
  async function sendFix(forcedText) {
    let text = (typeof forcedText === 'string' ? forcedText : draft).trim()
    if (!text && files.length === 0) return
    let saved = []
    if (files.length > 0) {
      // any size: over 50 MB goes in resumable pieces (ui/lib/bigUpload.js, VIDEO-DOOR-1)
      setAttaching(files.length)
      const d = await uploadFiles(files, setAttachProg)
      setAttaching(0); setAttachProg('')
      if (!d.ok) { setTurns(t => [...t, { who: 'brain', text: `Could not attach: ${d.error}`, error: true }]); return }
      saved = d.files || []
      setFiles([])
    }
    setDraft('')
    const ask = (text || 'Fix what the screenshot shows.') + (saved.length ? '\n\nAttached on the box: ' + saved.map(f => f.path).join(', ') : '')
    const brief = 'Brain fix, a thread of its own. Scope: only this brain\'s engine and console (the brainfoundry-nous repository); never another system\'s repository and never another thread\'s work. ' +
      'Read any attached screenshot carefully first. Bring the repository up to date with scripts/cc/safe-pull.sh; if it fails, stop and say so. Make the smallest fix that does it, ' +
      'commit by exact path, never push, and add one line to brain-fixes.tsv at the root of the world folder (date, ask, commit, state). ' +
      'End with what changed and whether it needs a push and Update; if you need a decision, end with a <choices> block.\n\nThe ask: ' + ask
    choose({ mode: 'agent', label: 'brain fix: ' + (text || 'screenshot').slice(0, 60), send: brief })
  }

  // One press sends one message (2026-10-22, issue 8 in ops/2026-10-07_brain-use-issues.md): the page
  // used to upload attachments with nothing on screen, the draft still in the box, so a second press
  // sent the message again and re-uploaded the files (-1, -2 copies, "queued" duplicates). Now the box
  // clears at once, an "attaching" line shows, and presses during the hand-off are ignored.
  async function send(forced) {
    if (sendingRef.current) return
    sendingRef.current = true
    try { return await sendOnce(forced, () => { sendingRef.current = false }) } finally { sendingRef.current = false }
  }

  async function sendOnce(forced, release) {
    let text = (typeof forced === 'string' ? forced : draft).trim()
    if (thoughts && typeof forced !== 'string' && !text.startsWith('/')) text = ('just thoughts: ' + text).trim()
    const block = typeof forced === 'string' ? '' : notesBlock()
    if (!text && files.length === 0 && !block) return
    if (paneMode && !(health && typeof health === 'object')) {
      let h = text
      if (block) { h = (h ? h + '\n\n' : '') + block; setNotes([]) }
      if (!h) return
      setHeld(x => (x ? x + '\n\n' + h : h)); if (typeof forced !== 'string') setDraft('')
      return
    }
    if (/^\/fix\b/.test(text)) { await sendFix(text.replace(/^\/fix\b\s*/, '')); return }
    if (text.startsWith('/') && await slash(text)) { setDraft(''); return }
    // "wall" alone (WALL-4): the day opens on the wall; the brain is not asked
    if (typeof forced !== 'string' && files.length === 0 && !block && !paneMode && isWallWord(text)) { setDraft(''); window.location.href = '/wall'; return }
    // a system's say-word alone (SURFACES-1): its card in the thread, the brain is not asked
    if (typeof forced !== 'string' && files.length === 0 && !block) {
      const sf = sayMatch(text, surfacesRef.current)
      if (sf) { setDraft(''); setTurns(t => [...t, { who: 'me', text }, { who: 'surface', surface: sf }]); return }
    }
    // before any sign-in: the start waits for it instead of failing (MEMBERS-14 2026-11-23)
    if (health && !loggedIn && typeof forced === 'string' && !paneMode) { setPendingStart(text); return }
    if (block) { text = (text ? text + '\n\n' : '') + block; setNotes([]) }
    if (typeof forced !== 'string' && files.length > 0) {
      // Attachments go to the box first (in/<date>/), then the message names them.
      const sending = files, keptDraft = draft
      // Any size (VIDEO-DOOR-1 2026-11-24): up to 50 MB in one request as before, bigger files in 8 MB
      // resumable pieces with one progress line "412 of 640 MB" (ui/lib/bigUpload.js).
      setDraft(''); setFiles([]); setAttaching(sending.length)
      const restore = () => { setDraft(d0 => d0 || keptDraft); setFiles(f0 => [...sending, ...f0]) }
      let saved = []
      try {
        const d = await uploadFiles(sending, setAttachProg)
        if (!d.ok) { restore(); setTurns(t => [...t, { who: 'brain', text: `Could not attach: ${d.error}`, error: true }]); return }
        saved = d.files || []
      } finally { setAttaching(0); setAttachProg('') }
      text = (text || 'Look at the attached file.') + '\n\nAttached on the box: ' + saved.map(f => f.path + (f.sha256 ? ` (sha256 ${f.sha256})` : '')).join(', ')
    }
    // A message sent while the thread answers is accepted by the bridge and queued there (2026-10-09):
    // delivered as the next turn the moment the running one ends, in order, cancellable below.
    const realKey = curRef.current && !String(curRef.current).startsWith('new:') && !freshRef.current ? curRef.current : null
    const queueOnServer = async (key) => {
      try {
        const rq = await fetch('/cc/queue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: key, message: text }) })
        if (rq.status !== 202) return false
        const dq = await rq.json().catch(() => ({}))
        srvAtRef.current = Date.now(); setSrv(s0 => ({ ...(s0 || { running: true }), queue: dq.queue || [] }))
        return true
      } catch { return false }
    }
    if ((busy || srvRunning) && realKey) {
      if (await queueOnServer(realKey)) { if (typeof forced !== 'string') setDraft(''); return }
    }
    release()
    // busy from the ref, not the render: a second press before the page re-renders must see the first
    const busyNow = busy || !!(curRef.current && runningRef.current[curRef.current])
    if (busyNow && !realKey) { const qid = `q${Date.now()}`; queueRef.current.push({ qid, text }); if (typeof forced !== 'string') setDraft(''); setTurns(t => [...t, { who: 'me', text, queued: true, qid }]); return }
    if (typeof forced !== 'string') setDraft('')
    // INLINE-1: writing into the thread answers its open cards (the bridge marks its log the same way)
    setTurns(t => [...logAnswerAll(t), { who: 'me', text }])
    // The thread this turn belongs to: the one shown, or a fresh one under a temporary key until
    // the bridge names it in "done".
    const isNew = freshRef.current || !curRef.current
    const key = isNew ? `new:${Date.now()}` : curRef.current
    // the page is no longer blank from this moment, not from the bridge's first byte: Codex takes
    // seconds to answer, and a second press in between opened an orphan thread whose next message
    // came back "That conversation is not on this box any more" (hbar 2026-11-07)
    if (isNew) freshRef.current = false
    let named = !isNew
    // the seat picked on the blank page follows the thread to its temporary key and then its real id;
    // without this it fell back to Claude the moment the thread got a key (hbar 2026-11-07)
    if (isNew) { setSeatPick({ key, seat: seatRef.current, ...(modelRef.current !== undefined ? { model: modelRef.current } : {}) }); showThread(key) }
    markRunning(key, true)
    try {
      const r = await fetch('/cc/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ message: text, new: isNew, thread: isNew ? null : key, stream: true, reasoner: seatRef.current,
                                                   ...(modelRef.current !== undefined ? { model: modelRef.current } : {}),
                                                   ...(isNew && newHeldRef.current.effort && Object.keys(newHeldRef.current.effort).length ? { effort: newHeldRef.current.effort } : {}),
                                                   ...(isNew && newHeldRef.current.plan ? { plan: true } : {}) }) })
      if (isNew) setNewHeld({})
      freshRef.current = false
      let data = null
      if (r.ok && (r.headers.get('content-type') || '').includes('text/event-stream') && r.body) {
        // The bridge streams: text as it forms, one line per tool call, then "done" with
        // the same payload a plain answer carries. The live bubble is the last turn.
        data = await consume(r, key, false)
      } else {
        data = await r.json().catch(() => ({}))
        if (!isNew && (r.status === 202 || (r.status === 409 && data.error === 'busy'))) {
          // the page thought the thread idle, the bridge says it answers: queue instead of refusing
          if (r.status === 202 || await queueOnServer(key)) {
            setTurns(t => (t.length && t[t.length - 1].who === 'me' && t[t.length - 1].text === text ? t.slice(0, -1) : t))
            if (r.status === 202) { srvAtRef.current = Date.now(); setSrv(s0 => ({ ...(s0 || { running: true }), queue: data.queue || [] })) }
            return
          }
        }
        const reply = data.reply || (r.ok ? '(no answer)' : `The bridge answered ${r.status}.`)
        if (curRef.current === key) setTurns(t => [...t, { who: 'brain', text: reply, ms: data.ms, error: !!data.error, proposal: data.proposal || null, meta: (data.meta || data.reasoner) ? { ...(data.meta || {}), seat: data.reasoner || (data.meta && data.meta.reasoner) } : null, pane: data.pane || null }])
        if (data.pane && curRef.current === key) openPane(data.pane)
      }
      if (isNew && data && data.thread) {
        // the new thread has its name now; the page shown under the temporary key follows it
        named = true
        delete runningRef.current[key]
        setSeatPick(p => (p && p.key === key ? { ...p, key: data.thread } : p))
        if (curRef.current === key) showThread(data.thread)
      }
      if (data && data.model_refused) {
        // MODELS-1: the seat's CLI refused the model. The answer is one plain line; the thread is back on the seat's
        // default (the bridge cleared it), and that seat's list opens so the next model is one press away.
        setSeatPick(p => (p ? { ...p, model: '' } : p))
        setSeatNote('Pick a model that answers here:')
        seatSw.setFocus(data.reasoner || seatRef.current); setSeatOpen(true)
      }
      loadLatest()
      loadThreads()
    } catch (e) {
      // A dropped stream (laptop asleep, network switch, proxy timeout) is not a dead bridge: the turn
      // runs on the box regardless. Ask /cc/health before blaming the bridge (hbar 2026-10-26).
      let up = false
      try { up = (await fetch('/cc/health', { cache: 'no-store' })).ok } catch {}
      const msg = up
        ? 'The connection to the box dropped mid-answer; the bridge is up and the turn keeps running there. Its answer shows here when it finishes (or reload the thread).'
        : 'The bridge did not answer and /cc/health is down too. cc-bridge may be restarting; try again in a minute.'
      if (curRef.current === key) setTurns(t => [...t, { who: 'brain', text: msg, error: true }])
    } finally {
      markRunning(key, false)
      // a new thread that never got its id (the record failed, or the turn was dropped): the next
      // message starts a thread again instead of going to a temporary key the bridge never knew
      if (!named && curRef.current === key) freshRef.current = true
      if (curRef.current === key && queueRef.current.length) flushLocal()
      setTimeout(() => pollRef.current && pollRef.current(), 400)
      if (boxRef.current) boxRef.current.focus()
    }
  }

  // A choice button (2026-10-13). "reply" is the next message in this thread. "agent" starts a thread
  // of its own on the bridge, which answers beside this one and shows in the thread list; this page
  // stays where it is and notes the start.
  function choose(c, i) {
    press('choice', choiceName(c, i), curRef.current)   // how it was sent and where it stood, never its words (USAGE-1)
    if (c.mode !== 'agent') { send(c.send); return }
    setTurns(t => [...t, { who: 'brain', text: `Started a thread of its own: **${c.label}**. It answers beside this one and reports back here when it finishes a turn. Started by mistake? The thread list is open: press **stop** on its row.` }])
    openThreads(false)
    // REPORT-1: the new thread is told which thread it was started from, and reports each finished turn back here
    fetch('/cc/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(reportStartBody(c, curRef.current)) })
      .then(r => r.json()).then(d => { if (d && d.reply && (d.error || d.waiting)) setTurns(t => [...t, { who: 'brain', text: d.reply, error: !!d.error }]) })
      .catch(() => {}).finally(() => loadThreads())
    setTimeout(() => loadThreads(), 1500)
  }

  async function fresh() {
    // Allowed while a thread answers: it goes on by itself; this page turns to a blank one.
    freshRef.current = true
    showThread(null)
    if (!paneModeRef.current) { try { await fetch('/cc/new', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }) } catch {} }
    setTurns([])
    keepListPane()
    loadHealth()
    loadThreads()
  }

  async function askAgain(a) {
    try {
      const r = await fetch('/cc/permits/auto/remove', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ platform: a.platform, action_id: a.action_id }) })
      const d = await r.json().catch(() => ({}))
      setAuto(d.auto || [])
    } catch {}
  }

  async function signOut() {
    if (busy) return
    try { await fetch('/cc/logout', { method: 'POST' }) } catch {}
    loadHealth()
  }

  sendRef.current = send
  chooseRef.current = choose
  switchRef.current = switchThread
  // Stop and interrupt (2026-10-06). Esc or "stop" ends the answer in progress; the thread keeps
  // what was said and every finished step, and the next message resumes it. "send now" (or
  // Cmd/Ctrl+Enter while it answers) queues the message and stops the turn, so the message goes
  // in the moment the turn ends: the terminal's interrupt, one turn at a time.
  async function stopTurn() {
    const key = curRef.current
    if (!key || !(runningRef.current[key] || srvRunning)) return false
    const body = String(key).startsWith('new:') ? { run: runIdRef.current[key] || '' } : { thread: key }
    try {
      const r = await fetch('/cc/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      return r.ok
    } catch { return false }
  }
  // Stop any conversation from the thread list (2026-10-16): an agent started by mistake (a ↗ choice)
  // runs as its own thread; this ends its turn without opening it.
  async function stopThread(brain) {
    try { await fetch('/cc/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: brain }) }) } catch {}
    loadThreads(); loadHealth()
  }
  async function cancelQueued(id) {
    const key = curRef.current
    try {
      const r = await fetch('/cc/queue/cancel', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thread: key, id }) })
      const d = await r.json().catch(() => ({}))
      if (d && d.queue) setSrv(s0 => ({ ...(s0 || {}), queue: d.queue }))
    } catch {}
  }
  async function sendNow() {
    await send()
    await stopTurn()
  }

  function onKey(e) {
    if (!draft && !e.metaKey && !e.ctrlKey && !e.altKey && surfaceKey(e.key)) { e.preventDefault(); return }
    if (e.key === 'Escape' && active) { e.preventDefault(); stopTurn(); return }
    if (e.key === 'Escape' && listening) { e.preventDefault(); stopListening(false); return }
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && active && draft.trim()) { e.preventDefault(); sendNow(); return }
    if (slashItems.length) {   // SEATS-2: the "/" list
      if (e.key === 'ArrowDown') { e.preventDefault(); setSlashSel(i => (i + 1) % slashItems.length); return }
      if (e.key === 'ArrowUp') { e.preventDefault(); setSlashSel(i => (i - 1 + slashItems.length) % slashItems.length); return }
      if (e.key === 'Escape') { e.preventDefault(); setSlashShut(draft); return }
      const it = slashItems[Math.min(slashSel, slashItems.length - 1)]
      if (e.key === 'Tab') { e.preventDefault(); takeSlash(it); return }
      // Enter on a whole command runs it; on part of one it takes the highlighted one first
      if (e.key === 'Enter' && !e.shiftKey && !slashItems.some(x => x.c === draft.trim())) { e.preventDefault(); takeSlash(it); return }
    }
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  // SURFACES-1: a card's pad. An address opens beside the chat (the pane); an ask goes into the box, not sent.
  const surfaceOpen = (s, a) => openPane({ route: a.open, title: `${s.name} · ${a.label}` })
  const surfaceAsk = (a) => { setDraft(a.ask); setTimeout(() => { const b = boxRef.current; if (b) { b.focus(); try { b.setSelectionRange(a.ask.length, a.ask.length) } catch {} } }, 0) }
  // keys 1 to 5 press the newest card's pads while the box is empty and that card is the last thing in the thread
  const surfaceKey = (key) => {
    const n = turns.length - 1, t = turns[n]
    if (!t || t.who !== 'surface') return false
    const i = keyIndex(key, t.surface.actions.length)
    if (i < 0) return false
    const a = t.surface.actions[i]
    setSurfHit({ turn: n, i }); setTimeout(() => setSurfHit(h => (h && h.turn === n && h.i === i ? null : h)), 220)
    if (a.kind === 'ask') surfaceAsk(a); else surfaceOpen(t.surface, a)
    return true
  }
  const surfaceKeyRef = useRef(surfaceKey); surfaceKeyRef.current = surfaceKey
  useEffect(() => {
    const k = (e) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      const el = e.target, tag = el && el.tagName
      if (el && (el.isContentEditable || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT')) return
      if (surfaceKeyRef.current(e.key)) e.preventDefault()
    }
    document.addEventListener('keydown', k)
    return () => document.removeEventListener('keydown', k)
  }, [])

  const slimHero = !paneMode && !hidden.hero && !heroShow && turns.length > 2
  // A card waits: open its conversation, or the board beside the chat for a thread still starting.
  const openWaitingCard = () => { const w = ((health && health.runs) || []).find(x => x.waiting && x.thread); if (w && w.thread !== curRef.current) { showThread(w.thread); return } const mine = ((health && health.runs) || []).some(x => x.waiting && x.thread && x.thread === curRef.current); if (!mine) { openPane({ route: '/board', title: 'Board' }); return } if (endRef.current) endRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' }) }
  const footQuiet = !paneMode && hidden.footer && !footOpen
  const urgent = footQuiet ? urgentLines(sysWarn, health) : []
  // The thread list: in the side pane on the console (PANE-1), as a pop-over only inside /panes.
  const threadList = (
    <>
      <input aria-label="Search threads" type="search" value={threadQuery} maxLength={120}
        onChange={e => { threadQueryRef.current = e.target.value; ++threadRequest.current; setThreadQuery(e.target.value) }}
        placeholder="Find a title, words in a chat, or thread ID"
        style={{ width: '100%', boxSizing: 'border-box', background: C.surface, color: C.ink, border: `1px solid ${C.line}`, borderRadius: '6px', padding: '10px', fontFamily: 'inherit' }} />
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'baseline', gap: '6px 14px', margin: '8px 10px 4px' }}>
        <span role="status" title="Title/content: latest 500 sessions, up to 200 matches; register: latest 200. Jobs: latest 200 records."
              style={{ ...mono, color: C.faint, fontSize: '10px', flex: 1, minWidth: 0 }}>
          {threadSearching ? 'Searching…' : showArchived ? `${threads.length} in the archive${threadQuery.trim() ? ' match' : ''}` : `${threads.length} threads`}
        </span>
        <Legend open={legendOpen} onToggle={() => setLegendOpen(o => !o)} mono={mono} faint={C.faint} ink={C.ink} />
        <a data-archive-toggle="1" role="button" tabIndex={0} onClick={toggleArchived} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleArchived() } }}
           title={showArchived ? 'back to the threads' : 'threads quiet for three days, and the ones archived by hand; nothing is deleted'}
           style={{ ...mono, fontSize: '10px', cursor: 'pointer', whiteSpace: 'nowrap', padding: '2px 8px', borderRadius: '10px',
                    border: `1px solid ${showArchived ? C.gold : C.line}`, color: showArchived ? C.gold : C.faint }}>
          {showArchived ? '← threads' : `archive ${archivedCount}`}
        </a>
      </div>
      {showArchived && <p style={{ ...mono, color: C.faint, fontSize: '10px', margin: '0 10px 6px' }}>Press one to open it and go on; a new message brings it back to the list.</p>}
      {threadSearchError && <p role="alert" style={{ color: C.gold, fontSize: '12px', margin: '6px 10px' }}>{threadSearchError}</p>}
      {!threadSearching && !threadGroups.length && <p style={{ color: C.dim, padding: '10px' }}>{showArchived ? (threadQuery.trim() ? 'Nothing in the archive matches.' : 'The archive is empty.') : 'No matching threads in this scope.'}</p>}
      {finishedCount > 0 && (
        <p style={{ ...mono, color: C.faint, fontSize: '10px', margin: '4px 10px 2px', display: 'flex', justifyContent: 'space-between' }}>
          <span>{finishedCount} finished</span>
          <a onClick={toggleHideFinished} title="done, let go, folded or superseded threads, as ruled in ops/threads/verdicts.tsv" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>{hideFinished ? 'show finished' : 'hide finished'}</a>
        </p>
      )}
      {threadGroups.map(g => (
        <div key={g.label}>
          <p style={{ ...mono, color: C.faint, fontSize: '10px', letterSpacing: '0.12em', textTransform: 'uppercase', margin: '6px 10px 2px' }}>{g.label}</p>
          {g.items.map(th => {
            const act = { ...mono, color: C.faint, fontSize: '10px', cursor: 'pointer', textDecoration: 'underline', whiteSpace: 'nowrap' }
            const state = threadState(th, lightOf(th.brain))
            const look = stateLook(state)
            return (
              <div key={th.brain} data-state={state} data-lane={th.lane || ''} className={look.className}
                   style={{ display: 'flex', alignItems: 'baseline', gap: '8px', padding: '7px 10px', borderRadius: '6px', margin: '2px 0', ...look.style }}>
                {renaming === th.brain
                  ? <input autoFocus value={renameVal} onChange={e => setRenameVal(e.target.value)} maxLength={80}
                           onKeyDown={e => { if (e.key === 'Enter') finishRename(th.brain); else if (e.key === 'Escape') setRenaming(null) }}
                           onBlur={() => setRenaming(null)} onClick={e => e.stopPropagation()}
                           style={{ flex: 1, fontSize: '13px', color: C.ink, backgroundColor: 'transparent', border: 'none', borderBottom: `1px solid ${C.line}`, outline: 'none', padding: '0 2px', fontFamily: 'inherit' }} />
                  : <div role="button" tabIndex={0} onClick={() => switchThread(th)} onKeyDown={e => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); switchThread(th) } }}
                       style={{ flex: 1, minWidth: 0, cursor: 'pointer', textDecoration: 'none', color: cur === th.brain ? C.ink : (th.archived ? C.faint : C.dim), fontSize: '13px', lineHeight: 1.4, opacity: FINISHED[th.verdict] ? 0.55 : 1 }}>
                      {state === 'job' && (th.jobs_running || []).length ? null : <StateDot state={state} style={{ marginRight: '7px' }} />}<LaneMark lane={th.lane} style={{ marginRight: '8px' }} />{(state === 'answering' || state === 'waiting') ? <span style={{ ...mono, color: STATE[state].color, fontSize: '10px', marginRight: '8px' }}>{STATE[state].word}</span> : null}<JobsLight jobs={th.jobs_running} />{String(th.title || 'untitled').replace(/^CC:\s*/, '')}
                      <span title={`owner: ${th.task_owner || 'unknown'} · ${th.status || 'unknown'}`} style={{ display: 'block', ...mono, fontSize: '10px', color: C.faint }}>
                        {String(th.brain).slice(0, 8)} · {th.seat || 'unknown'}{th.archived ? (th.archived_by === 'idle' ? ' · archived by itself after three quiet days' : ' · archived by hand') : ''}
                      </span>
                      {(th.child_jobs || []).map(job => <a key={job.id} href={'/cc/jobs/' + encodeURIComponent(job.id)} target="_blank" rel="noreferrer"
                        onClick={e => e.stopPropagation()} title="Open job record and log" style={{ display: 'block', ...mono, fontSize: '10px', color: C.dim }}>
                        {job.title || job.id} · {job.ended ? 'ended' : 'not marked finished'} · job record ↗
                      </a>)}
                      {th.verdict && <span title={th.verdict_note || th.verdict} style={{ ...mono, color: th.verdict === 'continue' ? C.gold : C.faint, fontSize: '10px', marginLeft: '8px', border: `1px solid ${th.verdict === 'continue' ? C.gold : C.line}`, borderRadius: '4px', padding: '0 4px', whiteSpace: 'nowrap' }}>{verdictTag(th)}</span>}
                      <span style={{ ...mono, color: C.faint, fontSize: '10px', marginLeft: '8px' }}>{(th.pinned || th.archived) ? (th.last || th.started || '').slice(0, 10) : clock(th.last || th.started)}</span>
                    </div>}
                {renaming !== th.brain && th.telegram && <span title="the phone is in this conversation (the bridge's Telegram bot)" style={{ ...mono, color: C.faint, fontSize: '10px', border: `1px solid ${C.line}`, borderRadius: '4px', padding: '0 4px', whiteSpace: 'nowrap', flexShrink: 0 }}>telegram</span>}
                {renaming !== th.brain && (
                  <span style={{ display: 'flex', gap: '8px', flexShrink: 0 }}>
                    {th.running && !th.waiting ? <a onClick={() => stopThread(th.brain)} title="end the answer in progress in this conversation; it keeps everything up to here" style={{ ...act, color: C.gold }}>stop</a> : null}
                    <a onClick={() => startRename(th.brain, th.title)} style={act}>rename</a>
                    <a onClick={() => updateThread(th.brain, { pinned: !th.pinned })} style={act}>{th.pinned ? 'unpin' : 'pin'}</a>
                    <a onClick={() => updateThread(th.brain, { archived: !th.archived })} title={th.archived ? 'back to the list; it moves to the archive again after three quiet days' : 'into the archive; nothing is deleted'} style={act}>{th.archived ? 'bring back' : 'archive'}</a>
                  </span>
                )}
              </div>
            )
          })}
        </div>
      ))}
      {(archivedCount > 0 || showArchived) && (
        <p style={{ ...mono, color: C.faint, fontSize: '10px', margin: '8px 10px 4px', borderTop: `1px solid ${C.line}`, paddingTop: '8px' }}>
          {showArchived ? <a onClick={toggleArchived} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>back to the threads</a>
            : <>{archivedCount} in the archive · <a onClick={toggleArchived} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>open</a></>}
        </p>
      )}
    </>
  )
  // TERM-PANE-1: one dock element; below the chat in a slot or a narrow window, beside it on the wide console page
  const termAvail = !!termDoor && surfaceOn(layoutBase, 'terminal')
  const termWhere = termPlace(paneMode, winW)
  const termBeside = term === 'open' && termWhere === 'beside'
  const termDock = term ? <TermDock state={term} where={termWhere} side={paneSide} frac={termFrac} onFrac={onTermFrac} colRef={colRef} feed={termFeed}
                                    onHide={() => setTerm('hidden')} onClose={() => setTerm(null)} narrow={winW < 520} /> : null
  return (
    <LearnCtx.Provider value={learnCtx}>
    <TermCtx.Provider value={termAvail}>
      <Head><title>CC · BrainFoundry</title></Head>
      <style dangerouslySetInnerHTML={{ __html: LIGHT_CSS + ' ' + THREADCOLOR_CSS + ' ' + SURFACE_CSS }} />
      {/* as raw html: a '>' in the css text is escaped by the server and not by the client, a hydration mismatch (BOARD-4) */}
      <style dangerouslySetInnerHTML={{ __html: CC_PHONE_CSS }} />
      <MdPopup />
      <AgentPopup />
      {/* AGENTS-VIS-1: while a turn answers, a spider walks the page; a small one per job still running (off on /cortex) */}
      {!paneMode && <Spiders count={busy ? 1 : 0} small={busy ? (jobs || []).length : 0} />}
      {/* PRESS-TALK-1: what waits on him, in the corner; a word goes into this thread */}
      {!paneMode && loggedIn && <YoursDock top={68} phoneTop={84} onWord={(w) => { if (sendRef.current) sendRef.current(w) }} />}
      <div className={paneMode ? undefined : 'cc-shell'} style={{ display: 'flex', flexDirection: paneSide === 'left' ? 'row-reverse' : 'row', alignItems: 'stretch', minHeight: paneMode ? '100vh' : 'calc(100vh - 60px)' }}>
      <div ref={colRef} className={paneMode ? undefined : 'cc-col'} style={{ padding: paneMode ? '6px 10px 8px' : (slimHero ? '14px 32px 20px' : '28px 32px 20px'), maxWidth: pane || paneMode || termBeside ? 'none' : width, margin: pane || termBeside ? 0 : '0 auto', flex: 1, minWidth: 0,
                    fontFamily, display: 'flex', flexDirection: 'column', height: paneMode ? '100vh' : 'calc(100vh - 60px)', boxSizing: 'border-box' }}>

        <div className="cc-head" style={{ display: paneMode ? 'none' : 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '12px', marginBottom: slimHero ? '6px' : '14px' }}>
          <div style={{ minWidth: '240px' }}>
            {!paneMode && !hidden.hero && <>
            <p className="cc-title" style={{ ...mono, color: C.gold, fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase', margin: slimHero ? 0 : '0 0 4px 0' }}>
              cc · reasoning from inside the brain
              {slimHero && <a onClick={() => setHeroPref(true)} title="Show the full title again; this stays until you hide it" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline', marginLeft: '12px', textTransform: 'none', letterSpacing: 0 }}>show title</a>}
              <a onClick={() => { setHeroPref(false); hide('hero', true) }} title="Hide this title; it comes back with reset layout" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline', marginLeft: '12px', textTransform: 'none', letterSpacing: 0 }}>hide</a>
            </p>
            {!slimHero && <h1 style={{ fontSize: '22px', color: C.ink, margin: 0, fontWeight: 600 }}>{W.title}</h1>}
            </>}
            {paneMode && !curThread && <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: 0 }}>new conversation</p>}
            {curThread && (
              <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '4px 0 0 0', display: 'flex', gap: '8px', alignItems: 'baseline', flexWrap: 'wrap' }}>
                {renaming === 'header'
                  ? <input autoFocus value={renameVal} onChange={e => setRenameVal(e.target.value)} maxLength={80}
                           onKeyDown={e => { if (e.key === 'Enter') finishRename(curThread.brain); else if (e.key === 'Escape') setRenaming(null) }}
                           onBlur={() => setRenaming(null)}
                           style={{ ...mono, fontSize: '11px', color: C.ink, backgroundColor: 'transparent', border: 'none', borderBottom: `1px solid ${C.line}`, outline: 'none', padding: '0 2px', minWidth: '240px' }} />
                  : <span style={{ color: C.dim, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '60vw' }}>{curThread.title || 'untitled'}</span>}
                {renaming !== 'header' && <a onClick={() => startRename('header', curThread.title)} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline', fontSize: '10px' }}>rename</a>}
              </p>
            )}
          </div>
          <div className="cc-chips cc-row" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: '8px', alignItems: 'center', position: 'relative' }}>
            {!paneMode && !hidden.tools && surfaceOn(layoutBase, 'terminal') && <Btn small accent={termOpen} onClick={toggleTerminal} title={termOpen ? 'Fold the terminal into a bar; the shell stays as it is (Ctrl+`)' : 'A shell on your box, beside the conversation (Ctrl+`)'}>terminal</Btn>}
            {!hidden.nav && <>
            {/* the ways of working the layout picked for the home (SURFACES-PICK-1, 2026-11-13); unpicked ones keep their address */}
            {!paneMode && homeButtons(layoutBase, surfacePages).map(b => b.route.startsWith('/cc/files/raw/')
              ? <Btn key={b.id} small accent={!!(pane && pane.route === b.route)} onClick={() => togglePaneRoute(b.route, b.label)} title={b.label + ', beside the conversation'}>{b.label}</Btn>
              : <Btn key={b.id} small onClick={() => { window.location.href = b.route }} title={b.label}>{b.label}</Btn>)}
            {/* INK-BUTTON-1 (2026-12-15, hbar: "I want to access this ink easier ... some button that just easily goes to it") */}
            {!paneMode && <Btn small onClick={() => { window.location.href = '/cc/page/rooms/ink-paper/' }} title="The ink paper: write, the paper answers, each idea goes to its system">ink</Btn>}
            {(surfaceOn(layoutBase, 'sidepane') || paneMode) && (threads.length > 0 || archivedCount > 0) && <Btn small accent={!!(pane && pane.route === '#threads') || showThreads} onClick={() => openThreads(true)} title="Earlier conversations the brain remembers, beside this one; press one to switch">threads</Btn>}
            <Btn small onClick={fresh} title={busy ? 'Start another conversation; this one keeps answering' : 'Start a new conversation'}>new thread</Btn>
            {!paneMode && !hidden.sidebyside && <Btn small onClick={() => { window.location.href = '/panes?from=' + encodeURIComponent(cur && !String(cur).startsWith('new:') ? cur : 'new') }} title="This conversation beside a new one, like terminal windows">side by side</Btn>}
            {!paneMode && !hidden.gallery && <Btn small onClick={() => { window.location.href = cur && !String(cur).startsWith('new:') ? `/gallery?thread=${encodeURIComponent(cur)}` : '/gallery' }} title="Your conversations as a deck: this one in front, the neighbours blurred behind it; arrows or scroll to switch">gallery</Btn>}
            {!paneMode && !hidden.board && surfaceOn(layoutBase, 'sidepane') && <Btn small accent={!!(pane && pane.route === '/board')} onClick={() => togglePaneRoute('/board', 'Board')} title="Mission control beside the chat: one tile per run, with its state, its last line and any card that waits for you">board</Btn>}
            {!paneMode && !hidden.board && surfaceOn(layoutBase, 'sidepane') && <Btn small accent={!!(pane && pane.route === '/cortex')} onClick={() => togglePaneRoute('/cortex', 'Cortex')} title="The agents at work drawn as a brain beside the chat: each region lit by what runs in it, the running work by tag and the event tail">cortex</Btn>}
            {!paneMode && !hidden.board && surfaceOn(layoutBase, 'sidepane') && <Btn small accent={!!(pane && pane.route === '/agents')} onClick={() => togglePaneRoute('/agents', 'Agents')} title="Standing agents beside the chat: create one, it runs on its schedule and files a sitrep">agents</Btn>}
            {turns.length > 0 && (paneMode || surfaceOn(layoutBase, 'sidepane')) && (paneMode
              ? <Btn small title="the whole conversation as markdown: copied, and downloaded as a file" onClick={exportThread}>export</Btn>
              : <Btn small accent={!!(pane && pane.route === '#export')} title="the conversation as a file, beside it: pick markdown, text or json, then download or copy" onClick={() => togglePaneRoute('#export', 'Export')}>export</Btn>)}
            </>}
            {showThreads && (
              <div className="cc-threads-pop" style={{ position: 'absolute', right: 0, top: 'calc(100% + 8px)', width: 'min(420px, 90vw)', maxHeight: '60vh', overflowY: 'auto', backgroundColor: C.card,
                            border: `1px solid ${C.line}`, borderRadius: '10px', padding: '6px', zIndex: 120 }}>
                {threadList}
              </div>
            )}
          </div>
        </div>

        {!paneMode && !hidden.hint && firstRun && !firstRun.complete && loggedIn && <FirstRun steps={firstRun.steps} onOpen={openPane} lang={lang} />}
        {!paneMode && doorsView && loggedIn && turns.length === 0 && doors && doors.length > 0 && <Doors doors={doors} onPick={pickDoor} />}
        {!paneMode && !hidden.hint && loggedIn && turns.length === 0 && (
          <p style={{ margin: '0 0 16px 0', color: C.faint, fontSize: '13px' }}>
            {W.guide[0]}<a onClick={() => openPane({ route: '/guide', title: 'Guide' })} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>{W.guide[1]}</a>{W.guide[2]}
            <a onClick={() => hide('hint', true)} style={{ ...mono, fontSize: '11px', marginLeft: '12px', cursor: 'pointer', textDecoration: 'underline' }}>hide</a>
          </p>
        )}

        {health === false && (
          <div style={{ padding: '12px 16px', backgroundColor: C.card, border: `1px solid ${C.line}`, borderRadius: '10px', marginBottom: '14px' }}>
            <p style={{ margin: 0, color: C.dim, fontSize: '13px', lineHeight: 1.6 }}>
              The reasoner bridge is not answering at <code>/cc/health</code> on this console. The tab is on, the box side is not.
              On the server, run <code>bash scripts/cc/install.sh</code> in the brain directory (docs/CC.md), then reload.
            </p>
          </div>
        )}

        {firstStep && health && <FirstSignIn lang={lang} state={signinOrder} loggedIn={loggedIn} onChange={setSigninOrder} />}
        {health && !loggedIn && (!firstStep || firstStep === 'seat') && (health.signin_proxy
          ? <SignIn health={health} onDone={loadHealth} onRecheck={() => loadHealth(true)} onOpenPane={openPane} />
          : <SeatChoice lang={lang} local={health.local} codex={health.codex} onOpenPane={openPane} codexLogin={CODEX_LOGIN} onChosen={() => loadHealth(true)}>
              <SignInSteps lang={lang} bare loggedIn={loggedIn} onRecheck={recheckSignIn} pendingStart={pendingStart}
                other={<SignIn health={health} onDone={loadHealth} onRecheck={() => loadHealth(true)} onOpenPane={openPane} />} />
            </SeatChoice>)}

        {!paneMode && tgNews && surfaceOn(layoutBase, 'phone') && (
          <div style={{ ...mono, display: 'flex', alignItems: 'baseline', gap: '8px', padding: '6px 12px', marginBottom: '10px', backgroundColor: C.card, border: `1px solid ${C.line}`, borderRadius: '8px', fontSize: '11px', color: C.dim }}>
            <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>From Telegram, {clock(tgNews.last)}: {tgNews.title || 'untitled'}</span>
            <span style={{ color: C.faint }}>·</span>
            <a onClick={tgOpen} title="show that conversation here" style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>open</a>
            <a onClick={tgDismiss} title="hide this until the phone writes again" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>dismiss</a>
          </div>
        )}

        {loggedIn && !hidden.tools && (
          <div style={{ flexShrink: 0, ...(look.accent ? { '--accent': look.accent } : {}) }}>
            <ToolLine look={look} setLook={setLook} text={lookText} density={lookDensity} onFont={pickFont}
              defaults={defaults} onDefault={pickDefaultSkin} scope={skinScope} setScope={setSkinScope}
              posture={health && health.box ? (health.posture || 'cards') : null} setPosture={setPosture}
              small={!!paneMode && String(paneMode).startsWith('sys-') && !paneBig}
              extra={<span style={{ display: 'inline-flex', gap: '8px', alignItems: 'center', marginLeft: 'auto', flexWrap: 'wrap' }}>
                <Chip on={!!look.learn} onClick={() => setLook(look.learn ? (({ learn, ...r }) => r)(look) : { ...look, learn: true })}
                  title="learning mode: bold phrases and code terms get a 'learn' door with a mini lesson (one small side call each, nothing posted here)">learn {look.learn ? 'on' : 'off'}</Chip>
                <Recall />
                {paneMode && termAvail && term !== 'open' && <Chip on={false} onClick={() => setTerm('open')} title="A shell on your box, in the lower half of this pane (Ctrl+`)">terminal</Chip>}
              </span>} />
          </div>
        )}
        {term === 'hidden' && <TermBar onShow={() => setTerm('open')} onClose={() => setTerm(null)} />}

        <div ref={convRef} className="cc-conv" onMouseDown={onConvDown} onMouseMove={onConvMove} onMouseUp={onConvUp} style={{ '--lt-ink': C.ink, '--lt-dim': C.dim, '--lt-accent': C.gold, '--lt-bg': `color-mix(in srgb, ${C.gold} 9%, transparent)`, flex: 1, minHeight: 0, overflowY: 'auto', overflowX: 'hidden', padding: '4px 2px', position: 'relative', '--cc-fs': look.text || (paneMode ? '15px' : textSize),
          ...(look.accent ? { '--accent': look.accent, borderRadius: '8px', backgroundColor: look.tint ? `color-mix(in srgb, ${look.accent} ${look.tint}%, transparent)` : undefined } : {}),
          ...(lookDensity === 'comfortable' ? { '--cc-gap': '8px', '--cc-li': '5px', '--cc-lh': 1.6, '--cc-pad': '12px 16px' } : { '--cc-gap': '6px', '--cc-li': '2px', '--cc-lh': 1.45, '--cc-pad': '10px 14px' }) }}>
          <style dangerouslySetInnerHTML={{ __html: `.cc-md li > p { margin: 0 !important; } .cc-md li > ul, .cc-md li > ol { margin: 2px 0 0 0 !important; } .cc-md > :first-child { margin-top: 0 !important; } .cc-md > :last-child { margin-bottom: 0 !important; } ::highlight(cc-span) { text-decoration: underline; text-decoration-color: ${C.gold}; text-decoration-thickness: 1px; text-underline-offset: 3px; background-color: ${C.gold}1f; } .cc-md li, .cc-md h1, .cc-md h2, .cc-md h3, .cc-md h4, .cc-md tr { cursor: text; } ${LINE_SLOT_CSS}` }} />
          {pick && (
            <span data-pickui="1" onMouseDown={e => e.stopPropagation()} style={{ position: 'absolute', left: pick.x, top: pick.y, zIndex: 50, display: 'inline-flex', gap: '4px' }}>
              {[...(pick.press && pick.quoted && isCommand(pick.quote) ? [['send as is', `send "${pick.quote}" as it is`, () => { sendAsIs(pick.quote); clearSpan(); setPick(null) }, true]] : []),
                ['note', 'a note in the margin on this span: keep it for your next message, or send it now', () => addNote(), true],
                ...(pick.press ? [] : [['ask', 'put the selected words into the composer to ask about them', () => { setDraft(d => (d ? d + '\n' : '') + `About this: "${pick.quote}" `); clearSpan(); setPick(null); if (boxRef.current) boxRef.current.focus() }, true]]),
                ['copy', 'copy the exact words', () => { try { navigator.clipboard.writeText(pick.raw || pick.quote) } catch {} clearSpan(); setPick(null) }, true],
                ...(pick.press ? [['narrower', 'shrink the underlined span', () => stepSpan(-1), pick.level > 0],
                                  ['wider', 'widen the underlined span: phrase, sentence, paragraph (or click it again)', () => stepSpan(1), pick.level < pick.max]] : [])].map(([label, title, fn, on]) => (
                <a key={label} onMouseDown={e => { e.preventDefault(); e.stopPropagation(); if (on) fn() }} title={title}
                   style={{ ...mono, fontSize: '11px', letterSpacing: '0.1em', textTransform: 'uppercase', color: label === (pick.press && pick.quoted && isCommand(pick.quote) ? 'send as is' : 'note') ? '#141210' : (on ? C.ink : C.faint), backgroundColor: label === (pick.press && pick.quoted && isCommand(pick.quote) ? 'send as is' : 'note') ? C.gold : C.card, border: `1px solid ${on ? C.gold : C.line}`, padding: '4px 9px', borderRadius: '6px', cursor: on ? 'pointer' : 'default', boxShadow: '0 2px 10px rgba(0,0,0,0.4)' }}>{label}</a>
              ))}
            </span>
          )}
          {pending.map(p => (
            <div key={p.id} style={{ display: 'flex', justifyContent: 'flex-start', margin: '8px 0' }}>
              <div style={{ maxWidth: width === 'none' && !pane ? '100%' : '78%', padding: '10px 14px', borderRadius: '12px', backgroundColor: C.brain, border: `1px solid ${C.line}`, color: C.ink, fontSize: 'var(--cc-fs, 16px)', lineHeight: 1.6 }}>
                <span style={{ color: C.dim }}>Still waiting for your decision:</span>
                <ProposalCard p={p} onDecide={decide} />
              </div>
            </div>
          ))}
          {turns.length === 0 && loggedIn && quietHome && !paneMode && !firstStep && <DotThread lang={lang} onOpen={b => switchThread(threads.find(t => t.brain === b) || { brain: b })} />}
          {turns.length === 0 && loggedIn && pending.length === 0 && quietHome && !paneMode && !firstStep && (
            <MapCard lang={lang} />
          )}
          {turns.length === 0 && loggedIn && pending.length === 0 && quietHome && !paneMode && !firstStep && (
            <MoveInCards lang={lang} />
          )}
          {turns.length === 0 && loggedIn && pending.length === 0 && quietHome && !paneMode && !firstStep && (
            <ListeningCard lang={lang} />
          )}
          {turns.length === 0 && loggedIn && pending.length === 0 && quietHome && asks.length > 0 && !paneMode && !firstStep && (
            <div className="cc-asks" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 260px), 1fr))', gap: '12px', margin: '4px 0 28px' }}>
              {asks.map((a, i) => (
                <button key={i} onClick={() => send(a.send)} disabled={active} title={a.send}
                  className="cc-ask"
                  style={{ textAlign: 'left', padding: '20px 22px', minHeight: '92px', borderRadius: '16px', backgroundColor: C.card, color: C.ink,
                           border: `1px solid ${C.line}`, cursor: active ? 'default' : 'pointer', fontFamily: 'inherit', lineHeight: 1.35 }}>
                  <span style={{ display: 'block', fontSize: '20px' }}>{a.label}</span>
                  {a.sub && <span style={{ display: 'block', fontSize: '16px', color: 'var(--text-dim, var(--muted))', marginTop: '6px' }}>{a.sub}</span>}
                </button>
              ))}
            </div>
          )}
          {turns.length === 0 && paneMode && hist && hist.key === cur && hist.state !== 'ready' && (
            <p className="cc-opening" role="status" style={{ alignSelf: 'flex-start', width: 'fit-content', maxWidth: '100%', margin: '12px 0', padding: '8px 12px', borderRadius: '10px', backgroundColor: C.card, border: `1px solid ${C.line}`, color: C.ink, fontSize: '14px', lineHeight: 1.5 }}>
              {hist.state === 'failed'
                ? <>This thread could not be read: {hist.why}. Trying again in {hist.wait} s. <a onClick={() => loadHistory(cur)} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>try now</a></>
                : 'Reading this thread…'}
            </p>
          )}
          {turns.length === 0 && paneMode && hist && hist.key === cur && hist.state === 'ready' && !loggedIn && pending.length === 0 && (
            <p className="cc-opening" style={{ width: 'fit-content', margin: '12px 0', padding: '8px 12px', borderRadius: '10px', backgroundColor: C.card, border: `1px solid ${C.line}`, color: C.ink, fontSize: '14px' }}>Nothing said in this thread yet.</p>
          )}
          {turns.length === 0 && loggedIn && pending.length === 0 && !(quietHome && !paneMode) && !(paneMode && hist && hist.key === cur && hist.state !== 'ready') && (
            <p style={{ color: C.faint, fontSize: '14px', lineHeight: 1.7, margin: '24px 0' }}>
              {W.empty}
              {health.session ? ' The previous thread continues.' : ''}
            </p>
          )}
          {turns.map((t, i) => (t.who === 'surface' ? (
            <div key={i} data-turn={i} style={{ display: 'flex', justifyContent: 'flex-start', margin: paneMode ? '6px 0' : '10px 0' }}>
              <div style={{ width: '100%', maxWidth: paneMode ? '100%' : '560px' }}>
                <SurfaceCard s={t.surface} keys={i === turns.length - 1} hit={surfHit && surfHit.turn === i ? surfHit.i : -1}
                  onOpen={(a) => surfaceOpen(t.surface, a)} onAsk={surfaceAsk} />
              </div>
            </div>
          ) : t.who === 'note' ? (
            <div key={i} data-turn={i} style={{ display: 'flex', justifyContent: 'flex-start', margin: paneMode ? '3px 0' : '4px 0' }}>
              <span style={{ ...mono, fontSize: '10px', letterSpacing: '0.12em', textTransform: 'uppercase', color: C.faint, padding: '0 4px' }}>· {t.text}</span>
            </div>
          ) : (
            <div key={i} data-turn={i} style={{ display: 'flex', flexWrap: 'nowrap', alignItems: 'flex-start', justifyContent: t.who === 'me' ? 'flex-end' : 'flex-start', margin: paneMode ? '5px 0' : '8px 0', position: 'relative', paddingRight: room && margin.length ? '266px' : 0, minHeight: room && margin.some(n => n.turn === i) ? `${margin.filter(n => n.turn === i).length * 150}px` : undefined }}>
              {margin.some(n => n.turn === i) && (
                <div style={room ? { position: 'absolute', right: '2px', top: 0, display: 'flex', flexDirection: 'column', gap: '8px', width: '250px', zIndex: 2 }
                                  : { order: t.who === 'me' ? 0 : 2, flex: '0 0 min(280px, 34%)', display: 'flex', flexDirection: 'column', gap: '8px', margin: t.who === 'me' ? '0 10px 0 0' : '0 0 0 10px' }}>
                  {margin.filter(n => n.turn === i).map(noteCard)}
                </div>
              )}
              <div data-bubble="1" style={{
                maxWidth: room ? (paneMode ? '94%' : '78%') : (margin.some(n => n.turn === i) ? '64%' : (paneMode ? '94%' : '78%')), padding: paneMode ? '6px 11px' : 'var(--cc-pad, 10px 14px)', borderRadius: paneMode ? '10px' : '12px', whiteSpace: t.who === 'brain' && (t.job || t.report || t.text) ? 'normal' : 'pre-wrap', wordBreak: 'break-word',
                backgroundColor: t.who === 'me' ? C.me : C.brain, border: `1px solid ${t.error ? C.bad : C.line}`,
                color: t.who === 'me' ? C.meText : C.ink, fontSize: 'var(--cc-fs, 16px)', lineHeight: 'var(--cc-lh, 1.45)', opacity: t.queued ? 0.55 : 1,
              }}>
                {t.report && <ReportCard report={t.report} onOpenHere={(rp) => switchThread({ brain: rp.child })} />}
                {(t.job || t.report) && t.logId && <CardState answered={t.answered} onAnswered={() => markAnswered(t)} />}
                {t.job && <JobCard job={t.job} onOpen={(path) => openPane({ route: '/files?path=' + encodeURIComponent(path), title: 'Files' })}
                  onTalk={(j) => { setDraft(d => (d ? d + '\n' : '') + `About job ${j.id} (${j.title}): `); if (boxRef.current) boxRef.current.focus() }} />}
                {t.queued && <div style={{ ...mono, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: C.gold, margin: '0 0 4px 0' }}>queued · <a onClick={() => { queueRef.current = queueRef.current.filter(x => x.qid !== t.qid); setTurns(ts => ts.filter(x => x.qid !== t.qid)) }} style={{ cursor: 'pointer', textDecoration: 'underline' }}>cancel</a></div>}
                {t.who === 'brain' ? (t.text ? <BrainText text={t.text} live={t.live} onChoice={choose} pane={t.pane} cur={cur} /> : (t.live ? <span style={{ color: C.dim, fontStyle: 'italic' }}>working{t.model ? ` with ${shortModel(t.model)}` : ''}…</span> : null)) : (t.who === 'me' && t.text ? <LinkedText text={t.text} /> : t.text)}
                {t.voices && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
                    {t.voices.map(v => (
                      <a key={v.id} onClick={() => chooseVoice(v.name)} title={v.labels || ''} style={{ ...mono, fontSize: '12px', padding: '4px 10px', borderRadius: '14px', border: `1px solid ${v.name === (health && health.voice_name) ? C.gold : C.line}`, color: v.name === (health && health.voice_name) ? C.gold : C.dim, cursor: 'pointer' }}>{v.name}</a>
                    ))}
                  </div>
                )}
                {t.asks && t.asks.map(a => <ProposalCard key={a.id} p={a} onDecide={decide} />)}
                {t.proposal && <ProposalCard p={t.proposal} onDecide={decide} />}
                {t.who === 'brain' && t.steps && t.steps.length > 0 && (
                  <div style={{ ...mono, color: C.faint, fontSize: '11px', marginTop: '6px', lineHeight: 1.6 }}>
                    {(t.live ? t.steps.slice(-3) : t.steps.slice(-6)).map((s, j) => <div key={j}>{s}</div>)}
                    {!t.live && t.steps.length > 6 ? <div>and {t.steps.length - 6} more</div> : null}
                  </div>
                )}
                {t.who === 'brain' && typeof t.ms === 'number' && (
                  <div style={{ ...mono, color: C.faint, fontSize: '11px', marginTop: '6px' }}>
                    {(t.ms / 1000).toFixed(1)} s{t.meta && (t.meta.model || t.meta.seat) ? <span data-answeredby="1"> · {answeredBy(t.meta)}</span> : ''}{t.meta && (t.meta.in || t.meta.cached) ? ` · ${kTok(t.meta.in)} in${t.meta.cached ? ` (+${kTok(t.meta.cached)} cached)` : ''} · ${kTok(t.meta.out)} out` : ''}{t.meta && t.meta.steps > 1 ? ` · ${t.meta.steps} steps` : ''}{t.sources && t.sources.length ? <span title={t.sources.join('\n')}> · <a onClick={() => openPane({ route: '/graph', title: 'Memory' })} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>{t.sources.length} memor{t.sources.length === 1 ? 'y' : 'ies'} used</a></span> : null} · <CopyLink text={t.text} label="copy" style={{ fontSize: 'inherit', letterSpacing: 'normal', textTransform: 'none' }} />
                    {health && health.voice && t.text ? <> · <a onClick={() => (speaking ? stopSpeaking() : say(t.text))} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>{speaking ? 'stop' : 'listen'}</a></> : null}
                  </div>
                )}
              </div>
            </div>
          )))}
          {notes.filter(n => n.kind === 'line' && hostsRef.current[n.id]).map(n => createPortal(
            <LineSlot slot={n} listening={listening && talkTo === n.id} hearing={mic.level > 0.08} canMic={canTalk}
              others={notes.filter(x => x.id !== n.id && String(x.text || '').trim()).length + (draft.trim() ? 1 : 0)}
              focus={slotFocus && slotFocus.id === n.id ? slotFocus.n : 0}
              onText={setNote} onSend={() => send()} onClose={slotClose} onMic={slotMic} />,
            hostsRef.current[n.id].host, n.id))}
          {srv && srv.queue && srv.queue.map(q => (
            <div key={q.id} style={{ display: 'flex', justifyContent: 'flex-end', margin: paneMode ? '5px 0' : '8px 0' }}>
              <div style={{ maxWidth: paneMode ? '94%' : '78%', padding: paneMode ? '6px 11px' : '10px 14px', borderRadius: paneMode ? '10px' : '12px', whiteSpace: 'pre-wrap', wordBreak: 'break-word', backgroundColor: C.me, border: `1px solid ${C.line}`, color: C.meText, fontSize: 'var(--cc-fs, 16px)', lineHeight: 1.6, opacity: 0.55 }}>
                <div style={{ ...mono, fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: C.gold, margin: '0 0 4px 0' }}>queued · <a onClick={() => cancelQueued(q.id)} style={{ cursor: 'pointer', textDecoration: 'underline' }}>cancel</a></div>
                {q.message}
              </div>
            </div>
          ))}
          {active && !(turns.length && turns[turns.length - 1].live) && <div style={{ color: C.dim, fontSize: '13px', fontStyle: 'italic', margin: '8px 0' }}>thinking on the box…</div>}
          <div ref={endRef} />
        </div>

        {slashItems.length > 0 && <SlashList items={slashItems} sel={Math.min(slashSel, slashItems.length - 1)} onPick={takeSlash} onHover={setSlashSel} seatName={SEAT_WORD[seat] || seat} />}
        {/* the quiet console (2026-11-12): with the footer hidden, the status line shows only while an answer runs */}
        {!paneMode && (active || !footQuiet || (srv && srv.slot_wait)) && (() => {
          const live = [...turns].reverse().find(x => x.live)
          // LABEL-1 (2026-12-04, thread b18d651a): queued messages while every slot on the box answers is not "idle"
          const sw = !active && srv && srv.thread === cur && srv.slot_wait ? srv.slot_wait : null
          const last = [...turns].reverse().find(x => x.who === 'brain' && !x.live && x.ms)
          return (
            <p style={{ ...mono, fontSize: '11px', margin: '12px 0 0 0', color: active ? C.gold : C.faint, display: 'flex', gap: '10px', alignItems: 'baseline' }}>
              <span style={{ display: 'inline-block', width: '8px', height: '8px', borderRadius: '50%', backgroundColor: active ? C.gold : C.line, animation: active ? 'ccpulse 1.2s ease-in-out infinite' : 'none' }} />
              {active
                ? (() => {
                    // elapsed and steps come from the bridge when it reports the run (it knows turns started elsewhere, and subagents), else from this page
                    const sr = srvRunning && srv.run ? srv.run : null
                    const ms = sr ? sr.seconds * 1000 + (Date.now() - srvAtRef.current) : (busySince ? Date.now() - busySince : null)
                    const nSteps = sr ? sr.steps : (live && live.steps ? live.steps.length : 0)
                    const lastStep = sr ? sr.last : (live && live.steps && live.steps.length ? String(live.steps[live.steps.length - 1]) : '')
                    const nq = srv && srv.queue ? srv.queue.length : 0
                    return <span>answering{ms !== null ? ` for ${fmtElapsed(ms)}` : ''}{nSteps ? ` · ${nSteps} step${nSteps === 1 ? '' : 's'}` : (live && live.text ? ' · writing' : ' · thinking')}{sr && sr.agents ? ` · ${sr.agents} subagent${sr.agents === 1 ? '' : 's'}` : ''}{nq ? ` · ${nq} queued` : ''}{lastStep ? ` · last: ${lastStep.slice(0, 90)}` : ''}</span>
                  })()
                : sw
                ? <span data-slot-wait style={{ color: C.gold }} title="Messages here wait until one of the answering conversations finishes; they start by themselves, nothing is lost">waiting for a free slot ({sw.answering} of {sw.max_runs} answering){sw.position ? ` · ${sw.position} in line` : ''}{(sw.threads || []).filter(t => t.thread !== cur).map(t => <span key={t.thread}> · <a onClick={() => switchThread({ brain: t.thread, running: true })} style={{ cursor: 'pointer', textDecoration: 'underline' }}>{t.title || String(t.thread).slice(0, 8)}</a></span>)}</span>
                : <span>idle{last ? ` · last answer ${(last.ms / 1000).toFixed(1)} s${last.meta && last.meta.steps > 1 ? `, ${last.meta.steps} steps` : ''}` : ''}</span>}
              {srv && srv.thread === cur ? <JobsLight jobs={srv.jobs_running} fontSize="11px" /> : null}
              <style>{`@keyframes ccpulse { 0%,100% { opacity: 1 } 50% { opacity: 0.25 } }`}</style>
            </p>
          )
        })()}
        {notes.filter(n => n.text.trim()).length > 0 && (
          <p style={{ ...mono, color: C.gold, fontSize: '11px', margin: '12px 0 0 0' }}>{notes.filter(n => n.text.trim()).length} remark{notes.filter(n => n.text.trim()).length === 1 ? '' : 's'}{margin.some(n => n.text.trim()) && !notes.some(n => n.kind === 'line' && n.text.trim()) ? ' in the margin' : ''} go{notes.filter(n => n.text.trim()).length === 1 ? 'es' : ''} with your next message · <a onClick={() => setNotes([])} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>clear</a></p>
        )}
        {latest.length > 0 && (!paneMode || paneDetails) && !(quietHome && !paneMode) && (
          <p className="cc-row" style={{ ...mono, color: C.faint, fontSize: '11px', margin: '12px 0 0 0', display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'baseline' }}>
            <span>latest:</span>
            {latest.map(f => (
              <a key={f.path} onClick={() => openPane({ route: '/files?path=' + encodeURIComponent(f.path), title: 'Files' })} title={f.path}
                style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline', maxWidth: '220px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.name}</a>
            ))}
          </p>
        )}
        {paneMode && paneDone.length > 0 && !draft && (
          <div className="cc-row cc-pane-done" aria-label="already done in this system" style={{ margin: '8px 0 0 0', fontSize: '12px', lineHeight: 1.45, color: C.faint }}>
            {paneDone.map((x, i) => (
              <div key={i} style={{ display: 'flex', gap: '8px', minWidth: 0 }}>
                <span style={{ ...mono, fontSize: '11px', flex: 'none' }}>{x.when}</span>
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }} title={x.what}>{x.what}</span>
              </div>
            ))}
          </div>
        )}
        {/* The panel (hbar 2026-10-24): four doors above the composer. Three send a fixed ask; the fourth is a mode.
            Hidden with the input's buttons (2026-11-12, HANDOFF-2): a quiet console has no buttons around the input. */}
        {loggedIn && !(hidden.inputbuttons && !paneMode) && (
          <div className="cc-row" style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', alignItems: 'center', marginTop: paneMode ? '6px' : '10px' }}>
            <Btn small onClick={() => send(PANEL.threads)} disabled={active} title="What the other threads did: done, running, open, owed by you">{(() => {
              // one light for the other threads: pulsing while any of them works (a turn, else a job), a fade when one just finished
              const others = Object.entries((activity && activity.threads) || {}).filter(([k]) => k !== cur).map(([, v]) => v)
              const w = others.find(v => v.state === 'working' && v.via === 'turn') || others.find(v => v.state === 'working') || others.find(v => v.state === 'done') || null
              return <Light a={w} style={{ marginRight: '6px' }} title={w ? `${others.filter(v => v.state === 'working').length} other thread(s) working` : 'the other threads are idle'} />
            })()}read the threads</Btn>
            <Btn small onClick={() => send(PANEL.where)} disabled={active} title="This thread's last state in five lines">where were we?</Btn>
            <Btn small onClick={() => send(PANEL.decide)} disabled={active} title="The open tracks with a probability each, and one recommendation">help decide</Btn>
            {(thoughts || surfaceOn(layoutBase, 'thoughts')) && <Btn small accent={thoughts} onClick={() => slash(thoughts ? '/thoughts off' : '/thoughts on')} title="Speak, type or attach; filed to the memo tape, not acted on">{thoughts ? 'thoughts: on' : 'just thoughts'}</Btn>}
          </div>
        )}
        {/* SEAT-SWITCH-1: the switchboard opens just above the composer (the pill below, in the composer row) */}
        {loggedIn && seatSw.board}
        {/* The composer wraps on a phone (360 px): the textarea takes the first row, the buttons the next. */}
        {/* CORNERS-2: the composer row is an obstacle of the corner stacks; the answers chip and every corner member sit above it, never on the text. */}
        <div data-corner-obstacle="composer" style={{ display: 'flex', flexWrap: paneMode ? 'nowrap' : 'wrap', gap: paneMode ? '6px' : '8px', alignItems: 'flex-end', marginTop: paneMode ? '6px' : '12px' }}>
          <textarea ref={boxRef} value={draft} onChange={e => { if (checking && !curRef.current) earlyTypedRef.current = true; setDraft(e.target.value) }} onKeyDown={onKey} rows={paneMode ? 1 : 2}
            placeholder={checking && !listening ? (health === false ? 'your brain has not answered yet; type, it sends when it does' : 'opening; type now, it sends when your brain answers') : thoughts && loggedIn && !listening ? 'just thoughts; speak, type or attach: filed to the memo tape, not acted on. /thoughts off to leave.' : paneMode && loggedIn && !listening ? (active ? 'answering; Enter queues, Cmd+Enter sends now' : 'Ask your brain') : !loggedIn ? (healthKnown ? 'connect a reasoner first' : health === false ? 'the bridge is not answering yet' : 'opening') : listening ? (srOk ? 'listening; a pause ends it, or press stop' : 'recording; a pause ends it, or press stop') : active ? 'thinking; Enter queues for when it ends, Cmd/Ctrl+Enter or "send now" interrupts, Esc stops.' : W.ask}
            disabled={!canType}
            onDragOver={e => { e.preventDefault() }} onDrop={e => { e.preventDefault(); setFiles(f => [...f, ...Array.from(e.dataTransfer.files || [])]) }}
            onPaste={e => { const fs = Array.from((e.clipboardData && e.clipboardData.files) || []); if (fs.length) { e.preventDefault(); setFiles(f => [...f, ...fs]) } }}
            style={{ flex: paneMode ? '1 1 auto' : '1 1 240px', minWidth: 0, resize: paneMode ? 'none' : 'vertical', minHeight: paneMode ? '34px' : '48px', maxHeight: paneMode ? '132px' : '50vh',   /* CORNERS-2: dragged taller it stops at half the window, so the conversation and the corner chips keep room above it */ padding: paneMode ? '6px 10px' : '10px 12px', borderRadius: '10px', backgroundColor: C.card, color: C.ink,
                     border: `1px solid ${listening || thoughts ? C.gold : C.line}`, fontFamily: 'inherit', fontSize: look.text || (paneMode ? '15px' : textSize), lineHeight: 1.5, outline: 'none' }} />
          <input ref={fileRef} type="file" multiple style={{ display: 'none' }} onChange={e => { setFiles(f => [...f, ...Array.from(e.target.files || [])]); e.target.value = '' }} />
          {/* who answers, at rest: one pill, few words; one press opens the list above (SEAT-SWITCH-1) */}
          {/* its own slim line right above the box (order -1), so the box keeps its width; inline in a narrow pane */}
          {loggedIn && <span style={paneMode ? { flex: '0 0 auto', alignSelf: 'center' } : { flex: '0 0 100%', order: -1, display: 'flex', minWidth: 0 }}>{seatSw.pill}{!paneMode && <RestWords words={restWords} onPress={() => { setDraft('/'); setSlashShut(null); boxRef.current && boxRef.current.focus() }} />}</span>}
          {/* the quiet console (2026-11-06): with the input buttons hidden, Enter sends, drop or paste attaches,
              voice runs hands-free and Esc stops; a stop shows only while an answer runs */}
          {hidden.inputbuttons && active && (paneMode
            ? <IconBtn onClick={stopTurn} title="Stop the answer in progress (Esc). The thread keeps everything up to here."><IcoStop /></IconBtn>
            : <Btn onClick={stopTurn} title="Stop the answer in progress (Esc). The thread keeps everything up to here.">{W.stop}</Btn>)}
          {!paneMode && !hidden.inputbuttons && (
          <div style={{ display: 'flex', gap: '8px', flex: '0 0 auto', marginLeft: 'auto' }}>
            <Btn onClick={() => fileRef.current && fileRef.current.click()} disabled={!loggedIn} title="Attach files; they land on your box and the brain reads them there">{W.attach}</Btn>
            <Btn onClick={() => toggleTalk(draft)} disabled={!loggedIn || transcribing} accent={listening}
              title={listening ? 'Stop listening' : canTalk ? (srOk ? 'Speak; the words appear here as you talk' : 'Record; the bridge transcribes the clip') : (whyNoTalk || 'this browser cannot listen')}>
              {listening ? W.stop : transcribing ? 'hearing' : W.talk}
            </Btn>
            {active && <Btn onClick={stopTurn} title="Stop the answer in progress (Esc). The thread keeps everything up to here.">{W.stop}</Btn>}
            {active && (draft.trim() || files.length > 0) && <Btn onClick={sendNow} title="Stop the answer and send this now (Cmd/Ctrl+Enter)">send now</Btn>}
            {/* the "fix the brain" button left the send row 2026-10-23 (hbar: never used); /fix does the same */}
            <Btn primary onClick={send} disabled={(!draft.trim() && files.length === 0) || !canType}>{active && draft.trim() ? 'queue' : W.send}</Btn>
          </div>
          )}
          {paneMode && !hidden.inputbuttons && (
            <div style={{ display: 'flex', gap: '4px', flex: '0 0 auto', alignItems: 'flex-end' }}>
              <IconBtn onClick={() => fileRef.current && fileRef.current.click()} disabled={!loggedIn} title="Attach files; they land on your box and the brain reads them there"><IcoClip /></IconBtn>
              <IconBtn onClick={() => toggleTalk(draft)} disabled={!loggedIn || transcribing} on={listening}
                title={listening ? 'Stop listening' : canTalk ? (srOk ? 'Speak; the words appear here as you talk' : 'Record; the bridge transcribes the clip') : (whyNoTalk || 'this browser cannot listen')}><IcoMic /></IconBtn>
              {active && <IconBtn onClick={stopTurn} title="Stop the answer in progress (Esc). The thread keeps everything up to here."><IcoStop /></IconBtn>}
              <IconBtn primary onClick={active && (draft.trim() || files.length > 0) ? sendNow : send} disabled={(!draft.trim() && files.length === 0) || !canType}
                title={active ? 'Stop the answer and send this now (Cmd/Ctrl+Enter); Enter alone queues it' : 'Send (Enter)'}><IcoSend /></IconBtn>
            </div>
          )}
        </div>
        {held && (
          <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '6px 0 0 0' }} title={held}>
            held: sends when your brain answers · <a onClick={() => { setDraft(d => (d ? held + '\n' + d : held)); setHeld(null) }} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>take it back</a>
          </p>
        )}
        {(listening || transcribing || talkNote) && (
          <p style={{ ...mono, color: listening ? C.gold : C.faint, fontSize: '11px', margin: '6px 0 0 0' }}>
            {listening ? (
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
                <span>{(srOk ? 'listening' : 'recording') + (handsfree ? ' (hands-free)' : '')}</span>
                <span style={{ display: 'inline-flex', gap: '2px', alignItems: 'flex-end', height: '12px' }}>
                  {[0.08, 0.2, 0.35, 0.5, 0.65, 0.8, 0.92].map((th, i) => <span key={i} style={{ width: '4px', height: `${4 + i * 1.2}px`, borderRadius: '1px', backgroundColor: mic.level >= th ? C.gold : C.line, transition: 'background-color 80ms' }} />)}
                </span>
                <span style={{ color: mic.level > 0.08 ? C.gold : C.faint }}>{mic.level > 0.08 ? 'hearing you' : 'quiet'}</span>
                {mic.since ? <span style={{ color: C.faint }}>{Math.floor((mic.tick - mic.since) / 1000)} s</span> : null}
                {!srOk ? <span style={{ color: C.faint }}>· the words appear when you stop</span> : null}
              </span>
            ) : transcribing ? 'the bridge is transcribing the clip' : talkNote}
          </p>
        )}
        {attaching > 0 && (
          <p style={{ ...mono, color: C.dim, fontSize: '11px', margin: '8px 0 0 0' }}>{attachProg ? `uploading ${attachProg}` : `attaching ${attaching} file${attaching === 1 ? '' : 's'}`}, sending right after</p>
        )}
        {files.length > 0 && (
          <p style={{ ...mono, color: C.dim, fontSize: '11px', margin: '8px 0 0 0', display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            {files.map((f, i) => <span key={i} style={{ border: `1px solid ${C.line}`, borderRadius: '8px', padding: '2px 8px', display: 'inline-flex', alignItems: 'center' }}><ChipThumb file={f} />{f.name} · {f.size >= 1024 * 1024 ? fmtMB(f.size) : (f.size / 1024).toFixed(0) + ' KB'} <a onClick={() => setFiles(x => x.filter((_, j) => j !== i))} style={{ cursor: 'pointer', color: C.faint }}>x</a></span>)}
          </p>
        )}
        {footQuiet && (
          <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '6px 0 0 0', display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'baseline' }}>
            {urgent.map(u => <span key={u.kind}><a onClick={() => (u.kind === 'disk' ? openPane({ route: '/system', title: 'System' }) : u.kind === 'docs' ? openPane({ route: '/upload', title: 'Knowledge' }) : openWaitingCard())}
              style={{ color: '#d4b86a', cursor: 'pointer', textDecoration: 'underline', fontWeight: u.kind === 'cards' ? 600 : undefined }}>{u.text}</a></span>)}
            <span style={{ marginLeft: 'auto' }}><a onClick={() => setFootOpen(true)} title="the status lines: voice, jobs, details, layout" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'none', letterSpacing: '0.2em' }}>···</a></span>
          </p>
        )}
        {/* CORNERS-2: the links under the composer belong to the bar: corner members sit above them too */}
        <div data-corner-obstacle="composer-foot" style={paneMode ? { display: paneDetails ? 'block' : 'none', maxHeight: '45vh', overflowY: 'auto', borderTop: `1px solid ${C.line}`, marginTop: '6px', paddingBottom: '4px' } : footQuiet ? { display: 'none' } : undefined}>
        <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '10px 0 0 0', display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
          {showDetails && <span>{health && health.session ? 'thread continues across reloads' : 'a new thread starts with your first message'}</span>}
          {showDetails && health && health.tools ? <span><a onClick={() => setShowTools(s => !s)} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>{health.tools.split(',').length} tools without a card</a></span> : null}
          {showDetails && health && typeof health.memory === 'boolean' ? <span>memory {health.memory ? 'on' : 'off'}</span> : null}
          {!paneMode && sysWarn.length > 0 ? <span><a onClick={() => openPane({ route: '/system', title: 'System' })} style={{ color: '#d4b86a', cursor: 'pointer', textDecoration: 'underline' }}>{sysWarn[0]}{sysWarn.length > 1 ? ` (+${sysWarn.length - 1})` : ''}</a></span> : null}
          {!paneMode && health && health.voice ? <span><a onClick={() => { if (speak) stopSpeaking(); setSpeakSaved(!speak) }} style={{ color: speak ? C.gold : C.dim, cursor: 'pointer', textDecoration: 'underline' }}>voice {speak ? 'on' : 'off'}</a>{health.voice_name ? ` (${health.voice_name})` : ''}</span> : null}
          {!paneMode && !hidden.handsfree && loggedIn && canTalk ? <span><a onClick={() => setHandsfreeSaved(!handsfree)} title="What you say sends by itself; after the answer has finished speaking, listening restarts" style={{ color: handsfree ? C.gold : C.dim, cursor: 'pointer', textDecoration: 'underline' }}>hands-free {handsfree ? 'on' : 'off'}</a></span> : null}
          {showDetails && usage && usage.today ? <span><a onClick={() => openPane({ route: '/system', title: 'System' })} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>today {usage.today.turns} turn{usage.today.turns === 1 ? '' : 's'} · {kTok(usage.today.in)} in · {kTok(usage.today.out)} out{usage.today.cost !== null && usage.today.cost !== undefined ? ` · $${usage.today.cost.toFixed(2)}` : ''}</a></span> : null}
          {showDetails && health && health.hands ? <span>hands: {health.hands}{health.writes ? ' · writes need your Send' : ' · read only'}</span> : null}
          {showDetails && health && health.box ? <span title="how much your brain asks before it acts on this box (every conversation, from the next message)">asks: {POSTURE_PLAIN.map(([p, words]) => <React.Fragment key={p}>{p === 'cards' ? '' : ' · '}<a onClick={() => setPosture(p)} style={{ color: (health.posture || 'cards') === p ? C.gold : C.faint, cursor: 'pointer', textDecoration: 'underline', fontWeight: (health.posture || 'cards') === p ? 600 : undefined }}>{words}</a></React.Fragment>)}</span> : null}
          {!paneMode && stripItems(otherJobs, [], hiddenJobs).length ? (() => { const items = stripItems(otherJobs, [], hiddenJobs); const first = items[0]; return <span title="A job started by another conversation finished; its tile is there, not here. The board lists every job.">{stripLabel(items)}{first.href ? <> · <a href={first.href} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>open</a></> : null} · <a onClick={() => hideJob(first)} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>dismiss</a>{items.length > 1 ? <> · <a onClick={() => openPane({ route: '/board', title: 'Board' })} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>board</a></> : null}</span> })() : null}
          {!paneMode && health && (health.runs || []).some(r => r.thread !== cur) ? <span><a onClick={() => openThreads(false)} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>{(() => { const n = (health.runs || []).filter(r => r.thread !== cur).length; return n === 1 ? 'another conversation is answering' : `${n} other conversations are answering` })()}</a></span> : null}
          {health && health.cards_waiting > 0 ? <span><a onClick={openWaitingCard} title="open the card: its conversation, or the board beside the chat for a thread still starting" style={{ color: '#d4b86a', cursor: 'pointer', textDecoration: 'underline', fontWeight: 600 }}>{health.cards_waiting === 1 ? 'a card waits for you' : `${health.cards_waiting} cards wait for you`}</a></span> : null}
          {health && health.ingest && health.ingest.pending > 0 ? <span><a onClick={() => openPane({ route: '/upload', title: 'Knowledge' })} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>{health.ingest.pending} document{health.ingest.pending === 1 ? '' : 's'} wait for your approval</a></span> : null}
          {health && health.out && !hidden.files ? <span><a onClick={() => openPane({ route: '/files?path=' + encodeURIComponent(health.out), title: 'Files' })} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>files</a>{jobs.some(j => j.ended === null) ? ` · ${jobs.filter(j => j.ended === null).length} job${jobs.filter(j => j.ended === null).length === 1 ? '' : 's'} running` : ''}</span> : null}
          {showDetails && loggedIn && health.auth.email ? <span>connected as {health.auth.email} · <a onClick={signOut} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>disconnect</a></span> : null}
          <span><a onClick={() => (paneMode ? setPaneDetails(false) : setShowDetails(s => !s))} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>{paneMode ? 'close details' : showDetails ? 'less' : 'details'}</a></span>
          {showDetails ? <span><a onClick={() => setShowFonts(s => !s)} title="the font of the conversation" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>font{fontPick ? `: ${fontPick.label}` : ''}</a></span> : null}
          {!paneMode && (layoutChanged || pane || width !== '860px') ? <span><a onClick={resetLayout} title="Show every block again, put the side pane back on the right at its usual width" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>reset layout</a></span> : null}
          {!paneMode && health && health.layout_proposals > 0 ? <span><a onClick={() => openPane({ route: '/layout', title: 'Layout' })} title="A layout from the interview or an installed pack waits for your yes" style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>{health.layout_proposals} layout proposal{health.layout_proposals === 1 ? '' : 's'} wait{health.layout_proposals === 1 ? 's' : ''} for you</a></span> : null}
          {!paneMode && health && health.profile_proposals > 0 ? <span><a onClick={() => openPane({ route: '/profile', title: 'Profile' })} title="How your brain should talk to you, from the interview, waits for your yes" style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>your profile waits for you</a></span> : null}
          {showDetails && !paneMode ? <span><a onClick={saveLayout} title="Keep how the console looks now (blocks, pane side and width, column, font, text size, voice) in your layout file on the box" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>save layout</a>{' · '}<a onClick={() => openPane({ route: '/layout', title: 'Layout' })} title="Your answers, colours, undo and the shareable pack" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>layout page</a>{' · '}<a onClick={() => openPane({ route: '/profile', title: 'Profile' })} title="How your brain talks to you: the answers it keeps in your persona" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>profile</a></span> : null}
          {layoutNote ? <span style={{ color: C.gold }}>{layoutNote}</span> : null}
          {!paneMode && hidden.hero ? <span><a onClick={() => { setHeroPref(true); hide('hero', false) }} style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>show title</a></span> : null}
          {!paneMode ? <span><a onClick={cycleText} title="the size of the conversation's text: 16, 18 or 14 px" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>text {parseInt(textSize, 10)}</a></span> : null}
          {!paneMode ? <span><a onClick={toggleDensity} title="spacing inside messages: compact or comfortable" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>{density}</a></span> : null}
          {!pane && !paneMode ? <span><a onClick={cycleWidth} title="the width of the conversation: narrow, wide, full" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>{width === '860px' ? 'narrow' : width === '1180px' ? 'wide' : 'full width'}</a></span> : null}
          {!paneMode && auto.length > 0 ? <span><a onClick={() => setShowAuto(s => !s)} style={{ color: C.dim, cursor: 'pointer', textDecoration: 'underline' }}>{auto.length} action{auto.length === 1 ? '' : 's'} run without asking</a></span> : null}
          {!paneMode && hidden.footer ? <span><a onClick={() => setFootOpen(false)} title="fold the status lines back into one ···" style={{ color: C.faint, cursor: 'pointer', textDecoration: 'underline' }}>fold</a></span> : null}
        </p>
        {showTools && health && health.tools && (
          <p style={{ ...mono, color: C.faint, fontSize: '11px', margin: '6px 0 0 0', lineHeight: 1.6, wordBreak: 'break-word', maxHeight: '84px', overflowY: 'auto' }}>{health.tools.split(',').join('  ')}</p>
        )}
        {showDetails && showFonts && (
          <p style={{ color: C.faint, fontSize: '12px', margin: '6px 0 0 0', display: 'flex', gap: '14px', flexWrap: 'wrap', alignItems: 'baseline' }}>
            <a onClick={() => setFontSaved('')} style={{ color: !fontPick ? C.gold : C.dim, cursor: 'pointer', textDecoration: 'underline', fontFamily: 'var(--font-display, serif)' }}>default</a>
            {FONTS.map(f => <a key={f.value} onClick={() => setFontSaved(f.value)} style={{ color: font === f.value ? C.gold : C.dim, cursor: 'pointer', textDecoration: 'underline', fontFamily: f.family }}>{f.label}</a>)}
          </p>
        )}
        {showAuto && auto.length > 0 && (
          <ul style={{ ...mono, listStyle: 'none', padding: '8px 0 0 0', margin: 0, color: C.dim, fontSize: '11px' }}>
            {auto.map(a => (
              <li key={a.platform + a.action_id} style={{ display: 'flex', gap: '10px', alignItems: 'baseline', padding: '3px 0' }}>
                <span>{a.platform} · {a.method || 'POST'} · {a.title || a.action_id}</span>
                <a onClick={() => askAgain(a)} style={{ color: C.gold, cursor: 'pointer', textDecoration: 'underline' }}>ask again</a>
              </li>
            ))}
          </ul>
        )}
        </div>
        {term && termWhere === 'below' && termDock}
      </div>
      {term && termWhere === 'beside' && termDock}
      {pane && <Pane pane={pane} quiet={quietHome ? { title: layoutBase && pane.route === layoutBase.start ? (startLabel || W.menu.start) : (pane.title || W.menu.start), words: W } : null} side={paneSide} onSide={flipSide} onRoute={onPaneRoute} onClose={() => { setPane(null); loadHealth(true) }}
                     panel={pane.route === '#threads' ? <div style={{ padding: '6px' }}>{threadList}</div> : pane.route === '#export' ? <ExportPanel turns={turns} title={curThread && curThread.title} /> : null} />}
      </div>
    </TermCtx.Provider>
    </LearnCtx.Provider>
  )
}


// A crash inside the page shows its reason here, with a reload and a copy, instead of Next's blank
// "Application error" (2026-10-01: a client-side exception under "details" in Firefox could not be
// read from the box). The error text is also logged to the bridge's audit through /cc/client-error.
class CCBoundary extends React.Component {
  constructor(props) { super(props); this.state = { err: null, info: null } }
  static getDerivedStateFromError(err) { return { err } }
  componentDidCatch(err, info) {
    this.setState({ info })
    try {
      fetch('/cc/client-error', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: String(err && err.message || err), stack: String(err && err.stack || '').slice(0, 4000), component: String(info && info.componentStack || '').slice(0, 2000), ua: navigator.userAgent }) }).catch(() => {})
    } catch {}
  }
  render() {
    if (!this.state.err) return this.props.children
    const text = `${String(this.state.err && this.state.err.message || this.state.err)}\n\n${String(this.state.err && this.state.err.stack || '')}\n${String(this.state.info && this.state.info.componentStack || '')}`
    return (
      <div style={{ padding: '40px 32px', color: '#e8e0d5', fontFamily: 'var(--font-display, serif)', maxWidth: '860px', margin: '0 auto' }}>
        <p style={{ fontFamily: "'JetBrains Mono', ui-monospace, monospace", fontSize: '11px', letterSpacing: '0.15em', textTransform: 'uppercase', color: '#c9a96e', margin: '0 0 10px 0' }}>CC · the page hit an error</p>
        <p style={{ fontSize: '14px', lineHeight: 1.6, margin: '0 0 12px 0' }}>{String(this.state.err && this.state.err.message || this.state.err)}</p>
        <p style={{ fontFamily: "'JetBrains Mono', ui-monospace, monospace", fontSize: '12px', margin: '0 0 16px 0' }}>
          <a onClick={() => window.location.reload()} style={{ color: '#c9a96e', cursor: 'pointer', textDecoration: 'underline' }}>reload</a>
          {'  '}<a onClick={() => { try { navigator.clipboard.writeText(text) } catch {} }} style={{ color: '#9a8f82', cursor: 'pointer', textDecoration: 'underline' }}>copy the error</a>
          {'  '}<a onClick={() => { try { localStorage.removeItem('cc.font'); localStorage.removeItem('cc.width') } catch {}; window.location.reload() }} style={{ color: '#9a8f82', cursor: 'pointer', textDecoration: 'underline' }}>reset the page's saved choices and reload</a>
        </p>
        <pre style={{ fontFamily: "'JetBrains Mono', ui-monospace, monospace", fontSize: '11px', color: '#6b5f52', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text.slice(0, 3000)}</pre>
        <p style={{ fontSize: '12px', color: '#6b5f52' }}>The error is recorded on the box; the operator's seat reads it from there.</p>
      </div>
    )
  }
}

export default function CCPage() { return <CCBoundary><CC /></CCBoundary> }
