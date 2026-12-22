// Fetch on my computer (MUSIC-GO-1, 2026-12-21; api/music_courier.py, docs/IMPORT.md "Fetch on my computer").
// Video and music sites refuse the brain's server ("Sign in to confirm you're not a bot"), not the member's own
// computer. So a link pasted here is fetched by the courier on their computer and handed to the brain, into
// ~/in/music-inbox/ with a quality card. Pure logic and words here; the field is ui/components/FetchOnComputer.js.

// The card's step from GET /music/courier/status:
//   loading | install (no courier yet: the press shows the one line once) | asleep (installed, not checked in
//   for 90 s) | ready
function fetchStep(st) {
  if (!st) return 'loading'
  if (!st.installed) return 'install'
  return st.checked_in ? 'ready' : 'asleep'
}

const courierLine = (base, code) => `curl -fsSL ${base}/laptop/courier.sh | bash -s -- ${code}`

function looksLikeLink(s) {
  const t = String(s || '').trim()
  return /^https?:\/\/[^\s/]+\.[^\s]+$/i.test(t) && t.length <= 2048
}

const EN = {
  title: 'Fetch on my computer',
  sub: 'Paste a link from YouTube, YouTube Music, SoundCloud, Bandcamp, Mixcloud or a direct file. Your own computer downloads it, at the best quality the site gives, and hands it to your brain.',
  placeholder: 'https://...',
  press: 'Fetch on my computer',
  sending: 'Asking your computer...',
  notLink: 'That does not look like a link (it starts with https://).',
  installHead: 'Once, on this computer: open Terminal, paste this line, press Return.',
  installWhy: 'It puts a small courier on your computer that asks your brain every 20 seconds for links to fetch. It only calls out; your brain has no way into your computer. Your fetch is waiting and starts as soon as it is installed.',
  installMac: 'On a Mac, Terminal is in Applications, Utilities. If the Mac later asks whether yt-dlp may use "Chrome Safe Storage", that is the courier trying your own sign-in for a site that refused it: Allow lets it, Deny is fine too.',
  installOnce: (t) => `The line works once, until ${t}.`,
  installNew: 'Make a new line',
  copy: 'Copy the line', copied: 'Copied',
  winNot: 'Windows: not yet. Use a Mac or Linux computer for now.',
  asleep: 'Your computer has not checked in: is it on? The fetch waits an hour for it.',
  ready: 'Your computer is connected.',
  states: { queued: 'waiting', claimed: 'fetching', done: 'in your music inbox', failed: 'did not work', expired: 'expired' },
  recent: 'Recent',
  disconnect: 'Disconnect this computer', disconnected: 'Disconnected. It removes itself on its next call.',
  failed: 'That did not work. Try again in a minute.',
}

const RU = {
  title: 'Скачать на моём компьютере',
  sub: 'Вставьте ссылку с YouTube, YouTube Music, SoundCloud, Bandcamp, Mixcloud или прямую ссылку на файл. Ваш собственный компьютер скачает её в лучшем качестве, какое даёт сайт, и передаст мозгу.',
  placeholder: 'https://...',
  press: 'Скачать на моём компьютере',
  sending: 'Прошу ваш компьютер...',
  notLink: 'Это не похоже на ссылку (она начинается с https://).',
  installHead: 'Один раз, на этом компьютере: откройте Терминал, вставьте эту строку, нажмите Return.',
  installWhy: 'Она ставит на компьютер маленького курьера, который каждые 20 секунд спрашивает мозг, что скачать. Он только звонит наружу; у мозга нет входа в ваш компьютер. Ваша ссылка ждёт и начнётся, как только курьер установлен.',
  installMac: 'На Mac Терминал лежит в Программах, Утилиты. Если Mac потом спросит, можно ли yt-dlp взять «Chrome Safe Storage», это курьер пробует ваш собственный вход для сайта, который ему отказал: «Разрешить» позволит, «Отказать» тоже можно.',
  installOnce: (t) => `Строка работает один раз, до ${t}.`,
  installNew: 'Сделать новую строку',
  copy: 'Скопировать строку', copied: 'Скопировано',
  winNot: 'Windows: пока нет. Пока используйте Mac или Linux.',
  asleep: 'Ваш компьютер не выходил на связь: он включён? Ссылка ждёт его час.',
  ready: 'Ваш компьютер на связи.',
  states: { queued: 'ждёт', claimed: 'скачивается', done: 'в музыкальной папке', failed: 'не получилось', expired: 'истекло' },
  recent: 'Недавние',
  disconnect: 'Отключить этот компьютер', disconnected: 'Отключено. Курьер удалит себя при следующем звонке.',
  failed: 'Не получилось. Попробуйте ещё раз через минуту.',
}

const FETCH_TEXT = { en: EN, ru: RU }
const fetchWords = (lang) => FETCH_TEXT[lang === 'ru' ? 'ru' : 'en']

module.exports = { fetchStep, courierLine, looksLikeLink, FETCH_TEXT, fetchWords }
