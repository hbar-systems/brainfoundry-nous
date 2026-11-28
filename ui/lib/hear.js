// The always-listening mic (HEAR-1, 2026-11-28). hbar 2026-11-27: "can you be listening non-stop ... logging all
// these into just a transcription". One switch in the console's top document (pages/_app.js mounts it beside the
// radio strip), so it outlives every page change; a page inside a pane never records on its own.
//
// Off by default, and off again after every reload: the mic opens only on a press. While it listens a red light
// pulses with the room's level and the clock runs; one press on the pause button stops the mic itself (the
// browser's own mic mark goes out too), so anyone in the room can be given a quiet minute. An option pauses it
// while the tab is hidden and resumes when the tab comes back.
//
// The sound is cut into whole pieces (PIECE_MS each; the recorder is stopped and started again on the same stream,
// so every piece is a file that plays on its own). A piece in which the level never rose above QUIET is dropped in
// the browser and only counted (the room was silent). Every other piece is uploaded at once through the console's
// own /cc/upload (it lands as in/<date>/hear-<id>-NNNN.<ext>.part, which the memo watcher's attachment scan skips),
// then inbox/hear-<id>.hear.json on the memo tape (through /cc/tape/write, scripts/cc/cc_tape.py) is rewritten
// with the pieces so far. The memo watcher (hbar.talk memos/memo.py, `hear`) transcribes each piece on the box and
// appends it to <tape>/transcripts/<date>.md. Nothing else happens to it: no reasoner, no bits, no jobs, until he
// asks for it.
//
// makeHear(win, io, {pieceMs, minS}) is the controller (io: {upload(blob, name) -> Promise<path>, write(path, text) -> Promise<{ok}>,
// inbox}); mountMic(root, opts) draws the switch over it. Both run without React, so the page shot and the node
// test use the same code the console does.

export const PIECE_MS = 60000
export const QUIET = 0.03            // level = RMS x 4; 0.03 is about -42 dBFS, under a voice across a room
export const HIDDEN_KEY = 'cc.hear.hidden'

function pad (x) { return (x < 10 ? '0' : '') + x }
export function hearId (d) {
  return d.getUTCFullYear() + pad(d.getUTCMonth() + 1) + pad(d.getUTCDate()) + '-' + pad(d.getUTCHours()) +
    pad(d.getUTCMinutes()) + pad(d.getUTCSeconds()) + '-' + Math.random().toString(36).slice(2, 6)
}
export function pieceName (id, k, ext) { return 'hear-' + id + '-' + ('000' + k).slice(-4) + '.' + ext + '.part' }
export function clock (secs) {
  secs = Math.max(0, Math.floor(secs)); const h = Math.floor(secs / 3600); const m = Math.floor(secs / 60) % 60
  return (h ? h + ':' + pad(m) : String(m)) + ':' + pad(secs % 60)
}

function pickMime (MR) {
  const c = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  for (let i = 0; i < c.length; i++) { try { if (MR && MR.isTypeSupported && MR.isTypeSupported(c[i])) return c[i] } catch (e) {} }
  return ''
}
function extOf (mime) { return /mp4/.test(mime) ? 'm4a' : /ogg/.test(mime) ? 'ogg' : 'webm' }

