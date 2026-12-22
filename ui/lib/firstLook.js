// FIRST-RUN-2 (2026-12-22): the first look at a member's computer, on the "Bring in this computer" card.
// The map of their areas (each guess with its source and "Looks right?"), the AI tools found (each off, one
// "Bring all" that says what it does), "How I work" as one proposal, the files that stay on the computer
// (index cards) and the storage offer. Pure helpers and words (en, ru; other languages fall back to en).
// Api: GET /documents/import-laptop/status (survey.detect, survey.map, survey.storage), POST .../map,
// POST .../storage, GET /how-i-work, POST /how-i-work/apply|drop, GET /index-cards, POST /index-cards/fetch.

const fmt = (n) => {
  let x = Number(n) || 0
  const u = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return i === 0 ? `${Math.round(x)} ${u[i]}` : `${x >= 10 ? Math.round(x) : x.toFixed(1)} ${u[i]}`
}

// The detect card's switches: every row with a group is off until pressed; "Bring all" turns on each.
function detectPicks(detect, picks) {
  const ids = (detect && detect.all) || []
  const on = ids.filter(id => picks && picks[id])
  return { ids, on: on.length, all: ids.length > 0 && on.length === ids.length }
}
function bringAll(detect, picks) {
  const out = { ...(picks || {}) }
  for (const id of (detect && detect.all) || []) out[id] = true
  return out
}

