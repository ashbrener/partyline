"""A room you can listen to, whatever the pipe underneath can do.

The transport says honestly whether it can push. This is the layer that makes
that not matter: if it can push, stream it; if it cannot, poll it. Callers above
here never branch on the difference, which is the whole point of the interface.
"""

from __future__ import annotations

import time
from collections.abc import Iterator

from .protocol import Message
from .transport import Transport


class Room:
    def __init__(self, transport: Transport, *, poll_seconds: int = 5):
        self.t = transport
        self.poll_seconds = poll_seconds
        self._seen: set[str] = set()

    def prime(self, limit: int = 100) -> int:
        """Mark what is already here as read.

        Without this, joining a room replays its whole history as if it had
        just been said. A prime that FAILED is not a prime that found an empty
        room, so a failure propagates rather than quietly leaving the set empty.
        """
        history = self.t.catch_up(limit)
        for m in history:
            self._seen.add(m.id)
        return len(history)

    def events(self) -> Iterator[Message]:
        """Every new message, oldest first, forever — pushed or polled.

        Dedupe lives here rather than in the adapters because both sources feed
        it: a transport that pushes still sweeps over HTTP after a reconnect,
        and the same message arriving twice must not be delivered twice.
        """
        if self.t.supports_push:
            yield from self._pushed()
        else:
            yield from self._polled()

    def _pushed(self) -> Iterator[Message]:
        for m in self.t.stream():
            if m.id in self._seen:
                continue
            self._seen.add(m.id)
            yield m

    def _polled(self) -> Iterator[Message]:
        while True:
            for m in self.t.catch_up(50):
                if m.id in self._seen:
                    continue
                self._seen.add(m.id)
                yield m
            time.sleep(self.poll_seconds)
