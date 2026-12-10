/* Recall (kit), SOCIO-KIT-1 2026-12-10. Guess first, then see the figure and its source.
   Algorithm as in the 2026-11-11 page: each pasted sentence with a number becomes a question (the first non-year
   number is the blank); grading by relative error (<=5% exact, <=20% close); misses come back first. */
"use strict";
const KEY = "recall:v1", LKEY = "recall:lang";
const T = {
  en: {
    title: "Recall", sub: "Guess first, then look. One figure at a time.",
    play: "Practice", add: "Add", score: "Score",
    topic: "Topic", topicPh: "New topic, e.g. trust in media", figs: "Figures you teach or use",
    how: "Paste text: every sentence with a number becomes a question. Or lines like: topic; wording; number; source.",
    pastePh: "38 percent of respondents trust television news.", src: "Source", srcPh: "e.g. a survey institute, March 2025, or the name of your lecture",
    addBtn: "Add", fileBtn: "From a file", all: "All figures", exportBtn: "Save a copy", clearBtn: "Delete all", clearArm: "Press again to delete",
    none: "No figures yet. Open Add and paste your own.", year: "Which year?", howMany: "How many?", yourFig: "your figure", show: "Show",
    conf: "How sure are you", levels: { low: "low", mid: "medium", high: "high" }, skip: "Skip",
    word: { ok: "Exact", mid: "Close", bad: "Far" }, err: "error", yours: "your figure", sec: "s", sureLbl: "sure",
    srcLbl: "Source", noSrc: "not given", before: "Before", next: "Next",
    noScore: "The score appears after the first figure.", byTopic: "By topic",
    heads: ["topic", "score", "exact", "median error"], of: "of", confHit: "Confidence and hits",
    confLine: (lv, p, n) => "When you are <b>" + lv + "</b> sure, you are exact or close " + p + "% of the time (" + n + ")",
    confNone: "Mark how sure you are before answering: this shows how far to trust it.",
    last: "Latest answers", instead: "instead of", empty: "Empty.",
    added: (n) => "Questions added: " + n, noNum: "No number found.", fileRead: "File read. Check it and press Add.",
    noTopic: "No topic", copyName: "recall.json"
  },
  ru: {
    title: "Память на цифры", sub: "Сначала угадайте, потом посмотрите. Одна цифра за раз.",
    play: "Тренировка", add: "Добавить", score: "Счёт",
    topic: "Тема", topicPh: "Новая тема, например: доверие к медиа", figs: "Цифры, которые вы преподаёте",
    how: "Вставьте текст: каждое предложение с числом станет вопросом. Или строки вида: тема; формулировка; число; источник.",
    pastePh: "Новостям по телевизору доверяют 38 процентов опрошенных.", src: "Источник", srcPh: "Например: опросный центр, март 2025, или название вашей лекции",
    addBtn: "Добавить", fileBtn: "Взять из файла", all: "Все цифры", exportBtn: "Сохранить копию", clearBtn: "Удалить всё", clearArm: "Нажмите ещё раз, чтобы удалить",
    none: "Пока нет цифр. Откройте «Добавить» и вставьте свои.", year: "В каком году?", howMany: "Сколько?", yourFig: "ваша цифра", show: "Показать",
    conf: "Насколько вы уверены", levels: { low: "низко", mid: "средне", high: "высоко" }, skip: "Пропустить",
    word: { ok: "Точно", mid: "Близко", bad: "Далеко" }, err: "ошибка", yours: "ваша цифра", sec: "с", sureLbl: "уверенность",
    srcLbl: "Источник", noSrc: "не указан", before: "Раньше", next: "Дальше",
    noScore: "Счёт появится после первой цифры.", byTopic: "По темам",
    heads: ["тема", "счёт", "точно", "медиана ошибки"], of: "из", confHit: "Уверенность и попадание",
    confLine: (lv, p, n) => "Когда вы уверены <b>" + lv + "</b>, вы точно или близко в " + p + "% случаев (" + n + ")",
    confNone: "Отмечайте уверенность перед ответом: здесь появится, насколько ей можно верить.",
    last: "Последние ответы", instead: "вместо", empty: "Пусто.",
    added: (n) => "Добавлено вопросов: " + n, noNum: "Не нашёл ни одного числа.", fileRead: "Файл прочитан. Проверьте и нажмите «Добавить».",
    noTopic: "Без темы", copyName: "recall.json"
  }
};
const SEED = {
  en: [
    { topic: "Classics (example)", text: "In November 2022 the world population reached 8 billion people.", source: "UN, World Population Prospects 2022" },
    { topic: "Classics (example)", text: "The Open Science Collaboration repeated 100 psychology studies: 36 percent of the replications again found a significant result.", source: "Open Science Collaboration, Science 349 (2015)" },
    { topic: "Classics (example)", text: "In Milgram's experiment 65 percent of participants went on to the last switch of four hundred and fifty volts.", source: "Milgram, Journal of Abnormal and Social Psychology 67 (1963)" },
    { topic: "Classics (example)", text: "In Asch's experiments 75 percent of participants agreed with the group's wrong answer at least once.", source: "Asch, Psychological Monographs 70 (1956)" },
    { topic: "Classics (example)", text: "Dunbar's number: a person keeps stable relationships with about 150 people.", source: "Dunbar, Behavioral and Brain Sciences 16 (1993)" }
  ],
  ru: [
    { topic: "Классика (пример)", text: "В ноябре 2022 года на Земле жило 8 миллиардов человек.", source: "ООН, World Population Prospects 2022" },
    { topic: "Классика (пример)", text: "Open Science Collaboration повторила сто психологических исследований: значимый результат снова получили 36 процентов повторений.", source: "Open Science Collaboration, Science 349 (2015)" },
    { topic: "Классика (пример)", text: "В опыте Милграма 65 процентов участников дошли до последнего разряда в четыреста пятьдесят вольт.", source: "Milgram, Journal of Abnormal and Social Psychology 67 (1963)" },
    { topic: "Классика (пример)", text: "В опытах Аша хотя бы раз согласились с неверным ответом группы 75 процентов участников.", source: "Asch, Psychological Monographs 70 (1956)" },
    { topic: "Классика (пример)", text: "Число Данбара: человек поддерживает устойчивые связи примерно со 150 людьми.", source: "Dunbar, Behavioral and Brain Sciences 16 (1993)" }
  ]
};
const NUM = /\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?/g;
const LEVELS = ["low", "mid", "high"];
const PTS = { ok: 2, mid: 1, bad: 0 };

