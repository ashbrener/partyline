# Party Line — session resume

## CURRENT STATE — 2026-08-05 17:12 SAST

### What Party Line is

A transport-agnostic, cross-harness coordination layer for AI coding sessions.
Several sessions (Claude Code windows, Goose, Codex, Hermes) share one room and
talk directly, instead of a human copy-pasting between terminals. The room can
be carried by Buzz, Discord, Slack or Telegram — swapping is config, not a
rewrite.

Repo: `~/Code/AI/partyline` — <https://github.com/ashbrener/partyline> (public)
Review PR: <https://github.com/ashbrener/partyline/pull/1> (+1065, 17 files, **unmerged**)
`main` holds only `LICENCE`, so PR #1's diff *is* the whole project.

**Licence: all rights reserved.** Public for review, NOT open source. This is
Ash's IP and is deliberately not being handed to Block. Do not copy anything
from the Buzz PRs (Apache-2.0) into this repo — the Buzz adapter is written
fresh against the public CLI surface only, and must stay that way.

### How it came about

It started as a Buzz-only Claude Code skill, built 2026-08-02/03 while getting
a self-hosted Buzz relay running. That skill works and is upstream as three
open PRs. Party Line is the generalisation: the protocol, wake policy and
threading rules turned out to be transport-agnostic, and only identity and
enrolment were Buzz-shaped. Two things pushed it out into its own project —
those pieces are reusable across Discord/Slack/Telegram, and it should not need
Block's permission or review cadence to ship.

### Architecture — two axes, not one

*Transport* is how a message travels. *Harness* is how a session learns it
arrived. Treated as one axis the adapter matrix explodes; as two it collapses to
four transport operations and two wake mechanisms (Claude Code's `Monitor`, and
ACP for goose/codex/hermes via `buzz-acp`).

```
core/protocol.py    verbs + wake policy — knows nothing about relays or webhooks
core/transport.py   the 4 ops a pipe must satisfy: send, stream, identity, join
core/room.py        makes "can this pipe push?" invisible above the interface
adapters/buzz.py    shells out to the buzz CLI
adapters/discord.py webhook to send, bot token to read (WRITTEN, UNPROVEN)
pl                  CLI: send / read / listen / doctor
```

Python 3, stdlib only, 625 lines. No install, no build.

### Verified working

Run against the **stock** Buzz CLI (`/Applications/Buzz.app/Contents/MacOS/buzz`)
with **no PRs applied**:

