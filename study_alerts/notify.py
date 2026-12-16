"""Telegram delivery."""

from __future__ import annotations

import html
import json
import time
import urllib.error
import urllib.request

from .classify import Study, eligibility_line

API = "https://api.telegram.org/bot{token}/{method}"

FLAGS = {"US": "🇺🇸 US", "UK": "🇬🇧 UK", "CA": "🇨🇦 Canada"}

SIGNUPS = {
    "US": ["Prolific https://www.prolific.com/participants",
           "CloudResearch Connect https://connect.cloudresearch.com",
           "ResearchMatch (US health studies) https://www.researchmatch.org"],
    "UK": ["Prolific https://www.prolific.com/participants"],
    "CA": ["Prolific https://www.prolific.com/participants",
           "CloudResearch Connect https://connect.cloudresearch.com"],
}
ALWAYS = ["User Interviews https://www.userinterviews.com", "Respondent https://www.respondent.io"]


def welcome(regions: list[str]) -> str:
    countries = [r.split(":")[0] for r in regions]
    names = " / ".join(FLAGS.get(c, c) for c in countries)
    links: list[str] = []
    for c in countries:
        links += [x for x in SIGNUPS.get(c, []) if x not in links]
    links += ALWAYS
    tag_note = (
        "\n\nEach study starts with the country it's for, so you can forward it to the right person."
        if len(countries) > 1 else ""
    )
    return (
        f"Hi! This bot sends paid research studies for {names} as soon as they're posted.{tag_note}\n\n"
        "For a steady flow, also sign up directly on:\n" + "\n".join(f"• {x}" for x in links) +
        "\n\nTo actually get paid: one account per person, real details and honest answers. "
        "Researchers check and won't pay duplicate or made-up entries."
    )


def call(token: str, method: str, payload: dict, attempts: int = 3) -> dict:
    """Telegram Bot API call. Never raises: network errors are retried, then returned as ok=False."""
    req = urllib.request.Request(
        API.format(token=token, method=method),
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    last = ""
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode(errors="replace")
            if exc.code == 429:
                try:
                    retry = int(json.loads(body).get("parameters", {}).get("retry_after", 5))
                except ValueError:
                    retry = 5
                time.sleep(min(retry, 30))
                last = "rate limited"
                continue
            return {"ok": False, "error_code": exc.code, "description": body[:200]}
        except (urllib.error.URLError, ConnectionError, TimeoutError, ValueError) as exc:
            last = str(exc)
            time.sleep(2 * (attempt + 1))
    return {"ok": False, "error_code": None, "description": f"gave up after {attempts} tries: {last}"}


def format_study(study: Study, regions: list[str]) -> str:
    """Channel-style: the survey link on top, then pay, then location, then the details.

    regions: the subscriber's regions this study fits, e.g. ["US", "CA"].
    """
    e = html.escape
    link = lambda url: f'<a href="{e(url, quote=True)}">{e(url)}</a>'  # noqa: E731

    if study.source == "User Interviews":
        main, more = study.url, []
    elif study.links:
        main, more = study.links[0], study.links[1:]
    else:
        main, more = study.url, []   # no outside link: the Reddit post itself

    where = " / ".join(FLAGS.get(r.split(":")[0], r) for r in regions)
    pay = " · ".join(x for x in (e(study.pay_text), e(study.kind), e(study.duration)) if x)
    blocks = [link(main), f"💵 <b>{pay}</b>", f"<b>{e(where)} Location</b>"]

    details = [f"<b>{e(study.title)}</b>", e(eligibility_line(study))]
    if study.snippet:
        details.append(f"<i>{e(study.snippet)}</i>")
    if study.deadline:
        details.append(f"Apply by {e(study.deadline[:10])}")
    for url in more:
        details.append(f"Also: {link(url)}")
    if study.source != "User Interviews" and main != study.url:
        details.append(f'<a href="{e(study.url, quote=True)}">Full post on {e(study.source)}</a>')
    blocks.append("\n".join(details))
    return "\n\n".join(blocks)


def send(token: str, chat_id: str, text: str) -> bool:
    res = call(token, "sendMessage", {
        "chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
    })
    if not res.get("ok"):
        print(f"[telegram] send to …{str(chat_id)[-4:]} failed: {res.get('error_code')} {res.get('description')}")
        return False
    time.sleep(1)  # Telegram allows about one message a second per chat
    return True
