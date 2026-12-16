"""List the people who pressed Start on the bot, so you can build the SUBSCRIBERS secret.

Run it in your own terminal (it asks for the token, so the token stays out of shell history):
    python3 -m study_alerts.get_chat_ids
"""

from __future__ import annotations

import getpass
import json

from .notify import call


def main() -> None:
    token = getpass.getpass("Bot token from @BotFather: ").strip()
    res = call(token, "getUpdates", {"allowed_updates": ["message"]})
    if not res.get("ok"):
        print("Telegram said:", res.get("description"))
        return
    people: dict[str, str] = {}
    for upd in res.get("result", []):
        chat = (upd.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            name = " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x)
            people[str(chat["id"])] = f"{name} @{chat.get('username') or '-'}"
    if not people:
        print("Nobody yet. Ask them to open the bot and press Start, then run this again.")
        return
    for cid, who in people.items():
        print(f"{cid}  {who}")
    example = {cid: "US,UK,CA" for cid in people}
    print("\nEach value lists the countries that person gets: any of US, UK, CA, comma-separated")
    print("(US:TX adds in-person studies in Texas). Save it with:")
    print("  gh secret set SUBSCRIBERS")
    print("and paste:\n" + json.dumps(example))


if __name__ == "__main__":
    main()
