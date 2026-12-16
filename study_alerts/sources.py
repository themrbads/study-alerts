"""Study sources. Each fetcher returns raw items; classify.py turns them into Study objects.

- User Interviews publishes its open studies as JSON at /api/project_listings (the data its
  public /studies page renders; robots.txt allows it). We read the newest pages and stop at
  the first page holding a listing we've already seen.
- Reddit blocks anonymous requests, so Reddit posts come from the Arctic Shift archive
  (arctic-shift.photon-reddit.com), which mirrors new posts within minutes. We pause between
  calls and retry, since it rate-limits and sometimes times out.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "study-alerts/0.1 (personal notifier; +https://github.com/themrbads/study-alerts)"
TIMEOUT = 30

UI_API = "https://www.userinterviews.com/api/project_listings"
ARCTIC_API = "https://arctic-shift.photon-reddit.com/api/posts/search"
SUBREDDITS = ("paidstudies", "PaidStudy", "SampleSize")


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def user_interviews(seen: set[str], max_pages: int) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        data = _get_json(f"{UI_API}?page%5Bnumber%5D={page}")
        rows = data.get("data") or []
        # meta.structuredData lists the same studies in the same order, with their posting time.
        for r, sd in zip(rows, (data.get("meta") or {}).get("structuredData") or []):
            r["_posted_at"] = sd.get("startDate")
        out.extend(rows)
        hit_seen = any(f"ui:{r['id']}" in seen for r in rows)
        has_more = (data.get("meta") or {}).get("pagination", {}).get("hasMore")
        if hit_seen or not has_more:
            break
        time.sleep(1)
    return out


def reddit_archive() -> list[dict]:
    """The latest 100 posts from each study subreddit, via Arctic Shift. run.py drops seen ones."""
    out: list[dict] = []
    for i, sub in enumerate(SUBREDDITS):
        if i:
            time.sleep(2)
        # A date filter makes busy subs time out, so take the latest 100; the seen list does the rest.
        qs = urllib.parse.urlencode({"subreddit": sub, "limit": 100, "sort": "desc"})
        data: dict = {}
        for attempt in range(3):
            try:
                data = _get_json(f"{ARCTIC_API}?{qs}")
            except urllib.error.HTTPError as exc:
                data = {"error": f"HTTP {exc.code}"}
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                data = {"error": str(exc)}
            if not data.get("error"):
                break
            time.sleep(5)
        if data.get("error"):
            print(f"[reddit:{sub}] failed: {data['error']}")
            continue
        rows = data.get("data") or []
        print(f"[reddit:{sub}] {len(rows)} posts")
        out.extend(rows)
    return out


def fetch_all(seen: set[str], max_pages: int = 5) -> list[dict]:
    """Returns [{'source': name, 'raw': item}]. A failing source is logged and skipped."""
    results: list[dict] = []
    try:
        rows = user_interviews(seen, max_pages=max_pages)
        print(f"[user_interviews] {len(rows)} listings")
        results.extend({"source": "user_interviews", "raw": r} for r in rows)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        print(f"[user_interviews] failed: {exc}")
    results.extend({"source": "reddit", "raw": r} for r in reddit_archive())
    return results
