# study-alerts

A Telegram bot that sends paid research studies to a few people as soon as they're posted. Each
person only gets studies open to the country they live in (US, UK or Canada).

It runs on GitHub Actions every 10 minutes, so nothing needs to stay on. Each run:

1. Reads the newest studies from the sources below.
2. Keeps the ones that are paid, in English, and open to a subscriber's country.
3. Sends each new study once to the people it fits.
4. Remembers what it has seen in the Actions cache.

## Sources

| Source | How | Notes |
| --- | --- | --- |
| User Interviews | Public JSON behind userinterviews.com/studies (`/api/project_listings`) | Mostly US. Listings under $5 are skipped. |
| r/paidstudies, r/PaidStudy, r/SampleSize | Arctic Shift Reddit archive (`arctic-shift.photon-reddit.com`) | Reddit blocks anonymous requests, so the archive is used. r/SampleSize is mostly unpaid, so only posts with a pay amount get through. |

To add a source, write a fetcher in `study_alerts/sources.py` and a parser in `study_alerts/classify.py`.

## Routing

- The study names the person's country, or says worldwide or international: sent.
- The study names no country: sent to US subscribers only, since these sources are mostly US.
- The study names only other countries (Singapore, Australia, and so on): not sent.
- An in-person User Interviews study is sent only to a subscriber whose region includes the matching state or province, e.g. `US:TX` or `CA:ON`.
- In-person Reddit posts are labeled "In person, check the location".

## Setup

1. In Telegram, message @BotFather, send `/newbot`, and copy the token.
2. Each person opens the bot and presses **Start**.
3. In your own terminal, run `python3 -m study_alerts.get_chat_ids`. It asks for the token and lists everyone who pressed Start.
4. Save the two secrets. Each command prompts for the value, so paste it there:
   ```
   gh secret set TELEGRAM_BOT_TOKEN
   gh secret set SUBSCRIBERS      # e.g. {"111": "US", "222": "UK", "333": "CA"}
   ```
5. Run it once by hand: `gh workflow run check.yml`.
   - The first run only records what's already posted, so nobody gets a flood of old studies.
   - It also sends each person a short welcome with sign-up links (Prolific, CloudResearch Connect, ResearchMatch and others).

To add someone later, have them press Start, rerun step 3, and update `SUBSCRIBERS`.

## Local checks

```
python3 -m unittest -v tests.test_classify
python3 -m study_alerts.run --dry-run     # prints what US/UK/CA would get, sends nothing
```

## Limits

- GitHub delays scheduled runs when it's busy, so a check may run 10 to 30 minutes apart instead of every 10.
- Each person gets at most 20 studies per run.
- The same title within 3 days is sent once (User Interviews often posts one study as many cohorts).
- The bot only finds and forwards links. To get paid: one account per person, real details, honest answers.