let lang = (function () { try { const l = localStorage.getItem(LKEY); if (l && T[l]) return l; } catch (e) {} return /^ru/i.test(navigator.language || "") ? "ru" : "en"; })();
const t = () => T[lang];

/* host bridge: only the console skin; everything else is local to the app */
(function () {
  const hosted = window.parent && window.parent !== window;
  function skin(th) {
    // the console's skin as CSS custom properties: { tokens: { "--bg", "--text", "--muted", "--border", ... } }
    const k = (th && th.tokens) || {}, r = document.documentElement.style;
    if (k["--bg"]) r.setProperty("--bg", k["--bg"]);
    if (k["--text"]) r.setProperty("--ink", k["--text"]);
    if (k["--muted"] || k["--text-dim"]) r.setProperty("--dim", k["--muted"] || k["--text-dim"]);
    if (k["--border"]) { r.setProperty("--line", k["--border"]); r.setProperty("--faint", k["--border"]); }
    if (k["--font-body"]) document.body.style.fontFamily = k["--font-body"];
  }
  window.addEventListener("message", (ev) => {
    const m = ev.data;
    if (m && m.type === "bf.theme" && m.payload) skin(m.payload);
    if (m && m.type === "reply" && m.request_id === "recall-theme" && m.ok) skin(m.result);
  });
  if (hosted) window.parent.postMessage({ type: "meta.theme", payload: {}, request_id: "recall-theme" }, "*");
})();

