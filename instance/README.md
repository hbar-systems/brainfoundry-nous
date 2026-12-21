created: 2026-12-19

# instance/: this brain's own configuration

Everything in this folder belongs to this one brain and stays out of git (only this README and `examples/` are tracked).
An Update pulls the template and never touches what is here.
The api reads it read-only at `/app/instance`; the checkout's owner writes it.

| file | what it does | read by |
|---|---|---|
| `known_peers.toml` | the federation peers this brain pins (same format as `api/identity/known_peers.toml.example`) | `api/identity/peers.py` |
| `packs/<name>.json` | a pack of your own, beside the shipped ones; install it from the Apps page or `POST /apps/packs/<name>/install` | `api/apps.py` |

A shipped pack's name always wins: an instance pack named `base` or `music` is ignored.
Symlinks are refused.
Restart the api after adding `known_peers.toml` (`docker compose up -d api`); packs are read on each request.

Worked example: `examples/packs/my-desk.json`. Copy it to `instance/packs/my-desk.json`, change the apps, and it shows on the Apps page.
The whole list of what an instance can change without a fork: `docs/EXTENDING.md`.
