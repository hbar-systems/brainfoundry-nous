# Science (kit)

Created: 2026-12-10 (SOCIO-KIT-1). A general copy of the Science Experiment brain-app, stripped so it can be installed on any member's brain.

Log one experiment in the five-field schema, check it against the standard, read it back, and ask your own corpus about it.

## Modes

- **Log**: title and five fields (hypothesis, prediction, method, result, critique). *Tighten* asks your brain to sharpen the draft; *Check* has it referee the entry against the five-field standard (`rubric.js`); *Save* writes one entry to your brain's episodic layer, tagged `open` or `closed`. An empty form offers *templates* (`templates.json`).
- **Mine**: the experiments this app saved, read back from your brain (`memory.search`).
- **Ask**: grounded chat over your experiments and corpus; *Keep this* saves an answer.
- **Settings**: publishing and your tilt.

## Publishing is yours

Off by default. Saving never publishes. Turn it on in Settings and set a destination name (`my-papers`, lowercase, digits, dashes); then a checked, ready entry can be published as one Markdown file on your own Files desk, named `<destination>--<title>.md`. Nothing is sent to anyone else. Where the file goes next is your decision.

## The tilt slot

The kit is general; the tilt makes it one person's. Three keys, empty in `tilt.json`:

| Key | What it holds | Used for |
|---|---|---|
| `field` | your discipline in a few words | the header, the Ask prompt; empty means the kit's default (`templates.json` field) |
| `links` | your public pages (http/https) | listed in Settings; never fetched by this app |
| `corpus_folder` | the Knowledge folder holding your own work | the Ask prompt prefers it |

Fill it on your Files desk as `kit/tilt.json` (same keys). The app reads it through `files.read`; that file wins over the bundled one.

## Permissions

| Permission | Why |
|---|---|
| `llm.invoke` | tighten, check, ask |
| `memory.read` | Mine: read your saved experiments back |
| `memory.write` | save an experiment, keep an answer |
| `files.read` | read `kit/tilt.json` from your desk |
| `files.write` | publish, only when you turned it on |

## Test

`node test/rubric.test.js` (the standard as code). The strip check (no owner name, site, publication flow, key or path remains) runs in the kit as `node test/strip.test.js` and in the template as `pytest tests/test_sociology_kit.py`.

## License

AGPL-3.0, see `LICENSE`.