function val(str) { return parseFloat(String(str).replace(/[  ]/g, "").replace(",", ".")); }
function isYear(m) { const v = val(m); return /^\d{4}$/.test(m) && v >= 1800 && v <= 2100; }
function pick(s) {
  const ms = []; let m; NUM.lastIndex = 0;
  while ((m = NUM.exec(s))) ms.push({ m: m[0], i: m.index });
  if (!ms.length) return null;
  const nonYear = ms.filter((x) => !isYear(x.m));
  return nonYear[0] || ms[0];
}
function addSentence(st, text, topic, source) {
  text = text.trim(); if (!text) return false;
  const p = pick(text); if (!p) return false;
  st.items.push({ id: Date.now().toString(36) + Math.random().toString(36).slice(2, 7), topic: topic || t().noTopic,
    before: text.slice(0, p.i), fig: p.m, after: text.slice(p.i + p.m.length), value: val(p.m),
    year: isYear(p.m), source: source || "", tries: [] });
  return true;
}
function parseInput(raw, topic, source) {
  let n = 0;
  raw.split(/\n+/).forEach((line) => {
    const parts = line.split(/[;\t]/).map((x) => x.trim());
    if (parts.length >= 3 && pick(parts[2]) && parts[2].replace(NUM, "").trim().length < 4) {
      const tx = parts[1].includes("___") ? parts[1].replace("___", parts[2]) : parts[1] + ": " + parts[2] + ".";
      if (addSentence(S, tx, parts[0] || topic, parts[3] || source)) n++;
    } else {
      (line.match(/[^.!?…]+[.!?…]?/g) || []).forEach((sn) => { if (addSentence(S, sn, topic, source)) n++; });
    }
  });
  return n;
}
function load() {
  try { const s = JSON.parse(localStorage.getItem(KEY)); if (s && Array.isArray(s.items)) return s; } catch (e) {}
  const st = { items: [], log: [] };
  SEED[lang].forEach((x) => addSentence(st, x.text, x.topic, x.source));
  return st;
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }

let S = load(); save();
let cur = null, guess = "", conf = "", t0 = 0;

