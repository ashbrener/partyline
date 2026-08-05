"""What a transport has to be able to do. Four operations, nothing else.

A transport that cannot thread degrades to posting the detail as a second
message. A transport that cannot push degrades to polling. Neither changes
anything above this line — that is the whole point of the interface.
"""

from __future__ import annotations

import abc
from collections.abc import Iterator

from .protocol import Message


class Transport(abc.ABC):
    """One pipe. Buzz, Discord, Slack, a file on disk."""

    name: str = "transport"

    @property
    @abc.abstractmethod
    def me(self) -> str:
        """This session's handle in transport-native terms."""

    @property
    def supports_threads(self) -> bool:
        return False

    @property
    def supports_push(self) -> bool:
        """True if stream() blocks on the network rather than on a clock."""
        return False

    @abc.abstractmethod
    def send(self, text: str, *, thread_of: str | None = None) -> str:
        """Post, and return the new message's id.

        The id is what makes threading possible, so a transport that cannot
        report one back should raise rather than return something invented —
        a caller that threads onto a fabricated id loses the reply.
        """

    @abc.abstractmethod
    def stream(self) -> Iterator[Message]:
        """Yield messages as they arrive, oldest first, forever.

        Contract, learned the hard way on two transports:

        * Yield every message including this session's own. Filtering is the
          caller's job, because the caller is what dedupes.
        * Never yield the same id twice within one call.
        * Do not swallow a dead connection. A reader that cannot tell a quiet
          room from a broken socket is worse than a poller: it goes silent and
          looks healthy. Raise, and let the supervisor decide.
        """

    def catch_up(self, limit: int = 50) -> list[Message]:
        """Recent history, oldest first. Used to prime and to read back."""
        return []

    def close(self) -> None:
        pass
