"""Read survey posts from public Telegram channels through a user account (Telethon).

The Bot API can't read channels the bot doesn't run, so this logs in as Heris's own account
with a saved session string. It only reads: it never joins, posts or reacts.

Env (all three needed, otherwise this source is skipped):
  TG_API_ID, TG_API_HASH   from https://my.telegram.org -> API development tools
  TG_SESSION               from `python3 -m study_alerts.make_session`
  TG_CHANNELS              optional, comma-separated usernames (default: Surveyofficial)
"""

from __future__ import annotations

import asyncio
import os

DEFAULT_CHANNELS = "Surveyofficial"
PER_CHANNEL = 60


def configured() -> bool:
    return all(os.environ.get(k) for k in ("TG_API_ID", "TG_API_HASH", "TG_SESSION"))


def _urls(msg) -> list[str]:
    """Every link in a message: plain URLs, text links ("CLICK HERE") and inline buttons."""
    from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl

    urls: list[str] = []
    for ent, text in msg.get_entities_text() or []:
        if isinstance(ent, MessageEntityTextUrl):
            urls.append(ent.url)
        elif isinstance(ent, MessageEntityUrl):
            urls.append(text)
    markup = getattr(msg, "reply_markup", None)
    for row in getattr(markup, "rows", None) or []:
        for button in row.buttons:
            if getattr(button, "url", None):
                urls.append(button.url)
    return urls


async def _fetch(channels: list[str]) -> list[dict]:
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    out: list[dict] = []
    client = TelegramClient(StringSession(os.environ["TG_SESSION"]),
                            int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("[telegram] session is not logged in; run make_session again")
            return out
        for name in channels:
            try:
                n = 0
                async for msg in client.iter_messages(name, limit=PER_CHANNEL):
                    if not msg.message:
                        continue
                    out.append({
                        "id": f"{name}:{msg.id}",
                        "channel": name,
                        "text": msg.message,
                        "urls": _urls(msg),
                        "date": int(msg.date.timestamp()),
                    })
                    n += 1
                print(f"[telegram:@{name}] {n} posts")
            except Exception as exc:  # one bad channel shouldn't stop the others
                print(f"[telegram:@{name}] failed: {type(exc).__name__}: {exc}")
    finally:
        await client.disconnect()
    return out


def fetch() -> list[dict]:
    if not configured():
        return []
    try:
        import telethon  # noqa: F401
    except ImportError:
        print("[telegram] telethon is not installed, skipping")
        return []
    channels = [c.strip().lstrip("@") for c in (os.environ.get("TG_CHANNELS") or DEFAULT_CHANNELS).split(",") if c.strip()]
    try:
        return asyncio.run(_fetch(channels))
    except Exception as exc:
        print(f"[telegram] failed: {type(exc).__name__}: {exc}")
        return []
