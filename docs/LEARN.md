---
created: 2026-12-02
---

# Learning packs

Created 2026-12-02 (PARENTS-PACKS-1). A learning pack gives a person one subject to learn with their brain: a reading shelf of free texts, a practice game, and a teacher's voice they may adopt.

## What exists

- Subjects (eight, Russian first): economics, statistics, sociology, history, religion, humanities, music-history, music-theory. Each is one data file, `brain-apps/shipped/learn/subjects/<id>.json` (schema `subject.schema.json` beside it).
  - `shelf`: free texts only (public domain or an open licence), each with its licence, whether the licence is certain, and the HTTP status and size of the last fetch. Russian editions where they exist.
  - `practice`: items with a short story, a question, the answer and its source. `mode` recall scores numbers and years (the recall page's shape: guess, reveal, error); `mode` story asks and lets the person mark themself (the story game's shape: Знал, Отчасти, Повторю ещё). Misses come back first, no streaks.
  - `persona_proposal`: one paragraph for the teacher's voice. A proposal only: persona text is the person's, nothing applies it.
- One app shows them all: `brain-apps/shipped/learn` (tab Learn, route /learn). It reads which subjects are the person's from `out/learn/subjects.json` on their desk (bridge intent `files.read`), reads a shelf text inside the app (`web.fetch`, the brain's guarded fetch) and puts a question about a book or an item into the main conversation's typing box (`chat.ask`, not sent).
- Packs: `brain-apps/packs/learn-<id>.json`, one per subject. Each installs the Learn app (shipped copy, once) and runs `scripts/learn-subject.sh <member> <id>`, which adds the subject to the desk list.

## Install

    bash scripts/member-pack.sh <member> learn-<id> --plan | --dry-run | --apply

On the hbar box the keeper (hbar.world `scripts/upkeep.py`) installs every pack in the member's `members.json` "packs" on its nightly pass, once the brain has the 7a tick; otherwise its board gives the one command.

## Adding a subject

Write `subjects/<id>.json` (verify each shelf URL answers 200 and name its licence), add the id to `subjects/index.json`, copy a `learn-<id>.json` pack, run `tests/test_learn_packs.py`.
