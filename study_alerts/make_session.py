"""Log in to Telegram once and print a session string for the TG_SESSION secret.

Run it in your own terminal (it asks for your phone number and the login code Telegram sends):
    python3 -m study_alerts.make_session

The printed string is a login for your account. Treat it like a password: paste it straight into
`gh secret set TG_SESSION` and don't share it anywhere else.
"""

from __future__ import annotations

import getpass


def main() -> None:
    try:
        from telethon.sessions import StringSession
        from telethon.sync import TelegramClient
    except ImportError:
        print("Install telethon first:  pip install --user telethon")
        return
    api_id = int(input("api_id (from my.telegram.org): ").strip())
    api_hash = getpass.getpass("api_hash: ").strip()
    with TelegramClient(StringSession(), api_id, api_hash) as client:
        me = client.get_me()
        session = client.session.save()
    print(f"\nLogged in as {me.first_name}. Your session string (keep it secret):\n")
    print(session)
    print("\nNext:  gh secret set TG_SESSION   (paste the string above)")
    print("       gh secret set TG_API_ID      (the number)")
    print("       gh secret set TG_API_HASH")


if __name__ == "__main__":
    main()
