"""One check: fetch new studies, send each to the subscribers it fits, remember what was seen.

Env:
  TELEGRAM_BOT_TOKEN  bot token from @BotFather
  SUBSCRIBERS         JSON {"<chat_id>": "US,UK,CA", ...}. Each value is one or more of
                      US, UK, CA (comma-separated); US:TX or CA:ON adds in-person studies there.
  STATE_PATH          default state/state.json

  python3 -m study_alerts.run             normal run (used by GitHub Actions)
  python3 -m study_alerts.run --dry-run   print what a US,UK,CA subscriber would get; sends and saves nothing
  python3 -m study_alerts.run --backfill-hours 24
                                          also send studies posted in the last 24h that were never sent
                                          (or set BACKFILL_HOURS; the workflow's manual trigger has it)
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
MAX_PER_REGION_PER_RUN = 20


PREFIX = {"user_interviews": "ui:", "reddit": "rd:", "telegram": "tg:"}


def raw_key(item: dict) -> str:
    return PREFIX[item["source"]] + str(item["raw"]["id"])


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
    ap.add_argument("--backfill-hours", type=float, default=float(os.environ.get("BACKFILL_HOURS") or 0))
    args = ap.parse_args()

    now = int(time.time())
    state_path = Path(os.environ.get("STATE_PATH", "state/state.json"))
    state = None if args.dry_run else load_state(state_path)
    bootstrap = state is None and not args.dry_run
    state = state or {"seen": {}, "titles": {}, "welcomed": []}
    state.setdefault("sent", {})

    if args.dry_run:
        token, subscribers = "", {"dry": "US,UK,CA"}
    else:
        token = os.environ.get("TELEGRAM_BOT_TOKEN") or ""
        subscribers = json.loads(os.environ.get("SUBSCRIBERS") or "{}")
        if not token or not subscribers:
            print("TELEGRAM_BOT_TOKEN or SUBSCRIBERS not set yet, nothing to do.")
            return 0

    regions = {c: [r.strip().upper() for r in v.split(",") if r.strip()] for c, v in subscribers.items()}

    # One-time welcome per person.
    for chat_id, regs in regions.items():
        if args.dry_run or chat_id in state["welcomed"]:
            continue
        if notify.send(token, chat_id, notify.welcome(regs)):
            state["welcomed"].append(chat_id)

    seen: dict[str, int] = state["seen"]
    # A backfill needs the already-seen listings too, so it reads all pages.
    items = sources.fetch_all(set() if args.backfill_hours else set(seen))
    new_items = [i for i in items if raw_key(i) not in seen]

    # A source never seen before (e.g. a channel just added) starts like a first run: its current
    # posts are recorded, not sent. A backfill can still send the recent ones.
    fresh = {p for p in PREFIX.values() if not any(k.startswith(p) for k in seen)}
    if not bootstrap and not args.dry_run and fresh:
        skipped = [i for i in new_items if raw_key(i)[:3] in fresh]
        if skipped:
            print(f"New source(s) {sorted(fresh)}: recorded {len(skipped)} existing posts without sending")
        new_items = [i for i in new_items if raw_key(i)[:3] not in fresh]
        for i in skipped:
            seen[raw_key(i)] = now

    studies = [s for s in (classify.parse(i) for i in new_items) if s]
    if args.dry_run:      # show what each channel post became, to tune the parser
        for i in new_items:
            if i["source"] != "telegram":
                continue
            r = i["raw"]
            first = (r["text"].strip().splitlines() or [""])[0][:70]
            hosts = sorted({u.split("/")[2] for u in r["urls"] if u.count("/") >= 2})
            kept = "KEPT" if classify.parse(i) else "skip"
            print(f"[tg {kept}] {time.strftime('%m-%d %H:%M', time.gmtime(r['date']))} | {first} | {','.join(hosts)}")
    for i in new_items:
        seen[raw_key(i)] = now
    print(f"{len(items)} fetched, {len(new_items)} new, {len(studies)} paid studies with direct links")

    if args.backfill_hours and not bootstrap:
        since = now - int(args.backfill_hours * 3600)
        old = [s for s in (classify.parse(i) for i in items if raw_key(i) in seen) if s]
        old = [s for s in old if s.posted and s.posted >= since and s.key not in state["sent"]]
        print(f"Backfill: {len(old)} studies from the last {args.backfill_hours:g}h not sent yet")
        backfill_keys = {s.key for s in old}
        studies = old + studies
    else:
        backfill_keys = set()

    if bootstrap:
        for s in studies:
            state["titles"][s.title_key] = now
        print("First run: marked everything as seen without sending.")
    else:
        try:
            _send_all(args, state, studies, regions, backfill_keys, token, now)
        finally:
            if not args.dry_run:      # keep what was sent even if a run dies halfway
                _prune_and_save(state_path, state, seen, now)
        return 0

    if not args.dry_run:
        _prune_and_save(state_path, state, seen, now)
    return 0


def _prune_and_save(state_path: Path, state: dict, seen: dict, now: int) -> None:
    state["seen"] = {k: t for k, t in seen.items() if now - t < SEEN_DAYS * 86400}
    state["titles"] = {k: t for k, t in state["titles"].items() if now - t < TITLE_DAYS * 86400}
    state["sent"] = {k: t for k, t in state["sent"].items() if now - t < SEEN_DAYS * 86400}
    save_state(state_path, state)


def _send_all(args, state: dict, studies: list, regions: dict, backfill_keys: set, token: str, now: int) -> None:
    titles: dict[str, int] = state["titles"]
    sent_count = {c: 0 for c in regions}
    cap = MAX_PER_REGION_PER_RUN * (5 if args.backfill_hours else 1)
    batch_titles: set[str] = set()
    # Oldest first so the chat reads in order.
    for s in sorted(studies, key=lambda s: s.posted or now):
        # Same study re-posted or split into cohorts: count it as handled so no backfill picks it up.
        # A backfill ignores titles recorded by the first run, which sent nothing.
        if s.title_key in batch_titles or (s.title_key in titles and s.key not in backfill_keys):
            state["sent"][s.key] = now
            continue
        batch_titles.add(s.title_key)
        titles[s.title_key] = now
        for chat_id, regs in regions.items():
            matched = [r for r in regs if classify.fits(s, r)]
            if not matched or sent_count[chat_id] >= cap * len(regs):
                continue
            text = notify.format_study(s, matched)
            if args.dry_run:
                print(f"\n--- for {','.join(matched)} ---\n{text}")
                sent_count[chat_id] += 1
            elif notify.send(token, chat_id, text):
                sent_count[chat_id] += 1
                state["sent"][s.key] = now
    print("sent:", {f"…{c[-4:]}": n for c, n in sent_count.items()})


if __name__ == "__main__":
    sys.exit(main())
