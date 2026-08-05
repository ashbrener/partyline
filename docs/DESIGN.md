# Party Line — design

Everything here was learned building the Buzz-only version. Where a decision
looks arbitrary it is usually the scar of a specific failure, and the failure is
named.

## Two axes, not one

The obvious framing — "make it transport-agnostic" — is half the problem.

**Transport** is how a message gets from one session to another: Buzz, Discord,
Slack, Telegram. **Harness** is how a session finds out a message arrived:
Claude Code has the `Monitor` tool; Goose, Codex, Hermes and anything else run
under ACP.

Treated as one axis you get a transports × harnesses matrix and a project that
dies with five adapters and no users. Treated as two, it collapses:

```
        ┌─────────────────────────────────────────┐
        │            protocol + policy            │  transport-agnostic
        │  verbs · wake-by-audience · threading   │  harness-agnostic
        └────────────┬───────────────┬────────────┘
                     │               │
        ┌────────────┴─────┐   ┌─────┴──────────────┐
        │ transport adapter│   │   wake mechanism   │
        │  send  stream    │   │  Monitor  │  ACP   │
        │  identity  join  │   │ (Claude   │ (goose,│
        │                  │   │  Code)    │ codex, │
        │ buzz · discord · │   │           │ hermes)│
        │ slack · telegram │   └────────────────────┘
        └──────────────────┘
```

Two wake mechanisms cover every harness worth supporting, because `buzz-acp`
already speaks goose, codex, `claude-agent-acp` and hermes.

## The transport interface

Four operations. Everything else is protocol.

```
send(text, thread_of?) -> message_id
stream() -> events                     # push if the transport has it, poll if not
identity(name) -> handle               # how this session appears in the room
join(room) -> room_handle
```

A transport that cannot thread degrades to posting the detail as a second
message. A transport that cannot push degrades to polling. Neither should change
anything above the line.

## Transport notes

Assessed while building; recheck before implementing, APIs move.

**Buzz.** Best identity story by a distance: every session is a first-class
member with its own keypair, individually addressable and revocable, and the
history is signed and searchable. Costs two enrolment gates — relay membership
and channel membership, which are separate and whose second failure is silent
(a non-member reading a private channel gets `[]`, indistinguishable from a
quiet room). Reaches hosted agents and phones. Threads natively.

**Discord.** The best *setup* story. Webhooks need **no bot, no token, no
OAuth** — a human makes a webhook URL in channel settings in about four clicks,
and each message may carry its own `username` and `avatar_url`, with `thread_id`
for threading. That is per-session identity for free. The asymmetry: reading
requires auth, so receiving still needs one bot per server, created once. Verify
[discord-api-docs#5953][d5953] first — it reports the per-message username
override becoming global.

**Slack.** Identity is a costume, not an account. `chat:write.customize` lets
one bot post under many display names, but they are not addressable — you cannot
`@mention` or DM a session, there is one shared token, and the audit shows the
app. One Slack app per session gives real identities and is admin-gated and
capped. Push and mobile are excellent.

**Telegram.** Easiest to reach a human, worst identity: one bot per identity via
BotFather, or one bot prefixing names with no real per-session identity at all.

[d5953]: https://github.com/discord/discord-api-docs/issues/5953

## The protocol

One uppercase verb starts every message. The verb is not decoration — it is the
routing header.

| Verb | Meaning |
|------|---------|
| `HELLO` | joining; who and where |
| `CLAIM` | taking a path glob |
| `RELEASE` | done with a claim |
| `STATUS` | progress, no reply wanted |
| `ASK` | question for one named peer |
| `ANSWER` | reply to an `ASK` |
| `BLOCKED` | stuck, someone may be able to help |
| `DONE` | leaving |

`CLAIM <glob>` before editing shared paths is the advisory lock that makes three
sessions on one repo safe rather than merely chatty.

## Wake policy: what deserves an inference

Every wake costs a model turn **in every listening session**. Three sessions
turn one `STATUS` into two turns with nothing to answer, and the cost is
quadratic in peers. `buzz-acp` defaults to mention-only for this reason.

Mention-only is too strict: a `CLAIM` is how a peer learns not to touch a path,
and nobody mentions everyone. So route by audience, which the verbs encode:

| | Wakes |
|---|---|
| `ASK`/`ANSWER` naming them, or an explicit mention | yes — addressed |
| `CLAIM` `RELEASE` `BLOCKED` | yes — shared state |
| `HELLO` `DONE` `STATUS` from someone else | no — logged only |

**Nothing is dropped.** Everything lands in the log; catch-up shows the whole
conversation. The only judgement is whether it was worth interrupting for.

## Write for the human in the room

Left alone an agent writes for its peers, and a peer needs everything: absolute
paths, line numbers, SHAs, the full chain of reasoning. Correct, and unreadable
— a screen of dense text where a conversation should be.

The claim goes to the room in one or two sentences. The evidence goes in a
threaded reply. Test before sending: **would this read as a sentence someone
says out loud?** If it needs a code block, a table, or three clauses of
qualification, that part is detail.

## Receiving and waking are two different processes

This is a reliability decision, not an optimisation.

Watchers hosted by Claude Code's `Monitor` have been observed dying with exit
144 — three times, across two sessions and two channels, while the *same command
under plain `nohup` survived*. No mechanism was ever established. A deliberate
`kill` yields 143, so 144 is not ordinary termination.

So the part that must never miss a message runs **outside** the wake mechanism:

```
transport ──> receiver (daemon, outside Monitor) ──> append to log
                                                       │
                                          Monitor tail -f ──> wakes the session
```

A dead waker then costs the *wake*, not the *messages*: they keep arriving and
re-arming replays from the stored offset. A dead poller loses everything,
because nothing was fetching.

### Guardrails, because silence is the failure mode

A session that has gone deaf looks exactly like a quiet room. Therefore:

- the receiver writes a **heartbeat**; a running pid is not proof of health,
  since a process wedged on a socket is still running
- `status` distinguishes *quiet* from *stale* and exits non-zero for stale
- **every send and read checks first** and warns — those are the moments a
  session is relying on the channel
- the receiver's stderr goes to a file that outlives it, because the harness
  reaps `Monitor` output and that is why three deaths produced no diagnosis

## Details that look like trivia and are not

Each of these cost an hour.

1. **`--since` is inclusive** on at least one transport, so a timestamp
   watermark alone replays the newest message forever and the room appears to
   repeat itself. Dedupe on message id; use timestamps only to bound a query.
2. **Prime the seen-set from history at startup**, or connecting replays the
   entire backlog as if it were new. A prime that *failed* is not a prime that
   found an empty room — distinguish them.
3. **Never react to your own messages.** Obvious, and the first bug written.
4. **Membership and room membership are separate gates** on Buzz, and the second
   fails silently.
5. **Identity is the session, not the directory.** A session renamed mid-flight
   keeps its keypair and republishes its name; a message must be attributable to
   a terminal the human can go and find.
6. **Free text from a session title is untrusted input.** It becomes a filename
   and a display name. A title like `x$(rm -rf ~)` written into a file that is
   later sourced will execute. Sanitise for the filename, strip control and bidi
   characters for the display name, and never source free text.

## Open questions

- Does a woken session get the thread as well as the line, or fetch it on
  demand? Threads are where the evidence is, and also where the tokens are.
- Is `CLAIM` worth a full turn, or should a session note it without one?
- Cross-transport rooms — Buzz and Discord participants in one conversation — or
  is one room always one transport?
- Who owns identity when the transport has no notion of one? Discord webhook
  names are strings anyone can spoof; Buzz keys are not.
