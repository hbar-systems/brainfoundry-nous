created: 2026-12-19

# Extending a brain without forking

There is one core: this repository.
Forking it is your right under the AGPL, and it is the exit, not the everyday path.
If you want your brain to look, behave or hold different things, you write an app, a pack, or a few lines of config.
This page lists every way a brain differs from another today, how each is done, and what still needs a fork.

How this list was made (EXTEND-1, 2026-12-19): the six member brains and the admin brain on one shared box were compared with the template (`git diff HEAD`, untracked files, override files, `.env` key names, installed apps, the bridge's own files).
None of them carries a single changed line of code.
Everything that differs lives in `.env`, `docker-compose.override.yml`, the installed apps, the persona and the console's layout file.
The three places where an instance had to reach into the code tree are closed below.

## You do not need to fork to...

| what you want to change | how | where |
|---|---|---|
| name, symbol, owner, ports, keys, models | config | `.env` (start from `.env.example`) |
| what your brain sounds like | persona file | Persona tab; kept in the api's runtime volume, outside git |
| which apps you have | app | Apps page: paste a GitHub URL, or install a shipped app |
| a bundle of apps you install together | pack | `instance/packs/<name>.json` (new, example 1) |
| which peers your brain trusts | config | `instance/known_peers.toml` (new, example 2) |
| an app as its own tab in the menu | config | Settings, "Apps in the menu", or `pinnedApps` (new, example 3) |
| hide, reorder or rename the menu | config | Settings, Brain layout (`hiddenTabs`, `tabOrder`, `menuTitle`) |
| the colours and font | config | Settings or the console's tool line; fourteen skins, six fonts, per thread or as the default |
| the console's layout, mode, start page, words | config | the layout chips (`/layout`); kept in the bridge's `layout.json`, outside git |
| a working page of your own on the console | config | `CC_PAGES_EXTRA` in the bridge's env (new, example 4) |
| how much memory, CPU and jobs a brain may use | config | `docker-compose.override.yml` and `limits-<m>.env`, written by `add-member.sh` |
| one Ollama for several brains on a box | config | `docker-compose.override.yml`, written by `add-member.sh` |
| the Update tab on a box you alone run | config | `docker-compose.override.yml` (docker socket); never on a shared box, see MULTI_INSTANCE.md |
| the public chat's persona | config | `PUBLIC_PERSONA_PATH` in `.env` |
| which reasoner does the work | config | your seat: Claude or Codex, signed in from your own console |
| which threads get which colour mark | config | `ops/threads/lanes.json` in your world folder |

What changed in this pass, measured against what instances did before:

| variation point | before | now | gap left |
|---|---|---|---|
| federation peers | a compose override bind-mounted one file over the code tree (three brains did this) | `instance/known_peers.toml`, read first; the old place still works | none |
| an instance's own pack | a new file in the tracked `brain-apps/packs/` (an edit of the core tree) | `instance/packs/<name>.json`, validated like a shipped pack, never replacing one | none |
| an app in the menu | not possible: the menu showed only built-in tabs | `pinnedApps` (Settings, "Apps in the menu"), up to eight | none |
| an instance's own working page | `CC_PAGES` replaced the whole shipped list | `CC_PAGES_EXTRA` adds to it | none |
| the theme list | Settings offered fourteen themes, the api accepted nine (saving dusk, ocean, rose, sage or sand failed) | one list of fourteen, a test keeps the four copies equal | your own palette still needs code (below) |

## The instance folder

`instance/` sits in the checkout beside `docker-compose.yml`.
Git ignores everything in it except its README and `examples/`, so an Update never touches it and a pull never conflicts with it.
The api reads it read-only at `/app/instance`; the checkout's owner writes it.
Symlinks in it are refused.
`BRAIN_INSTANCE_DIR` moves it (tests use this).

## Worked examples

### 1. Your own pack

```
mkdir -p instance/packs
cp instance/examples/packs/my-desk.json instance/packs/my-desk.json
```

Change the apps in it (each one a GitHub URL with `repo_url`, or a shipped app with `shipped`).
The pack shows on the Apps page with `"source": "instance"` in `GET /apps/packs`.
Install it there, or with `POST /apps/packs/my-desk/install`.
It goes through the same gates as every app: manifest schema, reserved ids, route collisions, your approval.
A pack named like a shipped one (`base`, `music`) is ignored: you add packs, you never replace the shipped ones.

### 2. Your own peers

```
cp api/identity/known_peers.toml.example instance/known_peers.toml
# add the peers you trust, then
docker compose up -d api
```

A brain that already mounts `api/identity/known_peers.toml` through `docker-compose.override.yml` keeps working.
To move it: copy the file to `instance/known_peers.toml`, delete the mount line from the override, `docker compose up -d api`.

### 3. An app in the menu

Settings, Brain layout, "Apps in the menu": press an installed app and it gets its own tab after the built-ins.
The same through the api:

```
curl -X PUT .../appearance -H 'Content-Type: application/json' -d '{"pinnedApps": ["daybook", "week"]}'
```

Ids only, at most eight; an app that is not installed or is switched off is simply not shown.
A pinned tab shows in the newcomer mode too.

### 4. A working page of your own

A working page is an HTML file your brain's scripts write to `~/out/<name>/index.html`, served at `/cc/page/<name>/` on the console's own origin so it can talk to the bridge (docs/CC.md, "Working pages").
Add its name to the bridge's env file and restart the bridge:

```
CC_PAGES_EXTRA=garden
sudo systemctl restart cc-bridge
```

`/cc/page/garden/` then serves `~/out/garden/index.html`.
Names are lowercase letters, digits and dashes.
Such a page runs with the console's authority, like the shipped ones: list only pages your own scripts write.
For anything a stranger wrote, use an app instead: apps run sandboxed.

### 5. An app of your own

The usual way to add a surface.
Start from `registry/schema/brain/app.example.yaml` (in hbar.world) or any app in `brain-apps/shipped/`, read `brain-apps/README.md` (the bridge intents, the sandbox), put it on GitHub, paste the URL on the Apps page.

## You do need to fork (or send a pull request) to...

| what | why it is core | cost to open it up |
|---|---|---|
| a palette of your own (new colours, not one of the fourteen) | skins are CSS in `ui/pages/_app.js` and closed lists in three places | about 3 hours: an `instance/skins.json` of hex tokens, checked, served by the bridge, painted by the console |
| a new full page inside the console (not an app, not a working page) | Next.js pages are compiled into the console | an app or a working page covers most needs; a page loader would mean running instance code on the console's origin, a security change |
| an extension that reaches into every screen (voice input, hotkeys, overlays) | the second category in `brain-apps/README.md` is still a design | about 20 to 24 hours with a security review: `type: extension` in the manifest, a loader, new scopes |
| a new bridge intent for apps, a new api route, a new tool | they are the sandbox's walls and the brain's doors | send a pull request; walls are reviewed in one place for every brain |
| the kernel, the permit gate, the memory write path | the trust model | send a pull request |
| the console reading the catalog arrangement (only chosen items shown) | the arrangement is stored but the menu does not read it yet (docs/PERSONALIZATION.md section 4) | about 4 hours, in the template, for everyone |

The surfaces built for the operator's own brain (the music rooms, the Live door, sing, tape, the systems wall) still live in the core as built-in pages.
That is the largest piece of variation that is not yet an app or a pack; moving them into a music pack with its own apps is about 30 to 40 hours and is listed as the next step.

## Rules that do not bend

- No billing, pricing or business logic in this template, from any extension point.
- Nothing here weakens the sandbox, the kernel or the permit gate: every point above is a closed list, an id, or a file the owner writes and the api only reads.
- Fix the template, not the instance: when every brain would want a change, it goes into the core by pull request, not into one brain's override.
