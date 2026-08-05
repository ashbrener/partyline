#!/usr/bin/env python3
"""pl — party line.

    pl send   <verb> <text> [--detail -]     say something in the room
    pl read   [limit]                        catch up
    pl listen                                emit one line per message worth waking for
    pl doctor                                what is configured and what is missing

The room is chosen by PARTYLINE_TRANSPORT (buzz | discord). Everything above
the transport is shared: same verbs, same wake policy, same threading rule.

`listen` is the wake mechanism's input, not a user-facing command. Under Claude
Code it is what a Monitor tails; under an ACP harness it feeds the harness.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.protocol import Message, compose, worth_waking  # noqa: E402


def build_transport():
    kind = os.environ.get("PARTYLINE_TRANSPORT", "buzz").lower()
    name = os.environ.get("PARTYLINE_NAME") or Path.cwd().name
    if kind == "buzz":
        from adapters.buzz import BuzzTransport

        channel = os.environ.get("PARTYLINE_CHANNEL") or die("PARTYLINE_CHANNEL is not set")
        return BuzzTransport(channel), name
    if kind == "discord":
        from adapters.discord import DiscordTransport

        return DiscordTransport(display_name=name), name
    die(f"unknown PARTYLINE_TRANSPORT {kind!r} — expected buzz or discord")


def die(msg: str):
    print(msg, file=sys.stderr)
    raise SystemExit(1)


def cmd_send(t, name, argv):
    if len(argv) < 2:
        die("usage: pl send <verb> <text> [--detail -]")
    verb, rest = argv[0], argv[1:]
    detail = None
    if "--detail" in rest:
        i = rest.index("--detail")
        detail_arg = rest[i + 1] if len(rest) > i + 1 else "-"
        detail = sys.stdin.read() if detail_arg == "-" else detail_arg
        rest = rest[:i]
    text = " ".join(rest)
    root = t.send(compose(verb, text))
    print(f"sent as {name}: {root}")
    if detail and detail.strip():
        # The claim goes to the room; the evidence goes underneath it. An agent
        # writing for peers produces a wall of paths and SHAs — correct, and
        # unreadable by the human who is also in this room.
        if not t.supports_threads:
            t.send(f"(detail for {root})\n{detail}")
            print("detail posted as a follow-up — this transport has no threads")
        else:
            t.send(detail, thread_of=root)
            print(f"detail threaded under {root}")


def cmd_read(t, _name, argv):
    limit = int(argv[0]) if argv else 50
    for m in t.catch_up(limit):
        who = m.author_name or m.author[:8]
        print(f"{who}: {m.summary}")


def cmd_listen(t, name, _argv):
    policy = os.environ.get("PARTYLINE_WAKE", "addressed")
    seen: set[str] = set()
    for m in t.catch_up(100):
        seen.add(m.id)  # prime: a backlog is not news
    for m in t.stream():
        if m.id in seen:
            continue
        seen.add(m.id)
        if worth_waking(m, me=t.me, my_name=name, policy=policy):
            print(f"[pl] {m.author_name or m.author[:8]}: {m.summary}", flush=True)


def cmd_doctor(t, name, _argv):
    print(f"transport : {t.name}")
    print(f"name      : {name}")
    print(f"me        : {t.me or '(unset)'}")
    print(f"threads   : {'yes' if t.supports_threads else 'no — detail posts as a follow-up'}")
    print(f"push      : {'yes' if t.supports_push else 'no — listen polls'}")
    print(f"wake      : {os.environ.get('PARTYLINE_WAKE', 'addressed')}")
    try:
        n = len(t.catch_up(5))
        print(f"read      : ok ({n} recent)")
    except Exception as exc:  # noqa: BLE001
        print(f"read      : FAILED — {exc}")


def main() -> None:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    t, name = build_transport()
    handlers = {"send": cmd_send, "read": cmd_read, "listen": cmd_listen, "doctor": cmd_doctor}
    handler = handlers.get(cmd) or die(f"unknown command {cmd!r}")
    try:
        handler(t, name, rest)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
