"""One check: fetch new studies, send each to the subscribers it fits, remember what was seen.

Env:
  TELEGRAM_BOT_TOKEN  bot token from @BotFather
  SUBSCRIBERS         JSON {"<chat_id>": "US" | "US:TX" | "UK" | "CA", ...}
  STATE_PATH          default state/state.json

  python3 -m study_alerts.run             normal run (used by GitHub Actions)
  python3 -m study_alerts.run --dry-run   print what would be sent to US/UK/CA, send nothing, save nothing
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import classify, notify, sources

SEEN_DAYS = 30
TITLE_DAYS = 3
MAX_PER_PERSON_PER_RUN = 20


def raw_key(item: dict) -> str:
    return ("ui:" if item["source"] == "user_interviews" else "rd:") + str(item["raw"]["id"])


def load_state(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, separators=(",", ":")))
    tmp.replace(path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    now = int(time.time())
    state_path = Path(os.environ.get("STATE_PATH", "state/state.json"))
    state = None if args.dry_run else load_state(state_path)
    bootstrap = state is None and not args.dry_run
    state = state or {"seen": {}, "titles": {}, "welcomed": []}

    if args.dry_run:
        token, subscribers = "", {"dry-US": "US", "dry-UK": "UK", "dry-CA": "CA"}
    else:
        token = os.environ.get("TELEGRAM_BOT_TOKEN") or ""
        subscribers = json.loads(os.environ.get("SUBSCRIBERS") or "{}")
        if not token or not subscribers:
            print("TELEGRAM_BOT_TOKEN or SUBSCRIBERS not set yet, nothing to do.")
            return 0

    # One-time welcome per person.
    for chat_id, region in subscribers.items():
        if args.dry_run or chat_id in state["welcomed"]:
            continue
        text = notify.WELCOME.get(region.split(":")[0].upper())
        if text and notify.send(token, chat_id, text):
            state["welcomed"].append(chat_id)

    seen: dict[str, int] = state["seen"]
    items = sources.fetch_all(set(seen))
    new_items = [i for i in items if raw_key(i) not in seen]

    studies = [s for s in (classify.parse(i) for i in new_items) if s]
    for i in new_items:
        seen[raw_key(i)] = now
    print(f"{len(items)} fetched, {len(new_items)} new, {len(studies)} paid English studies")

    if bootstrap:
        for s in studies:
            state["titles"][s.title_key] = now
        print("First run: marked everything as seen without sending.")
    else:
        titles: dict[str, int] = state["titles"]
        sent_count = {c: 0 for c in subscribers}
        # Oldest first so the chat reads in order. UI ids and reddit keys both sort fine within a source.
        for s in reversed(studies):
            if s.title_key in titles:      # same study re-posted or split into cohorts
                continue
            titles[s.title_key] = now
            for chat_id, region in subscribers.items():
                if not classify.fits(s, region) or sent_count[chat_id] >= MAX_PER_PERSON_PER_RUN:
                    continue
                text = notify.format_study(s, region)
                if args.dry_run:
                    print(f"\n--- to {region} ---\n{text}")
                    sent_count[chat_id] += 1
                elif notify.send(token, chat_id, text):
                    sent_count[chat_id] += 1
        print("sent:", {subscribers[c]: n for c, n in sent_count.items()})

    if args.dry_run:
        return 0
    state["seen"] = {k: t for k, t in seen.items() if now - t < SEEN_DAYS * 86400}
    state["titles"] = {k: t for k, t in state["titles"].items() if now - t < TITLE_DAYS * 86400}
    save_state(state_path, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