export function makeHear (win, io, opt) {
  const pieceMs = (opt && opt.pieceMs) || PIECE_MS
  const minS = opt && opt.minS != null ? opt.minS : 0.5   // a sliver cut by a pause is not worth a file
  const nav = win.navigator; const MR = win.MediaRecorder
  const subs = new Set(); const lvSubs = new Set()
  let hidden = 'keep'
  try { if (win.localStorage.getItem(HIDDEN_KEY) === 'pause') hidden = 'pause' } catch (e) {}
  // mode: off | opening | on | paused | closing (sending the last pieces) ; pausedBy: you | hidden
  let st = { mode: 'off', id: '', started: '', parts: 0, quiet: 0, waiting: 0, pausedBy: '', hidden, error: '', since: 0, heard: 0 }
  let stream = null; let rec = null; let cur = null; let cutTimer = 0; let sampler = 0
  let ctx = null; let an = null; let buf = null; let src = null
  let mime = ''; let ext = 'webm'; let k = 0; let parts = []; let q = []; let up = false; let fails = 0
  let want = false              // the session is on (listening or paused); false once he switches it off
  let onAcc = 0                 // seconds listened before the current stretch (pauses not counted)

  const emit = () => { const s = { ...st }; subs.forEach(f => { try { f(s) } catch (e) {} }) }
  const set = (p) => { st = { ...st, ...p }; emit() }
  const heardNow = () => onAcc + (st.mode === 'on' && st.since ? (Date.now() - st.since) / 1000 : 0)

  function manifest (done) {
    const m = { id: st.id, ext, mime, started: st.started, parts: parts.slice(), quiet: st.quiet, done: !!done,
      paused: st.mode === 'paused', at: new Date().toISOString(), seconds: Math.round(heardNow()) }
    return io.write(io.inbox + '/hear-' + st.id + '.hear.json', JSON.stringify(m) + '\n')
  }

  function pump () {
    if (up) return
    if (!q.length) { if (!want && !rec) finish(); return }
    up = true; const job = q[0]
    io.upload(job.blob, pieceName(st.id, job.k, ext))
      .then(function (path) {
        if (!path) throw new Error('no file named')
        q.shift(); parts.push({ p: path, at: job.at, s: job.s }); fails = 0
        return manifest(false).then(function (r) { if (!r || !r.ok) throw new Error('note: ' + ((r && r.error) || 'refused')) })
      })
      .then(function () { up = false; set({ parts: parts.length, waiting: q.length, error: '' }); pump() })
      .catch(function (e) {
        up = false; fails++
        set({ waiting: q.length, error: 'the box did not take a piece (' + (e && e.message) + '); retrying, the sound is kept here' })
        win.setTimeout(pump, Math.min(30000, 2000 * fails))
      })
  }

  function finish () {
    if (st.mode !== 'closing') return
    const id = st.id
    const end = function (err) { if (st.id === id && st.mode === 'closing') set({ mode: 'off', since: 0, error: err || '' }) }
    if (!parts.length) return end('')
    manifest(true).then(function (r) { end(r && r.ok ? '' : 'the last note failed; the pieces are on the box') },
      function () { end('the last note failed; the pieces are on the box') })
  }

  function sample () {
    let lv = 0
    if (an) {
      an.getFloatTimeDomainData(buf); let s = 0
      for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i]
      lv = Math.min(1, Math.sqrt(s / buf.length) * 4)
      // a suspended context reads zeros: only a running one may call a piece silent
      if (cur && ctx && ctx.state === 'running') cur.peak = Math.max(cur.peak, lv)
    }
    lvSubs.forEach(f => { try { f(lv) } catch (e) {} })
  }

  function cut () {           // close the piece now; onstop starts the next one while the session listens
    win.clearTimeout(cutTimer); cutTimer = 0
    if (rec && rec.state !== 'inactive') { try { rec.stop() } catch (e) {} }
  }

  function piece () {
    let r
    try { r = mime ? new MR(stream, { mimeType: mime }) : new MR(stream) } catch (e) { return fail('could not start recording') }
    if (!mime) ext = extOf(r.mimeType || '')
    const chunks = []; const me = { at: new Date().toISOString(), t0: Date.now(), peak: -1 }   // -1: no level read, never dropped
    rec = r; cur = me
    r.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data) }
    r.onstop = function () {
      if (rec === r) { rec = null; cur = null }
      const s = Math.round((Date.now() - me.t0) / 100) / 10
      if (chunks.length && s >= minS) {
        if (me.peak >= 0 && me.peak < QUIET) set({ quiet: st.quiet + 1 })
        else { q.push({ k: ++k, blob: new win.Blob(chunks, { type: r.mimeType || mime }), at: me.at, s }); set({ waiting: q.length }); pump() }
      }
      if (want && st.mode === 'on' && stream) piece()
      else pump()
    }
    r.start()
    cutTimer = win.setTimeout(cut, pieceMs)
  }

  function release () {
    if (src) { try { src.disconnect() } catch (e) {} src = null }
    if (stream) { stream.getTracks().forEach(t => { try { t.stop() } catch (e) {} }); stream = null }
    win.clearInterval(sampler); sampler = 0; lvSubs.forEach(f => { try { f(0) } catch (e) {} })
  }

  function fail (msg) {
    want = false; release()
    set({ mode: parts.length || q.length ? 'closing' : 'off', error: msg, since: 0 }); pump()
  }

  function open () {
    if (!(nav.mediaDevices && nav.mediaDevices.getUserMedia && MR)) return Promise.resolve(fail('this browser cannot record'))
    set({ mode: 'opening', error: '' })
    return nav.mediaDevices.getUserMedia({ audio: true }).then(function (s) {
      if (!want) { s.getTracks().forEach(t => t.stop()); return }
      stream = s
      try {
        if (ctx) {
          if (ctx.state === 'suspended' && ctx.resume) ctx.resume()
          src = ctx.createMediaStreamSource(s); an = an || ctx.createAnalyser(); an.fftSize = 1024
          buf = buf || new Float32Array(an.fftSize); src.connect(an)
        }
      } catch (e) { an = null }
      sampler = win.setInterval(sample, 200)
      set({ mode: 'on', since: Date.now(), pausedBy: '' })
      piece()
    }).catch(function (e) {
      fail(e && e.name === 'NotAllowedError' ? 'the mic was refused; allow it for this site and press again' : 'no mic: ' + ((e && e.message) || e))
    })
  }

  // a press on the switch: off -> listening, anything else -> off (the pieces still on their way are sent)
  function toggle () {
    if (st.mode === 'off') return start()
    if (st.mode === 'closing') return Promise.resolve()
    return Promise.resolve(stop())
  }
  function start () {
    if (want || st.mode === 'closing') return Promise.resolve()
    // the level meter's AudioContext is made inside the press: Safari only runs a context born in a gesture
    const AC = win.AudioContext || win.webkitAudioContext
    if (!ctx && AC) { try { ctx = new AC() } catch (e) { ctx = null } }
    want = true; mime = pickMime(MR); ext = extOf(mime); k = 0; parts = []; q = []; fails = 0; onAcc = 0
    const d = new Date()
    set({ id: hearId(d), started: d.toISOString().slice(0, 19) + 'Z', parts: 0, quiet: 0, waiting: 0, heard: 0 })
    return open()
  }
  function stop () {
    if (!want) return
    want = false; onAcc = heardNow()
    set({ mode: 'closing', since: 0, pausedBy: '', heard: Math.round(onAcc) })
    cut(); release(); pump()
  }
  function pause (by) {
    if (!want || st.mode !== 'on') return
    onAcc = heardNow()
    set({ mode: 'paused', pausedBy: by || 'you', since: 0, heard: Math.round(onAcc) })
    cut(); release()
    if (parts.length && !q.length && !up) manifest(false).catch(() => {})
  }
  function resume () {
    if (!want || st.mode !== 'paused') return Promise.resolve()
    if (ctx && ctx.state === 'suspended' && ctx.resume) { try { ctx.resume() } catch (e) {} }
    return open()
  }
  function setHidden (v) {
    hidden = v === 'pause' ? 'pause' : 'keep'
    try { win.localStorage.setItem(HIDDEN_KEY, hidden) } catch (e) {}
    set({ hidden })
  }
  function onVisibility () {
    const doc = win.document; if (!doc) return
    if (doc.visibilityState === 'hidden') { if (hidden === 'pause' && st.mode === 'on') pause('hidden') }
    else if (st.mode === 'paused' && st.pausedBy === 'hidden') resume()
  }
  if (win.document && win.document.addEventListener) win.document.addEventListener('visibilitychange', onVisibility)

  return {
    get: () => ({ ...st, heard: Math.round(heardNow()) }),
    subscribe (f) { subs.add(f); f({ ...st }); return () => subs.delete(f) },
    onLevel (f) { lvSubs.add(f); return () => lvSubs.delete(f) },
    toggle, start, stop, pause, resume, setHidden, onVisibility,
    busy: () => !!(want || q.length || up),
    destroy () { stop(); if (win.document && win.document.removeEventListener) win.document.removeEventListener('visibilitychange', onVisibility) }
  }
}

