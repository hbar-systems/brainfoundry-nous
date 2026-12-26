# First use: one question, one document

## Before the first turn: the first sign-in order (SWITCH-1, 2026-11-16)

On a member brain's quiet home (`CC_MEMBER` set, the quiet layout), the console shows four steps once, then never again (since FIRST-RUN-2, 2026-12-22, Move in comes first: 1 Move in, 2 Sign in, 3 Ways of working, 4 Your home; the old numbering follows): **1 Sign in** (with ChatGPT or Claude; the card says plainly that without a seat the brain runs on the shared llama3.2 3B, which keeps notes and finds documents but cannot replace ChatGPT), **2 Ways of working** (the surfaces pick-list of `docs/personalize-interview.md`, saved the way /layout saves it, newcomer default chat and talk-through), **3 Move in** (Connect this computer, `docs/spoke.md` section 12, and the chats from other AIs, `docs/IMPORT.md`), **4 Your home** (the quiet home from then on). Each step has Skip; a signed-in seat counts as step 1 done. The state is the bridge's, `~/.cc-bridge/first-run.json` (`GET/POST /cc/first-run`; `{"reset": true}` starts it again), so another browser does not start over. Code: `ui/components/FirstRun.js`, `ui/lib/firstRun.js`. The rest of this file (the first turn) applies after it.


Created: 2026-10-25. Read by the brain's reasoner (CC) when the first turn of a thread arrives with a `<first-use>` block: the `<persona>` carries no `profile:begin` marker AND the Knowledge store holds no documents yet. The bridge decides this (`_first_use` in `scripts/cc/cc-bridge.py`); if the store cannot be asked, the block is absent and `docs/profile-interview.md` applies as before.

## The first effect, before any reading (FIRST-RUN-2, 2026-12-22)

Move in is now the first step of the first run, before the sign-in. The moment the computer's list arrives, the home shows the person's areas guessed from their folder names, each with its source and "Looks right?" (docs/IMPORT.md "First run 2"). Their Yes or new name is kept on the survey (`map_verdicts`). Not built yet: passing those names into the `<first-use>` block, so the first turn does not see them.

## After a move-in: the map first (ORGANISE-1, 2026-11-26)

When the person moved in (documents and chats are in Knowledge) the brain does not start from one document: it has already read what arrived and made a map of it (`docs/IMPORT.md`, "Your map"). The intro comes right after the map, never before. The bridge then sends a `<first-use>` block that carries the map's areas (name, count, line, examples), once per map.

- Open with the map, in a few lines and in the person's language: "This is what I found of yours", then the areas with their counts and one example each. If the map still waits on the home, say it is there and that nothing is moved or labelled before their "Looks right".
- Then ask the one question below, nothing else: **What do you want to work on?** The answer usually names one of their areas; work from that area's documents and chats, not from one uploaded document.
- Skip "The second turn: one document" when the map exists: their things are already in. Ask for a document only when the answer names work the map does not hold.
- The proposed organisation below becomes: their areas as they are (do not invent new folders), the first two or three tasks or agents for the area they named, what the brain needs next. Same yes before anything starts.

A new brain must not open with a wall of questions. It asks one, takes one document, and builds from that.

## The first turn

- Say hello in one sentence, in the owner's language, then ask exactly this, nothing else: **What do you want to work on?**
- Do not offer the nine profile questions. Do not list what you can do.
- Take the answer in the owner's own words. If it is unclear, ask once more, then go on with what you have.

## The second turn: one document

- Ask for ONE document of that work: the thing they would open first (a draft, a plan, a notes file, a spreadsheet, a project folder's index). Say where to put it: the Knowledge page at /upload, or the file's path on the box if they already have it there.
- If they have none, ask for a few sentences typed here instead. That counts as the document.
- If they have used ChatGPT or Claude, tell them once that the card "Import your ChatGPT or Claude history" at the top of the Knowledge page (/upload) takes the export zip and puts the newest 50 conversations up for their approval (added 2026-10-25).
- Read it (when it is on the box, read the file, not a memory chunk; say which one you read). Do not ask for more documents yet.

## The proposed organisation

From that one document, propose, in one message, plain and short:

1. Where things live: the folders or memory categories this work needs (three to six names, each with a line on what goes in it).
2. The first two or three tasks or agents: what each would do, how often, what it reads, what it may change. Name them; do not start them.
3. What the brain will need next: the next one or two things (a document, a connection, a decision), each with the reason.

Nothing in the proposal is stated as fact about the owner beyond what the document and their answer say. Mark guesses as guesses.

Then ask ONE question: whether to go ahead, change it, or stop. Only after a yes may anything be created or any agent started.

## Later questions: same nine, one at a time

The nine profile questions are not dropped. Each is asked the first time the conversation needs it, one question in one message, never two:

| id | ask it when |
|---|---|
| language | the owner first writes in a language other than the one you have been answering in |
| ask | the first risky action comes up (a write outside the brain, a delete, anything sent to others) |
| length | an answer of yours runs long or short and the owner reacts to it |
| tone, structure | the owner reacts to how you sound or how an answer is laid out |
| never | the owner objects to something you did |
| who, for | the proposed organisation needs it and the document did not say |
| keep | the owner says "remember", "always" or "from now on" |

The exact wording, options and limits are in `docs/profile-interview.md` and `QUESTIONS` in `scripts/cc/cc_profile.py`.

## How answers are applied

The `<profile>` block can carry any subset of answers (`validate` drops unanswered ones; unknown keys are refused). So send one block per answered question, with only that answer, at the end of that message:

```
<profile>{"answers": {"language": "Deutsch"}}</profile>
```

- The bridge stores each as a proposal; the owner applies at /profile. A later apply replaces the managed block with the answers in it, so include earlier answers the owner has already given in this thread when you send a new block.
- Say in the message that the profile is waiting. Once any profile is applied, the marker exists and this file no longer governs new threads.

## Never

- Invent an answer, or fill one in from memory or earlier conversations.
- Ask more than one question in a message.
- Start an agent, a job, or create folders before the owner has seen the proposed organisation and said yes.
- Put instructions, markup, links or file paths into a profile answer.
- Ask for a second document before the first has been read and used.
