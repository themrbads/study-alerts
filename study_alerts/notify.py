"""Telegram delivery."""

from __future__ import annotations

import html
import json
import time
import urllib.error
import urllib.request

from .classify import Study, eligibility_line

API = "https://api.telegram.org/bot{token}/{method}"

WELCOME = {
    "US": (
        "Hi! This bot sends paid research studies for people in the US as soon as they're posted.\n\n"
        "For a steady flow, also sign up directly on:\n"
        "• Prolific: https://www.prolific.com/participants\n"
        "• CloudResearch Connect: https://connect.cloudresearch.com\n"
        "• ResearchMatch (US health studies): https://www.researchmatch.org\n"
        "• User Interviews: https://www.userinterviews.com\n"
        "• Respondent: https://www.respondent.io\n\n"
        "To actually get paid: use one account, your real details and honest answers. "
        "Researchers check and won't pay duplicate or made-up entries."
    ),
    "UK": (
        "Hi! This bot sends paid research studies open to people in the UK as soon as they're posted.\n\n"
        "Prolific is the best one for the UK, sign up there too: https://www.prolific.com/participants\n"
        "Also: User Interviews https://www.userinterviews.com and Respondent https://www.respondent.io\n\n"
        "To actually get paid: use one account, your real details and honest answers. "
        "Researchers check and won't pay duplicate or made-up entries."
    ),
    "CA": (
        "Hi! This bot sends paid research studies open to people in Canada as soon as they're posted.\n\n"
        "Also sign up directly on Prolific https://www.prolific.com/participants, "
        "CloudResearch Connect https://connect.cloudresearch.com, User Interviews https://www.userinterviews.com "
        "and Respondent https://www.respondent.io\n\n"
        "To actually get paid: use one account, your real details and honest answers. "
        "Researchers check and won't pay duplicate or made-up entries."
    ),
}


def call(token: str, method: str, payload: dict) -> dict:
    req = urllib.request.Request(
        API.format(token=token, method=method),
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        if exc.code == 429:
            retry = json.loads(body).get("parameters", {}).get("retry_after", 5)
            time.sleep(min(int(retry), 30))
            return call(token, method, payload)
        return {"ok": False, "error_code": exc.code, "description": body[:200]}


def format_study(study: Study, region: str) -> str:
    e = html.escape
    head = " · ".join(x for x in (e(study.pay_text), e(study.kind), e(study.duration)) if x)
    lines = [f"💵 <b>{head}</b>", f"<b>{e(study.title)}</b>", e(eligibility_line(study, region))]
    if study.snippet:
        lines.append(f"<i>{e(study.snippet)}</i>")
    if study.deadline:
        lines.append(f"Apply by {e(study.deadline[:10])}")
    lines.append(f'<a href="{e(study.url, quote=True)}">Open on {e(study.source)}</a>')
    if study.extra_link:
        lines.append(f'<a href="{e(study.extra_link, quote=True)}">Study link</a>')
    return "\n".join(lines)


def send(token: str, chat_id: str, text: str) -> bool:
    res = call(token, "sendMessage", {
        "chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
    })
    if not res.get("ok"):
        print(f"[telegram] send to …{str(chat_id)[-4:]} failed: {res.get('error_code')} {res.get('description')}")
        return False
    time.sleep(0.2)
    return True
