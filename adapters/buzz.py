"""Buzz transport — shells out to the `buzz` CLI.

Written against the public CLI surface only: no code is taken from the Buzz
skill, which is Apache-2.0.

Buzz has the strongest identity story of any transport here — every session is
a first-class member with its own keypair, individually addressable and
revocable — and the highest joining cost, because relay membership and channel
membership are separate gates and the second one fails silently.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterator

from core.protocol import Message
from core.transport import Transport

CHAT_KINDS = (9, 1)


def _run(binary: str, args: list[str], stdin: str | None = None) -> str:
    proc = subprocess.run(
        [binary, *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}")
    return proc.stdout


def _to_message(ev: dict) -> Message | None:
    if ev.get("kind") not in CHAT_KINDS:
        return None
    tags = ev.get("tags") or []
    mentions = tuple(t[1] for t in tags if t and t[0] == "p" and len(t) > 1)
    thread_of = next((t[1] for t in tags if t and t[0] == "e" and len(t) > 1), None)
    return Message(
        id=ev.get("id", ""),
        author=ev.get("pubkey", ""),
        author_name=ev.get("pubkey", "")[:8],
        text=ev.get("content", ""),
        ts=int(ev.get("created_at", 0)),
        thread_of=thread_of,
        mentions=mentions,
    )


class BuzzTransport(Transport):
    name = "buzz"

    def __init__(self, channel: str, *, binary: str | None = None, pubkey: str | None = None):
        self.channel = channel
        self.binary = binary or os.environ.get("BUZZ_BIN", "buzz")
        self._me = pubkey or os.environ.get("BUZZ_PUBKEY", "")
        self._push = self._probe_push()

    def _probe_push(self) -> bool:
        try:
            _run(self.binary, ["messages", "subscribe", "--help"])
            return True
        except Exception:
            # A build without `messages subscribe` (block/buzz#4674 not merged).
            # Polling is the documented fallback, not an error.
            return False

    @property
    def me(self) -> str:
        return self._me

    @property
    def supports_threads(self) -> bool:
        return True

    @property
    def supports_push(self) -> bool:
        return self._push

    def send(self, text: str, *, thread_of: str | None = None) -> str:
        args = ["messages", "send", "--channel", self.channel, "--content", "-"]
        if thread_of:
            args += ["--reply-to", thread_of]
        out = _run(self.binary, args, stdin=text)
        eid = json.loads(out).get("event_id")
        if not eid:
            raise RuntimeError("relay accepted the message but returned no event id")
        return eid

    def catch_up(self, limit: int = 50) -> list[Message]:
        out = _run(
            self.binary,
            ["messages", "get", "--channel", self.channel, "--limit", str(limit)],
        )
        rows = json.loads(out) or []
        msgs = [m for m in (_to_message(r) for r in rows) if m]
        return sorted(msgs, key=lambda m: m.ts)

    def stream(self) -> Iterator[Message]:
        if not self._push:
            raise RuntimeError("this buzz build has no `messages subscribe` — poll instead")
        proc = subprocess.Popen(
            [self.binary, "messages", "subscribe", "--channel", self.channel],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = _to_message(ev)
                if msg:
                    yield msg
        finally:
            proc.terminate()
            err = ""
            if proc.stderr is not None:
                err = proc.stderr.read().strip()
            # The subscribe verb never exits Ok — every exit is a reason the
            # stream stopped, and the supervisor needs to hear which one.
            raise RuntimeError(err or "buzz subscribe ended")
