// The always-listening mic's switch (HEAR-1, 2026-11-28): drawn in the top-level document only (pages/_app.js), so
// a page change never stops it and a pane never records on its own. It shows only on a brain with a memo tape
// (GET /cc/tape says tape: true), since the pieces and their note go into the tape's inbox and the transcript into
// its transcripts/ folder. All the work is in ui/lib/hear.js; this only mounts it.
import { useEffect, useRef } from 'react'
import { MIC_CSS, makeHear, mountMic, consoleIo } from '../lib/hear'

export default function MicSwitch () {
  const root = useRef(null)
  useEffect(() => {
    try { if (window.self !== window.top) return } catch (e) { return }
    let live = true; let ctl = null; let unmount = null
    const warn = (e) => { if (ctl && ctl.busy()) { e.preventDefault(); e.returnValue = '' } }
    fetch('/cc/tape', { credentials: 'same-origin', cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(t => {
        if (!live || !t || !t.tape || !t.dir || !root.current) return
        ctl = makeHear(window, consoleIo(window, t.dir))
        unmount = mountMic(root.current, { ctl, transcript: d => '/cc/tape/file?path=' + encodeURIComponent('transcripts/' + d + '.md') })
        window.addEventListener('beforeunload', warn)
      })
      .catch(() => {})
    return () => {
      live = false; window.removeEventListener('beforeunload', warn)
      if (unmount) unmount(); if (ctl) ctl.destroy()
    }
  }, [])
  return (
    <>
      <style dangerouslySetInnerHTML={{ __html: MIC_CSS }} />
      <div ref={root} />
    </>
  )
}
