---
created: 2026-12-21
by: SEATS-2 "Cockpit"
---

# Seats: what a seat must provide

A seat is whoever answers a thread in the console. Today there are three: **Claude** (the Claude Code CLI), **Codex** (the Codex CLI) and **Any model** (an open model on your own endpoint, or any provider with a Chat Completions address). A thread holds its seat and the model inside it. Switch with the row above the composer or with `/model` (docs/CC.md, "Seat switching").

We do not add a seat per provider. Gemini, Grok, Mistral, Groq, OpenRouter, a vLLM pod: each is an **address** on the Any-model seat, added in Settings without code (below).

## The contract

Every seat gives the console the same five things. A seat that cannot give one says so, and the console does not offer it.

| | what the seat provides | Claude | Codex | Any model |
|---|---|---|---|---|
| **turn** | one message in, one answer out, streamed (start, text, tool, done), with its session kept on the thread | `claude -p --output-format stream-json --resume` | `codex exec --json resume` | Chat Completions, history kept by the bridge (last 6 exchanges) |
| **tools through the permit gate** | every write or command passes the same gate: the posture (cards, auto, judged) and the permit cards. A seat never gets a looser mode by being switched to | permit hook (`--settings`), posture | card hook (gated write mode, CC_CODEX_WRITE=1) or read-only | three read tools (read_file, list_files, search), confined to the brain's folder; a change comes back as a `<box-proposal>` card that runs only on Send. Pinned to cards: the posture never applies. **Talk only** when the address takes no tools, and it says so |
| **files** | reads the brain's folder and the attachments in `in/` | yes | yes | read tools only (none when talk only) |
| **stop** | Stop or Esc ends the turn; what was said stays | yes | yes | yes, between calls |
| **usage** | tokens in and out per turn, on the answer's footer; the model that answered | yes, plus context used and the plan's weekly use (`/context`, `/usage`) | yes | tokens, and the provider's own cost when it sends one (OpenRouter-style `usage.cost`) |

The gate is the same for every seat. It is the boundary; a seat is what sits inside it.

## Each seat's models (2026-12-21, SEATS-3)

The row above the composer shows every seat with its model at rest: `Claude · Fable | Codex · GPT-6.1 Terra | Any · set up` (the model this thread holds on that seat, else the seat's default; a seat that cannot answer shows its missing step in a word). Pressing a seat opens that seat's own list; one press on a model switches seat and model together and holds them on the thread. The list is read from the seat itself (scripts/cc/cc_seats.py, GET /cc/seats):

| seat | where the list comes from | the one line on each model |
|---|---|---|
| Claude | the Claude CLI's own price list in the hands' `~/.claude.json` (`additionalModelCostsCache`), read as the hands; only model ids and output prices leave that process. Each family alias (fable, opus, sonnet, haiku) runs the newest id of the family; the older ids sit under "older versions" | from the price rank among the newest of each family: the dearest is "strongest", the cheapest "fastest and cheapest", with the price ratio to the cheapest |
| Codex | `codex debug models` run as the hands (the CLI's catalog for this account), else its cache `~/.codex/models_cache.json`; its "list" models in its own order. The model Codex runs unnamed is `model` in `~/.codex/config.toml`, else the first listed | the CLI's own description; a retirement date when the CLI gives one (past it, the model is faded) |
| Any model | the endpoint's `GET /models`, the stack's Ollama, and the Settings addresses | the size in the name (3B: small and fast), and whether it runs on this box's processor |

Both lists are cached 10 minutes; "recheck" in the list reads them again. A model the account refuses on a real turn (the CLIs' own words: Claude "There's an issue with the selected model (X)", Codex "The 'X' model is not supported when using Codex with a ChatGPT account") is remembered in the bridge's `model-refusals.json`, shown faded with that reason, and the thread goes back to the seat's default instead of holding it. A later turn that answers on it clears the mark. Nothing here touches the gate.

## Add any model (no code)

Settings, **Seats**, **Any model: an address**:

1. **name**: one short word (`openrouter`, `groq`, `my-gpu`).
2. **address**: the provider's OpenAI-compatible base, ending before `/chat/completions` (for example `https://openrouter.ai/api/v1`, `https://api.groq.com/openai/v1`, `https://fal.run/openrouter/router/openai/v1`, or `http://100.x.y.z:8000/v1` for a pod on your tailnet). https is required unless it is this box or the tailnet.
3. **key**: `Bearer key` for most providers, `Key (fal)` for fal, `no key` for your own endpoint. The key is kept on the box in the bridge's `endpoints.json` (mode 0600). It is never in the repo, never on a command line, and never sent back to the page; the page shows "key set".
4. **models**: as the provider writes them, comma separated (`qwen/qwen3-30b-a3b-instruct-2507, x-ai/grok-4`).
5. **reads files** or **talk only**. If an address refuses tools anyway, that turn runs talk only and says so.

Press **test** beside a model: one tiny message proves the address, the key and the model (it costs a few tokens at the provider). The models appear at once in the switchboard under Any model, and `/model <part of the name>` finds them.

## The "/" list

Typing `/` in the composer opens what the current seat offers, searchable, one line each (scripts/cc/cc_commands.py, GET /cc/commands). It holds:

- the console's own commands, on every seat (`/new`, `/stop`, `/model`, `/threads`, `/files`, ...);
- settings held on the thread for its next turns: `/effort` (Claude `--effort`, Codex `model_reasoning_effort`) and `/plan` (Claude plan mode: reads and plans, changes nothing; stricter than any posture);
- the seat's own commands that answer headless, run on the thread's own session (POST /cc/seat-command): on Claude `/context`, `/usage`, `/compact`, `/recap`, `/goal`, `/mcp`, `/output-style` (measured against `claude -p --resume`, CLI 2.1.325, 2026-12-21);
- on Claude, the installed skills (`~/.claude/skills`), sent to the reasoner as typed.

Whatever a seat does not support is not in its list. At rest, a few words beside the seat say what has state: context used, effort, plan, running work.
