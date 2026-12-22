// The companion thread on the home ("our Dot", FIRST-RUN-2 item 6, 2026-12-22; docs/DOT.md). Words (en, ru) and the
// pin's pure rules; the pin is ui/components/DotThread.js, the thread and its daily message the bridge's DOT block.

const EN = {
  label: 'Companion',
  open: 'Open',
  rename: 'Rename',
  keep: 'Keep',
  cancel: 'Cancel',
  first: 'Writes here first, when it finds something in your work worth fixing.',
  today: (n) => (n === 1 ? 'One thing to fix today' : `${n} things to fix today`),
  fix: 'The fix',
  copy: 'Copy the fix',
  copied: 'Copied',
  task: 'Make it a task',
  proposal: 'Make it a proposal',
  asTask: 'On your task list',
  asProposal: 'Proposed in the thread',
  failed: 'That did not go through. Try again in a moment.',
  nameHint: 'A name for your companion',
  from: { watch: 'box watch', nightly: 'nightly pass', steward: 'setup helper', documents: 'your documents' },
}

const RU = {
  label: 'Спутник',
  open: 'Открыть',
  rename: 'Переименовать',
  keep: 'Оставить',
  cancel: 'Отмена',
  first: 'Пишет сюда первым, когда находит в вашей работе то, что стоит исправить.',
  today: (n) => (n === 1 ? 'Сегодня одно исправление' : `Сегодня исправлений: ${n}`),
  fix: 'Исправление',
  copy: 'Скопировать исправление',
  copied: 'Скопировано',
  task: 'Сделать задачей',
  proposal: 'Сделать предложением',
  asTask: 'В списке задач',
  asProposal: 'Предложено в разговоре',
  failed: 'Не получилось. Попробуйте ещё раз чуть позже.',
  nameHint: 'Имя для вашего спутника',
  from: { watch: 'наблюдение за сервером', nightly: 'ночной проход', steward: 'помощник настройки', documents: 'ваши документы' },
}

const DOT_TEXT = { en: EN, ru: RU }
const dotWords = (lang) => DOT_TEXT[lang] || DOT_TEXT.en

// What the pin shows: 'first' (no thread yet: one line of what it is), 'quiet' (a thread, nothing today: the name
// and Open, nothing else; silence is the rule), 'today' (the day's findings).
function dotStep(v) {
  if (!v || v.on === false) return 'off'
  if (v.today && v.today.length) return 'today'
  return v.thread ? 'quiet' : 'first'
}

// A name the bridge will keep: 1 to 40 characters once marks are gone (cc_dot.clean_name).
const cleanName = (s) => String(s || '').replace(/[<>`*_#[\]]/g, '').split(/\s+/).filter(Boolean).join(' ').slice(0, 40)

module.exports = { DOT_TEXT, dotWords, dotStep, cleanName }
