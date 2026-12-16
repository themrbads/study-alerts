# study-alerts

A Telegram bot that sends paid research studies as soon as they're posted, for people in the US,
the UK and Canada. One Telegram account can get all three countries: each message starts with the
country it's for (e.g. "For: 🇬🇧 UK"), so it can be forwarded to the right person.

It runs on GitHub Actions every 10 minutes, so nothing needs to stay on. Each run:

1. Reads the newest studies from the sources below.
2. Keeps the ones that are paid, in English, and open to a subscriber's country.
3. Sends each new study once to the people it fits.
4. Remembers what it has seen in the Actions cache.

## Sources

| Source | How | Notes |
| --- | --- | --- |
| Public survey channels on Telegram (default `@Surveyofficial`) | Read through Heris's own Telegram account with Telethon, read-only | The main source. Posts like "NEW SURVEY USA $25 / CLICK HERE" that link straight to university and research-firm survey forms, mostly found through Facebook and Instagram recruitment ads. Promo posts (VPN, airdrops, paid groups) are skipped. |
| r/paidstudies, r/PaidStudy, r/SampleSize | Arctic Shift Reddit archive (`arctic-shift.photon-reddit.com`) | Only posts that link straight to a survey form (Qualtrics, REDCap, Alchemer, SurveyMonkey, Google Forms and similar). Panel sign-ups and referral links are dropped. |

User Interviews is switched off (mostly screeners for professionals); its fetcher stays in `sources.py`.
More Telegram channels: set the repo variable `TG_CHANNELS`, e.g. `gh variable set TG_CHANNELS --body "Surveyofficial,OtherChannel"`.
A newly added source starts quietly: its existing posts are recorded, not sent.

## Routing

Each subscriber has one or more regions: `US`, `UK`, `CA`, comma-separated (e.g. `US,UK,CA`).

- The study names one of the subscriber's countries, or says worldwide or international: sent, tagged with those countries.
- The study names no country: tagged US only, since these sources are mostly US.
- The study names only other countries (Singapore, Australia, and so on): not sent.
- An in-person User Interviews study is sent only to a subscriber whose region includes the matching state or province, e.g. `US:TX` or `CA:ON`.
- In-person Reddit posts are labeled "In person, check the location".

## Message format

Each study arrives like this (same order as the survey channels):

```
https://redcap.link/abc123              <- direct survey link (or the User Interviews apply page)

💵 $75 · 1-on-1 Interview · 30 minutes

🇺🇸 US Location

Study title
Mentions US.
First ~220 characters of the description…
Also: <second survey link, if the post has one>
Full post on r/paidstudies
```

## Setup

1. In Telegram, message @BotFather, send `/newbot`, and copy the token.
2. Each person opens the bot and presses **Start**.
3. In your own terminal, run `python3 -m study_alerts.get_chat_ids`. It asks for the token and lists everyone who pressed Start.
4. Save the two secrets. Each command prompts for the value, so paste it there:
   ```
   gh secret set TELEGRAM_BOT_TOKEN
   gh secret set SUBSCRIBERS      # e.g. {"111": "US,UK,CA"}, or one country each: {"111": "US", "222": "UK"}
   ```
5. Run it once by hand: `gh workflow run check.yml`.
   - The first run only records what's already posted, so nobody gets a flood of old studies.
   - It also sends each person a short welcome with sign-up links (Prolific, CloudResearch Connect, ResearchMatch and others).

### Telegram channel reader (one time, about 5 minutes)

1. Go to https://my.telegram.org, log in, open **API development tools**, create an app (any name), and note the `api_id` and `api_hash`.
2. In your own terminal, from this folder:
   ```
   uv run --with telethon python -m study_alerts.make_session
   ```
   It asks for the api_id, api_hash, your phone number and the code Telegram sends, then prints a session string.
   **That string is a login to your account**, so paste it only into the secret below.
3. Save the three secrets:
   ```
   gh secret set TG_API_ID
   gh secret set TG_API_HASH
   gh secret set TG_SESSION
   ```

The next run reads the channel quietly (records, doesn't send). To get the last day's posts right away:
`gh workflow run check.yml -f backfill_hours=24`.

To send studies that were already posted (the first run skips them), run a catch-up:
`gh workflow run check.yml -f backfill_hours=24`. It never re-sends a study that was already sent.

To add someone later, have them press Start, rerun step 3, and update `SUBSCRIBERS`.

## Local checks

```
python3 -m unittest -v tests.test_classify
python3 -m study_alerts.run --dry-run     # prints what a US,UK,CA subscriber would get, sends nothing
```

## Limits

- GitHub delays scheduled runs when it's busy, so a check may run 10 to 30 minutes apart instead of every 10.
- Each subscriber gets at most 20 studies per region per run.
- The same title within 3 days is sent once (User Interviews often posts one study as many cohorts).
- The bot only finds and forwards links. To get paid: one account per person, real details, honest answers.
