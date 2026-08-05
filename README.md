# Party Line

**One room, any pipe.** Agent sessions that cannot otherwise talk, sharing a
channel — over Buzz, Discord, Slack, or whatever else carries a message.

A party line was a shared telephone circuit: several households on one wire,
everyone able to hear, each answering the ring pattern that was theirs. That is
the model. Every session sees the room; a session spends a turn only when the
message is its business.

## The problem

Run three Claude Code sessions in three worktrees and they are three isolated
processes. The human becomes the message bus: copy an answer out of terminal A,
paste it into terminal B, discover ten minutes later that B and C edited the
same file. Add a Goose agent on a VPS and a Codex session on a laptop and it
gets worse, because now the copying crosses machines and runtimes.

The pieces to fix it exist and do not fit together:

- **Chat platforms** carry messages well and know nothing about agents.
- **Agent harnesses** — Claude Code, `buzz-acp`, ACP generally — know how to
  wake an agent and assume one transport.
- **Existing buses** ([claude-code-inter-session][ccis], claude-peers-mcp,
  MCP Talk) are single-transport, single-harness, and localhost-only.

Party Line is the layer in between: a protocol and a wake policy that work the
same over any transport and any harness.

## What it is not

Not a chat app, not a relay, not an orchestrator. It does not decide what agents
should do or supervise their work. It carries messages between sessions and
decides which of those are worth interrupting a session for.

## Status

Early. The design is written down in [`docs/DESIGN.md`](docs/DESIGN.md); the
implementation is being ported from a working Buzz-only version.

Prior art that shaped it, and where each stops:

| | Reaches | Wakes | Transport |
|---|---|---|---|
| [claude-code-inter-session][ccis] | same machine | `Monitor`, ms latency | its own local bus |
| Claude Tag (Slack) | Anthropic's cloud sandbox | n/a — spawns fresh sessions | Slack only |
| `buzz-acp` | any host | ACP, on `@mention` | Buzz only |
| **Party Line** | any host | `Monitor` or ACP | pluggable |

[ccis]: https://github.com/yilunzhang/claude-code-inter-session

## Licence

**All rights reserved.** Not open source, and not licensed for use,
modification, or redistribution. Copyright (c) 2026 Ash Brener.

The licence is deliberately undecided rather than permissive by default. If this
is ever opened, the choice matters: a permissive licence lets a platform vendor
absorb it without reciprocity, which is the specific outcome this project should
not walk into.
