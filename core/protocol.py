"""The part that does not care what carries the message.

Verbs, and the decision about what deserves to interrupt a session. Both are
transport-agnostic by construction: nothing here knows whether a message came
from a relay, a webhook, or a file.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Shared state. Everyone needs these even though nobody is addressed by name:
# a CLAIM is how a peer learns not to touch a path, and nobody mentions
# everyone.
SHARED = ("CLAIM", "RELEASE", "BLOCKED")

# Addressed to one peer. Wakes that peer and nobody else.
DIRECTED = ("ASK", "ANSWER")

# Said for the record. Logged, read on the next catch-up, never interrupts.
AMBIENT = ("HELLO", "DONE", "STATUS")

VERBS = SHARED + DIRECTED + AMBIENT


@dataclass(frozen=True)
class Message:
    """One thing somebody said, in whatever room, over whatever transport."""

    id: str
    author: str  # transport-native handle: pubkey, user id, webhook name
    author_name: str  # what a human would call them
    text: str
    ts: int
    thread_of: str | None = None
    mentions: tuple[str, ...] = field(default_factory=tuple)

    @property
    def verb(self) -> str | None:
        head = self.text.strip().split(None, 1)
        if head and head[0].upper() in VERBS:
            return head[0].upper()
        return None

    @property
    def summary(self) -> str:
        """One line, for a wake notification. Never the whole message."""
        return " ".join(self.text.split())[:400]


def worth_waking(
    msg: Message,
    *,
    me: str,
    my_name: str,
    policy: str = "addressed",
) -> bool:
    """Should this message cost a model turn in this session?

    Every wake is an inference in *every* listening session, so an ambient room
    scales badly in peers: three sessions turn one STATUS into two turns with
    nothing to answer.

    Nothing is dropped by returning False — the message is still in the log and
    still shows up on the next catch-up. The only judgement is whether it was
    worth interrupting for.
    """
    if msg.author == me:
        return False  # never react to yourself; the first bug anyone writes
    if policy == "all":
        return True
    if me in msg.mentions:
        return True  # explicitly addressed, whatever it says
    if policy == "mentions":
        return False

    verb = msg.verb
    if verb in SHARED:
        return True
    if verb in DIRECTED and my_name:
        # "ASK auth-a: ..." — named in the part that addresses someone.
        return my_name.lower() in msg.text[:200].lower()
    return False


def compose(verb: str, body: str) -> str:
    """A message that routes. The verb is a header, not decoration."""
    verb = verb.upper()
    if verb not in VERBS:
        raise ValueError(f"unknown verb {verb!r}; expected one of {', '.join(VERBS)}")
    return f"{verb} {body.strip()}"
