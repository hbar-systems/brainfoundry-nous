// The terminal dock (TERM-PANE-1, 2026-12-22). hbar, verbatim: "Inside my side stuff appears like this terminal, but I
// don't know what the copy so I have to close it but then I lose where I am and I don't know how to get back to the
// terminal after I copy it. This is really bad has to be good product user experience."
//
// The pieces the chat page needs that hold no React, so they are pinned under node (tests/test_term_pane.py):
//   forTerminal(text)            the words that go into the shell: line ends made \n, a leading "$ " prompt dropped
//                                when every line has one, trailing blank lines and the final newline cut, so a press
//                                never presses Enter for him
//   blockRuns(lang)              a code block gets "run in terminal" unless its language says it is not a shell line
//                                (json, python, yaml, ...); no language, bash, sh, shell, console, zsh: yes
//   inlineRuns(text)             inline code gets the small terminal press only when it reads as one shell command
//   termKey(paneMode)            where this window keeps open / hidden (sessionStorage), one per side-by-side slot
//   readState(v) / clampFrac(f)  a kept state back ('open' | 'hidden' | null) and the lower half's share, 0.2 to 0.8
//   place(paneMode, width)       'beside' on the console's own wide page, 'below' in a side-by-side slot or narrow

const NOT_SHELL = new Set(['json', 'jsonc', 'js', 'javascript', 'jsx', 'ts', 'typescript', 'tsx', 'python', 'py', 'yaml', 'yml',
  'toml', 'ini', 'html', 'xml', 'css', 'scss', 'md', 'markdown', 'diff', 'patch', 'csv', 'tsv', 'sql', 'text', 'txt', 'plain',
  'plaintext', 'go', 'rust', 'rs', 'java', 'c', 'cpp', 'ruby', 'rb', 'php', 'swift', 'kotlin', 'mermaid', 'math', 'latex', 'tex',
  'log', 'output'])

// the first word of a shell line he is likely to be handed (sudo, a script, git, the box's own tools)
const HEADS = /^(sudo|bash|sh|zsh|cd|ls|cat|less|tail|head|grep|rg|find|git|gh|ssh|scp|rsync|curl|wget|python3?|pip3?|node|npm|npx|pnpm|yarn|docker|systemctl|journalctl|tmux|claude|codex|make|chmod|chown|mkdir|cp|mv|ln|touch|echo|export|source|\.|kill|pkill|ps|top|htop|df|du|free|uptime|apt|apt-get|brew|ttyd|caddy|openssl|ffmpeg|tar|unzip|zip|crontab|nano|vim|vi)(\s|$)/

function forTerminal(text) {
  let t = String(text == null ? '' : text).replace(/\r\n?/g, '\n')
  t = t.replace(/\s+$/, '')                     // the trailing newline a code block carries: never an Enter
  t = t.replace(/^(?:[ \t]*\n)+/, '')            // blank lines before the first command
  const lines = t.split('\n')
  if (lines.length && lines.every(l => /^\$ /.test(l) || l.trim() === '')) {
    t = lines.map(l => l.replace(/^\$ /, '')).join('\n')
  }
  return t
}

function blockRuns(lang) {
  const l = String(lang || '').toLowerCase().replace(/^language-/, '').trim()
  if (!l) return true
  return !NOT_SHELL.has(l)
}

function inlineRuns(text) {
  const t = String(text == null ? '' : text).trim()
  if (t.length < 3 || t.length > 400 || /\n/.test(t)) return false
  if (!/\s/.test(t) && !/^\.\//.test(t)) return false        // one bare word is a name, not a command
  return HEADS.test(t) || /^\.\/\S/.test(t)
}

const termKey = (paneMode) => 'cc.term.' + (paneMode ? String(paneMode) : 'main')
const readState = (v) => (v === 'open' || v === 'hidden' ? v : null)
const clampFrac = (f) => {
  const n = Number(f)
  if (!isFinite(n) || n <= 0) return 0.5
  return Math.max(0.2, Math.min(0.8, n))
}
const place = (paneMode, width) => (!paneMode && Number(width) >= 960 ? 'beside' : 'below')

module.exports = { forTerminal, blockRuns, inlineRuns, termKey, readState, clampFrac, place, NOT_SHELL }
