// What a chat pane does while it opens (COLUMN-1, 2026-12-02; hbar 2026-12-01: the hbar.science column on /systems was
// bare wallpaper, its box on "opening; type now"). The thread's turns waited for /cc/health, which had no time limit,
// and a failed read of the turns was swallowed. Now the turns are read at once, every read has a limit, and a read
// that fails says so and is tried again.
export const READ_LIMIT = 20000     // ms; /cc/health has been measured at 10 s on a cold call
export const CARDS_WAIT = 1500      // the words do not wait longer than this for the thread's cards

// fetch + json with a time limit that also covers the body; rejects with a plain reason in .message
export async function readJson(url, limit = READ_LIMIT, win = null) {
  const w = win || globalThis
  const ctl = new w.AbortController()
  const timer = w.setTimeout(() => ctl.abort(), limit)
  try {
    const r = await w.fetch(url, { cache: 'no-store', signal: ctl.signal })
    if (!r.ok) throw Object.assign(new Error(`the brain answered ${r.status}`), { status: r.status })
    return await r.json()
  } catch (e) {
    if (e && e.status) throw e
    throw new Error(ctl.signal.aborted ? `no answer in ${Math.round(limit / 1000)} s` : 'the brain could not be reached')
  } finally { w.clearTimeout(timer) }
}

// 3, 6, 12, 24, then 30 s between tries
export const retryIn = (n) => Math.min(30000, 3000 * Math.pow(2, Math.max(0, n)))

// The record arrives after something is already on screen (a message sent meanwhile, a live answer): the record
// first, then what it does not hold yet. An on-screen message the record ends with is not shown twice.
export function underLive(record, shown) {
  const tail = record.slice(-Math.max(4, shown.length * 2))
  return [...record, ...shown.filter(t => !((t.who === 'me' || t.who === 'brain') && t.text && tail.some(r => r.who === t.who && r.text === t.text)))]
}