// "How I work" in a few words: CLAUDE.md, AGENTS.md, 3 skills, 2 Cursor rules.
function howParts(sample, files) {
  const s = Array.isArray(sample) ? sample : []
  const skills = s.filter(x => /SKILL\.md$/.test(x)).length
  const rules = s.filter(x => /^Cursor rules\//.test(x)).length
  const names = Array.from(new Set(s.filter(x => /(CLAUDE|AGENTS)\.md$/.test(x)).map(x => x.split('/').pop())))
  return { names, skills, rules, more: Math.max(0, (files || 0) - s.length) }
}

// A map area's source line, in the person's language.
function areaLine(a, L) {
  const what = L.what[a.what] || a.what
  if (a.source === 'sessions') return `${what} · ${L.fromSessions(a.files, L.tool[a.tool] || a.tool || '', a.where)}`
  return `${what} · ${L.fromFiles(a.files, a.where)}`
}

const EN = {
  mapTitle: 'This is what I found of yours',
  mapSub: 'Guessed from your folder names only. Nothing is moved or labelled until you say so.',
  fromFiles: (n, w) => `from ${n} file${n === 1 ? '' : 's'} in ${w}`,
  fromSessions: (n, t, w) => `from ${n} ${t} session${n === 1 ? '' : 's'} in ${w}`,
  what: { documents: 'documents', notes: 'notes', papers: 'papers', code: 'code', data: 'data', music: 'music', video: 'video', pictures: 'pictures', chats: 'chats' },
  tool: { claude_code: 'Claude Code', codex: 'Codex' },
  looksRight: 'Looks right?', yes: 'Yes', no: 'Not quite', allRight: 'Looks right', rename: 'Call it', save: 'Save',
  thanks: 'Kept. Your brain starts from these.',
  toolsTitle: 'AI tools on this computer',
  stays: 'Stays on your box. Nothing goes to a vendor.',
  found: (b) => `found ${b}`,
  keeps: (b, est) => `keeps ${est ? 'about ' : ''}${b}`,
  keepsNote: 'Only your words and the replies are kept, not tool output. The size before it arrives is an estimate.',
  names: { claude_code: 'Claude Code', codex: 'Codex', cursor: 'Cursor', claude_app: 'Claude app', chatgpt_app: 'ChatGPT app' },
  notVerified: 'not verified',
  cursorWhy: 'Cursor keeps its chats in a database it does not document, so they are not read. Its rules come with How I work.',
  exportWhy: { claude_app: 'These chats live on Anthropic\'s servers: they come by the export.', chatgpt_app: 'These chats live on OpenAI\'s servers: they come by the export.' },
  toChats: 'Open the chats card',
  nothing: 'nothing to bring from here yet',
  howTitle: 'How I work',
  howLine: (p) => [p.names.join(', '), p.skills ? `${p.skills} skill${p.skills === 1 ? '' : 's'}` : '', p.rules ? `${p.rules} Cursor rule${p.rules === 1 ? '' : 's'}` : '', p.more ? `${p.more} more` : ''].filter(Boolean).join(', '),
  howWhy: 'Offered as one profile proposal. Used only after your yes. Settings, MCP and sign-in files are never read.',
  bringAll: 'Bring all',
  allOn: 'All on',
  bringAllSays: 'Turns on each tool above: its sessions become conversations in your Knowledge, and your instructions become one profile proposal. Nothing is applied before your yes.',
  largeLine: (n, b) => `${n} large or media file${n === 1 ? '' : 's'} (${b}) stay on your computer. Your brain keeps a card for each and fetches one when you press it.`,
  storageTitle: 'Room for the large things',
  storageOver: (inv, free) => `Your computer holds ${inv}; this brain has ${free} free. They stay on your computer and are fetched when you press.`,
  storageAsked: 'You asked to keep large things here while the laptop is off.',
  storageOffer: 'For that, your brain can have its own storage box: one per member, only your brain can reach it, and it becomes your archive. Ask the person who runs your brain to add it.',
  storageAsk: 'Keep large things while my laptop is off',
  howReview: 'Your instructions, as your brain would keep them',
  howUse: 'Use this', howNot: 'Not now', howApplied: 'In use. Change it any time at /persona.', howDropped: 'Left out. It stays here if you change your mind.',
  cardsTitle: 'On your computer',
  fetch: 'Bring it here', fetching: 'asked',
  noCourier: 'Bringing a file back needs the courier once: Fetch on my computer, below.',
}

const RU = {
  mapTitle: 'Вот что я нашёл у вас',
  mapSub: 'Догадка только по названиям папок. Ничего не переносится и не помечается, пока вы не скажете.',
  fromFiles: (n, w) => `из ${n} файл${n % 10 === 1 && n % 100 !== 11 ? 'а' : 'ов'} в ${w}`,
  fromSessions: (n, t, w) => `из ${n} сесси${n % 10 === 1 && n % 100 !== 11 ? 'и' : 'й'} ${t} в ${w}`,
  what: { documents: 'документы', notes: 'заметки', papers: 'статьи', code: 'код', data: 'данные', music: 'музыка', video: 'видео', pictures: 'фотографии', chats: 'разговоры' },
  tool: { claude_code: 'Claude Code', codex: 'Codex' },
  looksRight: 'Похоже?', yes: 'Да', no: 'Не совсем', allRight: 'Всё верно', rename: 'Назвать', save: 'Сохранить',
  thanks: 'Запомнил. Мозг начнёт с этого.',
  toolsTitle: 'ИИ-инструменты на этом компьютере',
  stays: 'Остаётся на вашем сервере. Ничего не уходит компаниям.',
  found: (b) => `найдено ${b}`,
  keeps: (b, est) => `хранит ${est ? 'около ' : ''}${b}`,
  keepsNote: 'Хранятся только ваши слова и ответы, без вывода инструментов. Размер до переноса оценочный.',
  names: { claude_code: 'Claude Code', codex: 'Codex', cursor: 'Cursor', claude_app: 'Приложение Claude', chatgpt_app: 'Приложение ChatGPT' },
  notVerified: 'не проверено',
  cursorWhy: 'Cursor хранит разговоры в базе, формат которой не описан, поэтому их не читаем. Его правила приходят с «Как я работаю».',
  exportWhy: { claude_app: 'Эти разговоры хранятся на серверах Anthropic: они приходят через экспорт.', chatgpt_app: 'Эти разговоры хранятся на серверах OpenAI: они приходят через экспорт.' },
  toChats: 'Открыть карточку разговоров',
  nothing: 'пока нечего переносить',
  howTitle: 'Как я работаю',
  howLine: (p) => [p.names.join(', '), p.skills ? `навыков: ${p.skills}` : '', p.rules ? `правил Cursor: ${p.rules}` : '', p.more ? `ещё ${p.more}` : ''].filter(Boolean).join(', '),
  howWhy: 'Предлагается одним предложением для профиля. Применяется только после вашего «да». Настройки, MCP и файлы входа не читаются никогда.',
  bringAll: 'Перенести всё',
  allOn: 'Всё включено',
  bringAllSays: 'Включает каждый инструмент выше: его сессии становятся разговорами в Знаниях, а ваши инструкции одним предложением для профиля. Ничего не применяется до вашего «да».',
  largeLine: (n, b) => `${n} больших или медиафайлов (${b}) остаются на компьютере. Мозг хранит карточку на каждый и приносит файл, когда вы нажмёте.`,
  storageTitle: 'Место для больших вещей',
  storageOver: (inv, free) => `На компьютере ${inv}; у мозга свободно ${free}. Они остаются на компьютере и приносятся по нажатию.`,
  storageAsked: 'Вы попросили хранить большие вещи здесь, пока ноутбук выключен.',
  storageOffer: 'Для этого у мозга может быть своё хранилище: одно на человека, доступно только вашему мозгу, и оно становится вашим архивом. Попросите того, кто ведёт ваш мозг, добавить его.',
  storageAsk: 'Хранить большое, пока ноутбук выключен',
  howReview: 'Ваши инструкции, как их сохранит мозг',
  howUse: 'Использовать', howNot: 'Не сейчас', howApplied: 'Используется. Изменить можно в /persona.', howDropped: 'Не используется. Останется здесь, если передумаете.',
  cardsTitle: 'На вашем компьютере',
  fetch: 'Принести сюда', fetching: 'запрошено',
  noCourier: 'Чтобы принести файл, один раз нужен курьер: «Принести на компьютере» ниже.',
}

const LOOK_TEXT = { en: EN, ru: RU }
const lookWords = (lang) => LOOK_TEXT[lang === 'ru' ? 'ru' : 'en']

module.exports = { fmt, detectPicks, bringAll, howParts, areaLine, LOOK_TEXT, lookWords }
