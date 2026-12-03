// Press to talk (PRESS-TALK-1, 2026-12-03). hbar, verbatim: "from now on I want to simply be able to press ... a word,
// whatever, some snippet, and it just straight goes to 'About this' or the ask button equivalent. I don't want to
// highlight then press ask and then type it. I just press and then talk about it."
//
// One press on a word of an answer takes the sentence around it (or the quoted phrase it sits in, or the bold phrase
// pressed) and puts  About this: "<it>"  in the composer, the cursor there, dictation on when the browser can listen.
// A quoted phrase that reads as a command ("push the site hygiene commits") also offers "send as is". The old card
// stays one small chevron away. Pure functions, no DOM: run under node by tests/test_cc_presstalk.py.
//
//   quotedAt(text, pos)            [a, b) of the quoted words around pos (inside the marks), on one line, or null
//   pressSpans(text, pos)          { lad, level }: the spans narrowest first (the quoted phrase joins them) and the
//                                  one a press takes: the quoted phrase, else the sentence
//   unquote(s)                     s without the quote marks around it
//   isCommand(phrase)              a quoted phrase that is words to send: starts with a doing word, at most 12 words
//   aboutLine(quote)               About this: "<quote>"  (one line, at most 400 characters, a space after it)
//   placeAbout(draft, last, line)  the composer after a press: the line replaces the last press's line while nothing
//                                  else was typed, else it goes on a new line under what is there
//   swapAbout(draft, last, line)   wider / narrower: the last press's line changed in place, else placeAbout
//   dropAbout(draft, last)         "send as is": the last press's line taken back out of the composer

const { ladder, pickSpan } = require('./spanpick')

const PAIRS = { '"': '"', '“': '”', '«': '»', '„': '“' }
const QUOTE_MAX = 160

function quotedAt(text, pos) {
  text = String(text == null ? '' : text)
  pos = Math.max(0, Math.min(text.length, pos | 0))
  let ls = pos; while (ls > 0 && text[ls - 1] !== '\n') ls--
  let le = pos; while (le < text.length && text[le] !== '\n') le++
  // walk the line's quote pairs left to right; straight quotes pair in order
  let i = ls
  while (i < le) {
    const open = text[i]
    const close = PAIRS[open]
    if (close) {
      const j = text.indexOf(close, i + 1)
      if (j < 0 || j >= le) { i++; continue }
      const a = i + 1, b = j
      if (pos >= i && pos <= j && b - a >= 2 && b - a <= QUOTE_MAX && text.slice(a, b).trim()) return [a, b]
      i = j + 1
      continue
    }
    i++
  }
  return null
}

function pressSpans(text, pos) {
  const lad = ladder(text, pos)
  const q = quotedAt(text, pos)
  if (q) {
    const out = lad.filter(s => s[0] <= q[0] && s[1] >= q[1] && !(s[0] === q[0] && s[1] === q[1]))
    const lo = lad.filter(s => !(s[0] <= q[0] && s[1] >= q[1]) && q[0] <= s[0] && q[1] >= s[1])
    const all = [...lo, q, ...out]
    return { lad: all, level: lo.length }
  }
  const sent = pickSpan(text, pos, 1)
  let level = sent ? lad.findIndex(s => s[0] === sent[0] && s[1] === sent[1]) : -1
  if (level < 0) level = Math.min(1, lad.length - 1)
  return { lad, level: Math.max(0, level) }
}

function unquote(s) {
  let t = String(s == null ? '' : s).replace(/\s+/g, ' ').trim()
  for (let k = 0; k < 2; k++) {
    const close = PAIRS[t[0]]
    if (close && t.length > 2 && t[t.length - 1] === close) t = t.slice(1, -1).trim()
    else if (t[0] === "'" && t[t.length - 1] === "'" && t.length > 2) t = t.slice(1, -1).trim()
  }
  return t
}

const DOING = /^(push|update|merge|deploy|ship|send|run|start|stop|go|approve|accept|reject|decline|yes|no|retry|rerun|redo|build|publish|post|keep|drop|take|do|open|close|restart|continue|cancel|pause|resume|release|tag|commit|rebuild|install|upgrade|delete|archive|move|fix|try|use|switch|pick|choose|book|pay|mark|clear|skip|undo|revert)\b/i

function isCommand(phrase) {
  const raw = String(phrase == null ? '' : phrase).trim()
  const t = unquote(raw)
  if (!t || t.length > 120 || /[?]$/.test(t) || /\n/.test(t)) return false
  const n = t.split(/\s+/).length
  if (n > 12) return false
  return DOING.test(t)
}

function aboutLine(quote) {
  let q = unquote(quote)
  if (q.length > 400) q = q.slice(0, 399).trimEnd() + '…'
  return `About this: "${q}" `
}

function placeAbout(draft, last, line) {
  const d = String(draft || '')
  if (!d.trim() || (last && d.trim() === String(last).trim())) return line
  return d.replace(/\s+$/, '') + '\n' + line
}

function swapAbout(draft, last, line) {
  const d = String(draft || '')
  const l = String(last || '').trim()
  if (l) {
    const k = d.lastIndexOf(l)
    if (k >= 0) return d.slice(0, k) + line.trim() + ' ' + d.slice(k + l.length).replace(/^\s+/, '')
  }
  return placeAbout(d, last, line)
}

function dropAbout(draft, last) {
  const d = String(draft || '')
  const l = String(last || '').trim()
  if (!l) return d
  if (d.trim() === l) return ''
  const k = d.lastIndexOf(l)
  if (k < 0) return d
  return (d.slice(0, k).replace(/\s+$/, '') + (d.slice(k + l.length).trim() ? '\n' + d.slice(k + l.length).trim() : '')).replace(/^\s+/, '')
}

module.exports = { quotedAt, pressSpans, unquote, isCommand, aboutLine, placeAbout, swapAbout, dropAbout, QUOTE_MAX }