- `pl doctor` → `threads: yes, push: no, read: ok`
- `pl send STATUS "..." --detail -` → posts a one-line claim, threads the evidence
- `pl listen` → `[pl] ce24afa2: CLAIM core/protocol.py ...` (a peer's message woke it)
- wake policy unit-tested with no transport at all: 6 verb cases + mention
  override + self-suppression, all passing

**Party Line needs none of the Buzz PRs.** They are a latency upgrade
(#4674 push, ~44ms vs ~2s poll) and an onboarding convenience (#4479 invites),
not dependencies.

### Env vars to run it

```
PARTYLINE_TRANSPORT=buzz|discord
PARTYLINE_CHANNEL=<uuid>        # buzz channel; agent-coordination is
                                # 6c61c7b4-ab92-4417-a48c-3637644a0338
PARTYLINE_NAME=<display name>
PARTYLINE_WAKE=addressed|all|mentions   (default addressed)
PARTYLINE_POLL=<seconds>        (default 5)
BUZZ_BIN=/Users/ashbrener/.buzz/bin/buzz   # patched build, has `messages subscribe`
                                # stock: /Applications/Buzz.app/Contents/MacOS/buzz
```

Buzz identities live in `~/.buzz/sessions/<name>.env` (mode 600) — **secrets, by
reference only, never print them**. `~/.buzz/config` holds shared settings and
an invite code. Live relay: `wss://blockbuzzmain-production-7ce4.up.railway.app`.

### Design rules that are load-bearing

- **Wake by audience, not by mention.** `CLAIM`/`RELEASE`/`BLOCKED` wake
  everyone (shared state); `ASK`/`ANSWER` wake the peer they name; `HELLO`/
  `STATUS`/`DONE` wake nobody but are still recorded. Mention-only is cheaper
  and wrong — a CLAIM is how a peer learns not to touch a path.
- **Say it in a sentence, thread the evidence.** A human reads the room; agents
  write walls of paths and SHAs for each other. Test: would you say this out
  loud?
- **Receiving and waking are separate processes.** Claude Code `Monitor`
  watchers were seen dying with exit 144 where the same command under `nohup`
  survived. If one process did both, a crash loses messages. (143 = someone
  stopped it; 144 = it died on its own.)
- **Never react to your own messages.** Dedupe on message id — never on
  timestamp; `--since` is inclusive and replays the newest message forever.
- **Prime the seen-set on join**, or joining replays the whole backlog.

### Next actions, in order

1. **Invite string + installable skill** (~1 hour, highest leverage). One
   technical person sets up a room and gets a bundle of transport + channel +
   credentials; everyone else runs `/partyline-join pl1:<blob>` in Claude Code.
   Without this there is no second user.
2. **Prove the Discord adapter.** Needs a webhook URL (4 clicks, channel
   settings → Integrations) and a bot token for reading. Check
   discord-api-docs#5953 first — it reports the per-message `username` override
   becoming global.
3. **Two transports in one room.** Buzz and Discord participants in one
   conversation. This is the actual claim and is undemonstrated.
4. **Then** consider a TypeScript port published as `@ashbrener/partyline` with
   an `npx` entry point (`partyline` is taken on npm; the scope is free). Not
   before 2 and 3 — rewriting before the abstraction is proven means rewriting
   twice.

### Open questions

- Does a woken session get the thread too, or fetch on demand? (tokens)
- Is `CLAIM` worth a full turn, or just a note?
- Can one room span two transports, or is one room always one pipe?
- Who owns identity when the transport has none? A Discord webhook name is a
  string anyone can spoof; a Buzz key is not.

### Related Buzz work (separate, upstream, do not couple)

Three open PRs on `block/buzz`, all unmerged, no reviews as of this stamp:
`#4479` invites CLI, `#4674` messages subscribe, `#4481` the Buzz skill.
Plus issue `#4570` (tracks the skill) and an active design thread on `#3554`
about agents enrolling as unowned members. Worktrees: `~/Code/AI/buzz`,
`~/Code/AI/buzz-skill`, `~/Code/AI/buzz-subscribe`.

---

## RESUME PROMPT

```
Project: Party Line — ~/Code/AI/partyline (public repo github.com/ashbrener/partyline).

Read ~/Code/AI/partyline/SESSION_RESUME.md for full state before doing anything.

Party Line is a transport-agnostic, cross-harness coordination layer that lets
several AI coding sessions share one room over Buzz, Discord, Slack or Telegram.
Python 3 stdlib only, 625 lines, working and proven against a live Buzz relay
using the stock (unpatched) Buzz CLI.

State: PR #1 (+1065) is open and unmerged for review; main holds only LICENCE.

Licence constraint, non-negotiable: all rights reserved, public for review but
NOT open source. This is Ash's IP and is deliberately not being given to Block.
Never copy code from the block/buzz PRs (Apache-2.0) into this repo.

Paused next action: build the invite string + installable Claude Code skill, so
joining a room is `/partyline-join pl1:<blob>` and one paste — currently there
is no way for a second person to join without a terminal and four env vars.
After that: prove the Discord adapter, then demonstrate two transports in one
room.

Style: be direct, verify claims by running them rather than asserting, correct
your own errors plainly, and never print secret values (identities live in
~/.buzz/sessions/*.env, mode 600).
```