// ---------- the switch ----------

export const MIC_CSS = `
.hr{position:fixed;z-index:9978;right:10px;top:calc(var(--nav-h, 52px) + env(safe-area-inset-top, 0px) + 10px);
  display:flex;align-items:center;gap:2px;padding:3px;border-radius:999px;font-family:var(--font-body);color:var(--text);
  background:color-mix(in srgb,var(--bg) 84%,#000);box-shadow:0 0 0 1px var(--border),0 8px 24px rgba(0,0,0,.35);
  user-select:none;-webkit-user-select:none;max-width:calc(100vw - 20px)}
.hr.on,.hr.opening{box-shadow:0 0 0 1px color-mix(in srgb,#e0453a 70%,transparent),0 8px 28px rgba(224,69,58,.25)}
.hr.paused{box-shadow:0 0 0 1px color-mix(in srgb,#d9a441 70%,transparent),0 8px 24px rgba(0,0,0,.35)}
.hr button{font:inherit;color:inherit;background:none;border:0;cursor:pointer;border-radius:999px;display:flex;align-items:center;gap:8px;
  transition:background-color 150ms ease-out,transform 120ms cubic-bezier(.2,.7,.2,1)}
.hr button:active{transform:scale(.96)}
.hr button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hr-sw{height:32px;padding:0 12px 0 9px}
.hr-sw:hover,.hr-ic:hover,.hr-opt:hover{background:color-mix(in srgb,var(--text) 8%,transparent)}
.hr-dot{width:12px;height:12px;border-radius:50%;flex:none;background:transparent;box-shadow:inset 0 0 0 1.5px var(--muted)}
.hr.on .hr-dot,.hr.opening .hr-dot{background:#ff4a3d;box-shadow:0 0 0 calc(var(--lv,0) * 9px) rgba(224,69,58,.28),0 0 10px rgba(224,69,58,.8);
  animation:hr-beat 1.6s ease-in-out infinite}
.hr.paused .hr-dot{background:#d9a441;box-shadow:none}
.hr.closing .hr-dot{background:var(--muted);box-shadow:none}
@keyframes hr-beat{50%{opacity:.75}}
@media (prefers-reduced-motion:reduce){.hr.on .hr-dot{animation:none}}
.hr-lb{font:500 11px/1 var(--font-mono);letter-spacing:.14em;text-transform:uppercase;white-space:nowrap;color:var(--text-dim)}
.hr.on .hr-lb{color:var(--text)}
.hr-ck{font:500 12px/1 var(--font-mono);color:var(--text-dim);font-variant-numeric:tabular-nums}
.hr-ic{width:32px;height:32px;justify-content:center}
.hr-ic svg{width:14px;height:14px}
.hr-more{position:absolute;right:0;top:calc(100% + 8px);width:min(300px,calc(100vw - 20px));padding:14px 14px 12px;border-radius:14px;
  background:color-mix(in srgb,var(--bg) 90%,#000);box-shadow:0 0 0 1px var(--border),0 18px 48px rgba(0,0,0,.5);
  font-size:13px;line-height:1.45;color:var(--text-dim);transform-origin:top right;animation:hr-in 160ms cubic-bezier(.2,.7,.2,1)}
@keyframes hr-in{from{opacity:0;transform:scale(.97) translateY(-3px)}}
.hr-more p{margin:0 0 10px}
.hr-more b{color:var(--text);font-weight:500}
.hr-row{display:flex;gap:6px;margin:4px 0 12px}
.hr-opt{padding:6px 10px;border-radius:999px;font-size:12px;box-shadow:inset 0 0 0 1px var(--border)}
.hr-opt.sel{box-shadow:inset 0 0 0 1px var(--accent);color:var(--text)}
.hr-more a{color:var(--accent);text-decoration:none;font-family:var(--font-mono);font-size:11px;letter-spacing:.1em;text-transform:uppercase}
.hr-err{color:#e08a7a;margin-top:8px}
`

