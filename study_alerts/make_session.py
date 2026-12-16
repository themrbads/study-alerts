"""Log in to Telegram once and print a session string for the TG_SESSION secret.

Run it in your own terminal (it asks for your phone number and the login code Telegram sends):
    python3 -m study_alerts.make_session

The printed string is a login for your account. Treat it like a password: paste it straight into
`gh secret set TG_SESSION` and don't share it anywhere else.
"""

from __future__ import annotations

import getpass
import re


def main() -> None:
    try:
        from telethon.sessions import StringSession
        from telethon.sync import TelegramClient
    except ImportError:
        print("Install telethon first:  pip install --user telethon")
        return
    api_id = int(input("api_id (from my.telegram.org): ").strip())
    api_hash = getpass.getpass("api_hash: ").strip()
    while True:
        phone = input("YOUR phone number with country code, e.g. +2348012345678 (not the bot token): ").strip()
        if ":" in phone:
            print("That looks like a bot token. Bots can't read channels; enter your own phone number.")
        elif re.fullmatch(r"\+\d{7,15}", phone.replace(" ", "")):
            phone = phone.replace(" ", "")
            break
        else:
            print("Use the format +<country code><number>, e.g. +2348012345678.")
    client = TelegramClient(StringSession(), api_id, api_hash)
    client.start(phone=lambda: phone)   # asks for the login code (and 2FA password if you have one)
    me = client.get_me()
    if getattr(me, "bot", False):
        print("Logged in as a bot, which can't read channels. Run this again with your phone number.")
        client.log_out()
        return
    session = client.session.save()
    client.disconnect()
    print(f"\nLogged in as {me.first_name}. Your session string (keep it secret):\n")
    print(session)
    print("\nNext:  gh secret set TG_SESSION   (paste the string above)")
    print("       gh secret set TG_API_ID      (the number)")
    print("       gh secret set TG_API_HASH")


if __name__ == "__main__":
    main()