function grade(g, tv) {
  const e = tv === 0 ? Math.abs(g) : Math.abs(g - tv) / Math.abs(tv);
  return { e, v: e <= 0.05 ? "ok" : e <= 0.2 ? "mid" : "bad" };
}
function next() {
  if (!S.items.length) return null;
  const pri = (it) => {
    if (!it.tries.length) return 3e12 + Math.random();
    const last = it.tries[it.tries.length - 1];
    return PTS[last.v] === 0 ? 2e12 - last.at / 1e3 : (PTS[last.v] === 1 ? 1e12 : 0) - last.at / 1e3;
  };
  const pool = S.items.filter((x) => !cur || x.id !== cur.id || S.items.length === 1);
  return pool.sort((a, b) => pri(b) - pri(a))[0];
}
function el(tag, cls, html) { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function lvName(k) { return t().levels[k] || k; }

function renderPlay() {
  const root = document.getElementById("play"); root.innerHTML = "";
  if (!cur) cur = next();
  if (!cur) { root.append(el("p", "note", esc(t().none))); return; }
  const c = el("div", "card");
  c.append(el("div", "cap", esc(cur.topic)));
  c.append(el("div", "cap", esc(cur.year ? t().year : t().howMany)));
  c.append(el("div", "q", esc(cur.before) + '<span class="blank">?</span>' + esc(cur.after)));
  const r = el("div", "row");
  const inp = el("input", "t num"); inp.type = "text"; inp.inputMode = "decimal"; inp.placeholder = t().yourFig; inp.value = guess;
  const go = el("button", null, esc(t().show)); go.disabled = !isFinite(val(guess)); go.onclick = reveal;
  inp.addEventListener("input", () => { guess = inp.value; go.disabled = !isFinite(val(guess)); });
  inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); if (!go.disabled) reveal(); } });
  r.append(inp, go); c.append(r);
  const lab = el("div", "cap", esc(t().conf)); lab.style.marginTop = "16px"; c.append(lab);
  const ch = el("div", "chips"); ch.style.marginTop = "8px";
  LEVELS.forEach((k) => { const x = el("span", "chip" + (conf === k ? " on" : ""), esc(lvName(k))); x.onclick = () => { conf = conf === k ? "" : k; renderPlay(); document.querySelector("#play input").focus(); }; ch.append(x); });
  c.append(ch);
  const skip = el("button", "ghost", esc(t().skip)); skip.style.marginTop = "14px";
  skip.onclick = () => { cur = next(); guess = ""; conf = ""; t0 = Date.now(); renderPlay(); };
  c.append(skip);
  root.append(c);
  if (!t0) t0 = Date.now();
}
function reveal() {
  const g = val(guess), it = cur, gr = grade(g, it.value);
  const sec = Math.round((Date.now() - t0) / 1000);
  it.tries.push({ g, v: gr.v, e: +gr.e.toFixed(4), conf, sec, at: Date.now() });
  S.log.push({ id: it.id, topic: it.topic, g, t: it.value, v: gr.v, conf, sec, at: Date.now() }); save();
  const root = document.getElementById("play"); root.innerHTML = "";
  const c = el("div", "card");
  c.append(el("div", "cap", esc(it.topic)));
  c.append(el("div", "q", esc(it.before) + '<span class="fig">' + esc(it.fig) + "</span>" + esc(it.after)));
  const rv = el("div", "reveal");
  rv.append(el("div", "verdict v-" + gr.v, esc(t().word[gr.v]) + (gr.v === "ok" ? "" : " · " + esc(t().err) + " " + Math.round(gr.e * 100) + "%")));
  const line = el("div", "row"); line.style.marginTop = "10px";
  line.append(el("div", "big", esc(it.fig)), el("div", "note", esc(t().yours) + ": " + esc(guess) + " · " + sec + " " + esc(t().sec) + (conf ? " · " + esc(t().sureLbl) + " " + esc(lvName(conf)) : "")));
  rv.append(line);
  rv.append(el("div", "src", esc(t().srcLbl) + ": " + esc(it.source || t().noSrc)));
  const prev = it.tries.slice(0, -1);
  if (prev.length) rv.append(el("div", "note", esc(t().before) + ": " + prev.map((x) => esc(t().word[x.v].toLowerCase())).join(", ")));
  c.append(rv);
  const nb = el("button", null, esc(t().next)); nb.style.marginTop = "18px";
  nb.onclick = () => { cur = next(); guess = ""; conf = ""; t0 = Date.now(); renderPlay(); };
  c.append(nb); root.append(c); setTimeout(() => nb.focus(), 0);
}
function renderScore() {
  const root = document.getElementById("score"); root.innerHTML = "";
  if (!S.log.length) { root.append(el("p", "note", esc(t().noScore))); return; }
  const by = {};
  S.log.forEach((l) => { const b = by[l.topic] || (by[l.topic] = { n: 0, pts: 0, errs: [], ok: 0 }); b.n++; b.pts += PTS[l.v]; if (l.v === "ok") b.ok++; b.errs.push(Math.abs(l.g - l.t) / Math.max(1e-9, Math.abs(l.t))); });
  const c = el("div", "card");
  c.append(el("div", "cap", esc(t().byTopic)));
  const g = el("div", "kv"); g.style.marginTop = "12px";
  t().heads.forEach((h, i) => g.append(el("div", "cap" + (i === 3 ? " opt" : ""), esc(h))));
  Object.keys(by).sort().forEach((tp) => {
    const b = by[tp], e = b.errs.slice().sort((x, y) => x - y)[Math.floor(b.errs.length / 2)];
    const cell = el("div", null, esc(tp)); const bar = el("div", "bar"); bar.append(el("i")); bar.firstChild.style.width = Math.round(100 * b.pts / (2 * b.n)) + "%"; cell.append(bar);
    g.append(cell, el("div", "mono", b.pts + " / " + 2 * b.n), el("div", "mono", b.ok + " " + esc(t().of) + " " + b.n), el("div", "mono opt", Math.round(e * 100) + "%"));
  });
  c.append(g); root.append(c);
  const k = el("div", "card"); k.append(el("div", "cap", esc(t().confHit)));
  const levels = LEVELS.map((lv) => { const xs = S.log.filter((l) => l.conf === lv); return { lv, n: xs.length, hit: xs.filter((l) => l.v !== "bad").length }; }).filter((x) => x.n);
  const p = el("p", "note");
  p.innerHTML = levels.length ? levels.map((x) => t().confLine(esc(lvName(x.lv)), Math.round(100 * x.hit / x.n), x.n)).join("<br>") : esc(t().confNone);
  k.append(p); root.append(k);
  const last = el("div", "card"); last.append(el("div", "cap", esc(t().last)));
  const ls = el("div", "list"); ls.style.marginTop = "10px";
  S.log.slice(-8).reverse().forEach((l) => { const r = el("div"); r.append(el("span", "n v-" + l.v, esc(t().word[l.v])), el("span", null, esc(l.topic) + ": " + l.g + " " + esc(t().instead) + " " + l.t + " · " + l.sec + " " + esc(t().sec))); ls.append(r); });
  last.append(ls); root.append(last);
}
function renderAdd() {
  const tc = document.getElementById("topicChips"); tc.innerHTML = "";
  [...new Set(S.items.map((x) => x.topic))].forEach((tp) => { const x = el("span", "chip" + (document.getElementById("topic").value === tp ? " on" : ""), esc(tp)); x.onclick = () => { document.getElementById("topic").value = tp; renderAdd(); }; tc.append(x); });
  const al = document.getElementById("allList"); al.innerHTML = "";
  if (!S.items.length) al.append(el("div", "note", esc(t().empty)));
  S.items.forEach((it) => { const r = el("div"); r.append(el("span", "n", esc(it.fig)), el("span", null, esc(it.topic) + " · " + esc(it.before) + "___" + esc(it.after))); al.append(r); });
}
function labels() {
  const L = t();
  document.documentElement.lang = lang;
  document.title = L.title;
  const set = (id, s) => { document.getElementById(id).textContent = s; };
  set("h1", L.title); set("sub", L.sub); set("t_play", L.play); set("t_add", L.add); set("t_score", L.score);
  set("l_topic", L.topic); set("l_figs", L.figs); set("l_how", L.how); set("l_src", L.src); set("l_all", L.all);
  set("addBtn", L.addBtn); set("fileBtn", L.fileBtn); set("exportBtn", L.exportBtn); set("clearBtn", L.clearBtn);
  document.getElementById("topic").placeholder = L.topicPh;
  document.getElementById("paste").placeholder = L.pastePh;
  document.getElementById("source").placeholder = L.srcPh;
  const lg = document.getElementById("lang"); lg.innerHTML = "";
  ["en", "ru"].forEach((k) => { const x = el("span", "chip" + (k === lang ? " on" : ""), k.toUpperCase()); x.onclick = () => { lang = k; try { localStorage.setItem(LKEY, k); } catch (e) {} labels(); refresh(); }; lg.append(x); });
}
function refresh() {
  const on = document.querySelector("nav button.on").dataset.tab;
  if (on === "play") renderPlay(); if (on === "score") renderScore(); if (on === "add") renderAdd();
}
document.querySelectorAll("nav button").forEach((b) => b.onclick = () => {
  document.querySelectorAll("nav button").forEach((x) => x.classList.toggle("on", x === b));
  ["play", "add", "score"].forEach((id) => document.getElementById(id).classList.toggle("hidden", id !== b.dataset.tab));
  refresh();
});
document.getElementById("addBtn").onclick = () => {
  const raw = document.getElementById("paste").value, topic = document.getElementById("topic").value.trim(), src = document.getElementById("source").value.trim();
  const n = parseInput(raw, topic, src); save();
  document.getElementById("addMsg").textContent = n ? t().added(n) : t().noNum;
  if (n) { document.getElementById("paste").value = ""; if (S.items.length === n) cur = null; }
  renderAdd();
};
document.getElementById("fileBtn").onclick = () => document.getElementById("file").click();
document.getElementById("file").onchange = (e) => {
  const f = e.target.files[0]; if (!f) return;
  f.text().then((tx) => { document.getElementById("paste").value = tx; if (!document.getElementById("source").value) document.getElementById("source").value = f.name; document.getElementById("addMsg").textContent = t().fileRead; });
};
document.getElementById("exportBtn").onclick = () => {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(S, null, 1)], { type: "application/json" }));
  a.download = t().copyName; a.click();
};
let armed = 0;
document.getElementById("clearBtn").onclick = (e) => {
  if (Date.now() - armed > 4000) { armed = Date.now(); e.target.textContent = t().clearArm; return; }
  S = { items: [], log: [] }; save(); cur = null; e.target.textContent = t().clearBtn; renderAdd();
};
labels();
renderPlay();