const SVG_PAUSE = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 4h4.5v16H6zM13.5 4H18v16h-4.5z"/></svg>'
const SVG_PLAY = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>'
const SVG_MORE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>'

function today () { return new Date().toISOString().slice(0, 10) }

// mountMic(root, {ctl, win, transcript(date) -> url}) draws the switch into root and returns unmount.
export function mountMic (root, opts) {
  const win = opts.win || window; const doc = win.document; const ctl = opts.ctl
  const el = doc.createElement('div'); el.className = 'hr off'; el.setAttribute('role', 'group'); el.setAttribute('aria-label', 'Always-listening mic')
  el.innerHTML = '<button class="hr-sw" type="button"><span class="hr-dot"></span><span class="hr-lb"></span><span class="hr-ck"></span></button>' +
    '<button class="hr-ic hr-pp" type="button"></button><button class="hr-ic hr-mo" type="button" aria-label="Mic options" aria-expanded="false">' + SVG_MORE + '</button>'
  root.appendChild(el)
  const sw = el.querySelector('.hr-sw'); const lb = el.querySelector('.hr-lb'); const ck = el.querySelector('.hr-ck')
  const pp = el.querySelector('.hr-pp'); const mo = el.querySelector('.hr-mo')
  let more = null; let s = ctl.get(); let tick = 0

  function drawMore () {
    if (!more) return
    const url = opts.transcript ? opts.transcript(today()) : ''
    more.innerHTML =
      '<p><b>Everything said near this computer is written down</b>, other voices in the room too. ' +
      'It goes to a dated transcript on the box and nothing reads it until you ask.</p>' +
      '<p>When the tab is hidden</p><div class="hr-row">' +
      '<button type="button" class="hr-opt' + (s.hidden === 'keep' ? ' sel' : '') + '" data-h="keep">keep listening</button>' +
      '<button type="button" class="hr-opt' + (s.hidden === 'pause' ? ' sel' : '') + '" data-h="pause">pause</button></div>' +
      (s.id ? '<p>' + s.parts + ' piece' + (s.parts === 1 ? '' : 's') + ' on the box' + (s.waiting ? ', ' + s.waiting + ' on the way' : '') +
        (s.quiet ? ', ' + s.quiet + ' silent minute' + (s.quiet === 1 ? '' : 's') + ' dropped' : '') + '</p>' : '') +
      (url ? '<a href="' + url + '" target="_blank" rel="noopener">today’s transcript</a>' : '') +
      (s.error ? '<div class="hr-err">' + s.error.replace(/[<&]/g, c => (c === '<' ? '&lt;' : '&amp;')) + '</div>' : '')
    more.querySelectorAll('.hr-opt').forEach(b => b.addEventListener('click', () => ctl.setHidden(b.getAttribute('data-h'))))
  }
  function toggleMore (force) {
    const open = force != null ? force : !more
    if (open && !more) { more = doc.createElement('div'); more.className = 'hr-more'; el.appendChild(more); drawMore() }
    else if (!open && more) { more.remove(); more = null }
    mo.setAttribute('aria-expanded', more ? 'true' : 'false')
  }
  function drawClock () { ck.textContent = s.mode === 'on' || s.mode === 'paused' ? clock(ctl.get().heard) : '' }
  function draw (n) {
    s = n
    el.className = 'hr ' + s.mode
    lb.textContent = { off: 'mic off', opening: 'opening', on: 'listening', paused: s.pausedBy === 'hidden' ? 'paused · hidden' : 'paused', closing: 'sending' }[s.mode] || s.mode
    sw.setAttribute('aria-pressed', s.mode === 'off' ? 'false' : 'true')
    sw.setAttribute('aria-label', s.mode === 'off' ? 'Start listening: everything said here is transcribed' : 'Stop listening')
    sw.title = s.mode === 'off' ? 'Listen non-stop: every word to a dated transcript on the box' : 'Stop listening'
    const live = s.mode === 'on' || s.mode === 'paused'
    pp.style.display = live ? '' : 'none'
    pp.innerHTML = s.mode === 'paused' ? SVG_PLAY : SVG_PAUSE
    pp.setAttribute('aria-label', s.mode === 'paused' ? 'Listen again' : 'Pause: the mic closes')
    pp.title = s.mode === 'paused' ? 'Listen again' : 'Pause (the mic closes)'
    drawClock(); drawMore()
    win.clearInterval(tick); tick = s.mode === 'on' ? win.setInterval(drawClock, 1000) : 0
    if (s.error && s.mode === 'off' && !more) toggleMore(true)
  }
  const offs = [ctl.subscribe(draw), ctl.onLevel(lv => el.style.setProperty('--lv', lv.toFixed(2)))]
  sw.addEventListener('click', () => { ctl.toggle() })
  pp.addEventListener('click', () => { if (s.mode === 'paused') ctl.resume(); else ctl.pause('you') })
  mo.addEventListener('click', () => toggleMore())
  const away = (e) => { if (more && !el.contains(e.target)) toggleMore(false) }
  const esc = (e) => { if (e.key === 'Escape' && more) toggleMore(false) }
  doc.addEventListener('pointerdown', away); doc.addEventListener('keydown', esc)
  return function unmount () {
    offs.forEach(f => f()); win.clearInterval(tick)
    doc.removeEventListener('pointerdown', away); doc.removeEventListener('keydown', esc); el.remove()
  }
}

// The console's io: pieces through /cc/upload, the note through /cc/tape/write (the memo tape's inbox).
export function consoleIo (win, tapeDir) {
  return {
    inbox: tapeDir.replace(/\/+$/, '') + '/inbox',
    upload (blob, name) {
      const fd = new win.FormData(); fd.append('file', blob, name)
      return win.fetch('/cc/upload', { method: 'POST', credentials: 'same-origin', body: fd })
        .then(r => r.json().catch(() => ({ ok: false, error: 'http ' + r.status })))
        .then(j => { const f = j && j.ok && (j.files || [])[0]; if (!f) throw new Error((j && j.error) || 'no file named'); return f.path })
    },
    write (path, text) {
      return win.fetch('/cc/tape/write', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path, text }) }).then(r => r.json().catch(() => ({ ok: false, error: 'http ' + r.status })))
    }
  }
}
