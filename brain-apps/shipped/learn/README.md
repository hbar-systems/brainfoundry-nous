---
created: 2026-12-02
---

# Learn (shipped app)

Created 2026-12-02 (PARENTS-PACKS-1). The learning packs as one in-brain app, Russian first.

- **Subjects** are data, one file each in `subjects/<id>.json` (dialect `brain-learn-subject/v1`, schema
  `subjects/subject.schema.json`): title, blurb, `shelf` (free texts: public domain or open licence, each with the
  licence and the date its URL was last fetched), `practice` (`mode` recall or story; items with a short story, the
  question, the answer, the source, and `kind` year, number or text), and `persona_proposal` (the teacher's voice,
  a proposal only: persona text belongs to the person).
- **Which subjects show:** `out/learn/subjects.json` on the owner's desk, written by `scripts/learn-subject.sh`
  when a `learn-<subject>` pack is installed (`scripts/member-pack.sh <member> learn-<subject> --apply`). Without it
  the app shows every subject and lets the person add or keep their own.
- **Practice:** guess first, then the answer and its source. Numbers and years are scored (year: exact 2, within 3
  years 1; number: within 5% 2, within 20% 1); text answers the person marks (Знал, Отчасти, Повторю ещё). Misses
  come back first. No streaks. The person can switch a subject between numbers and stories.
- **Shelf:** "Читать здесь" fetches the text through `web.fetch` (the brain's guarded fetch); "Спросить мозг"
  puts a question about the book into the main conversation's typing box (`chat.ask`, not sent).
- Nothing is written to memory by the app; marks stay in the app's own store.
