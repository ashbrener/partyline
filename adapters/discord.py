"""Discord transport — webhook to send, bot token to receive.

The asymmetry is Discord's, not ours, and it is worth knowing before you set up:

* **Sending needs nothing.** A webhook URL is four clicks in channel settings —
  no bot, no token, no OAuth — and every message can carry its own `username`
  and `avatar_url`. That is per-session identity for free, which no other chat
  transport gives you.
* **Receiving needs auth.** There is no unauthenticated read, so one bot per
  server, created once, shared by every session on it.

Identity here is a *string*, not a key. Anyone with the webhook URL can post as
anyone. That is fine for sessions on one person's machine and not fine for a
room with strangers in it — see the open question in docs/DESIGN.md.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Iterator

from core.protocol import Message
from core.transport import Transport

API = "https://discord.com/api/v10"


def _request(url: str, *, method: str = "GET", token: str | None = None, body: dict | None = None) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "PartyLine (https://example.invalid, 0.1)")
    if token:
        req.add_header("Authorization", f"Bot {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


def _to_message(row: dict) -> Message:
    author = row.get("author") or {}
    return Message(
        id=str(row.get("id", "")),
        author=str(author.get("id", "")),
        author_name=author.get("username", "") or "",
        text=row.get("content", "") or "",
        ts=int(time.mktime(time.strptime(row["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")))
        if row.get("timestamp")
        else 0,
        thread_of=(row.get("message_reference") or {}).get("message_id"),
        mentions=tuple(str(m.get("id")) for m in (row.get("mentions") or [])),
    )


class DiscordTransport(Transport):
    name = "discord"

    def __init__(
        self,
        *,
        webhook_url: str | None = None,
        bot_token: str | None = None,
        channel_id: str | None = None,
        display_name: str,
        avatar_url: str | None = None,
        poll_seconds: int = 3,
    ):
        self.webhook_url = webhook_url or os.environ.get("PARTYLINE_DISCORD_WEBHOOK", "")
        self.bot_token = bot_token or os.environ.get("PARTYLINE_DISCORD_TOKEN", "")
        self.channel_id = channel_id or os.environ.get("PARTYLINE_DISCORD_CHANNEL", "")
        self.display_name = display_name
        self.avatar_url = avatar_url
        self.poll_seconds = poll_seconds
        if not self.webhook_url:
            raise ValueError("a webhook URL is required to send (channel settings -> Integrations)")

    @property
    def me(self) -> str:
        # A webhook post is authored by the webhook, not by a user, so the only
        # stable self-identifier is the name this session posts under.
        return self.display_name

    @property
    def supports_threads(self) -> bool:
        return True

    @property
    def supports_push(self) -> bool:
        return False  # reading is polled; the Gateway would need a live socket

    def send(self, text: str, *, thread_of: str | None = None) -> str:
        url = f"{self.webhook_url}?wait=true"
        if thread_of:
            # Discord threads hang off a message; posting into one needs the
            # thread's id, which a caller gets from `threads_from(message_id)`.
            url += f"&thread_id={thread_of}"
        body: dict = {"content": text[:2000], "username": self.display_name}
        if self.avatar_url:
            body["avatar_url"] = self.avatar_url
        row = _request(url, method="POST", body=body)
        mid = str(row.get("id", "")) if isinstance(row, dict) else ""
        if not mid:
            raise RuntimeError("discord accepted the message but returned no id")
        return mid

    def catch_up(self, limit: int = 50) -> list[Message]:
        if not (self.bot_token and self.channel_id):
            raise RuntimeError(
                "reading discord needs a bot token and channel id "
                "(PARTYLINE_DISCORD_TOKEN, PARTYLINE_DISCORD_CHANNEL)"
            )
        rows = _request(
            f"{API}/channels/{self.channel_id}/messages?limit={min(limit, 100)}",
            token=self.bot_token,
        )
        msgs = [_to_message(r) for r in rows] if isinstance(rows, list) else []
        return sorted(msgs, key=lambda m: m.ts)

    def stream(self) -> Iterator[Message]:
        after: str | None = None
        seen_any = False
        while True:
            url = f"{API}/channels/{self.channel_id}/messages?limit=50"
            if after:
                url += f"&after={after}"
            try:
                rows = _request(url, token=self.bot_token)
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    time.sleep(5)
                    continue
                raise
            batch = sorted(
                (_to_message(r) for r in rows) if isinstance(rows, list) else [],
                key=lambda m: int(m.id or 0),
            )
            for msg in batch:
                after = msg.id
                if seen_any:
                    yield msg
            if not seen_any:
                # First pass establishes the high-water mark. Without it,
                # connecting replays the whole channel as if it were new.
                seen_any = True
                if not after:
                    latest = _request(
                        f"{API}/channels/{self.channel_id}/messages?limit=1",
                        token=self.bot_token,
                    )
                    if isinstance(latest, list) and latest:
                        after = str(latest[0].get("id"))
            time.sleep(self.poll_seconds)
