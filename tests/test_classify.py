"""Classifier tests built from real titles seen on User Interviews, r/paidstudies and r/SampleSize."""

import unittest

from study_alerts import classify as c


SURVEY = "https://tulane.co1.qualtrics.com/jfe/form/SV_test123"


def reddit(title, body=None, **kw):
    """A Reddit post; by default its body links straight to a Qualtrics survey."""
    body = f"Take the survey: {SURVEY}" if body is None else body
    raw = {"id": "x1", "title": title, "selftext": body, "subreddit": "paidstudies",
           "permalink": "/r/paidstudies/comments/x1/t/", "is_self": True}
    raw.update(kw)
    return c.from_reddit(raw)


def ui(title, desc="", pay=50.0, location=None, **attrs):
    a = {"publicTitle": title, "publicDescription": desc, "participantCompensationAmount": pay,
         "compensationCurrency": "USD", "accessCode": "ABC", "locationShortString": location,
         "studyTypeName": "Unmoderated Task", "estimatedTime": "30 minutes"}
    a.update(attrs)
    return c.from_user_interviews({"id": 1, "attributes": a})


class Countries(unittest.TestCase):
    def test_pronoun_us_is_not_the_country(self):
        self.assertEqual(c.detect_countries("Help us understand how you shop"), set())

    def test_abbreviations(self):
        self.assertEqual(c.detect_countries("Dessert Purchasing Preferences (Adults 18+, USA)"), {"US"})
        self.assertEqual(c.detect_countries("UK Employees Who Work In Small Businesses"), {"UK"})
        self.assertEqual(c.detect_countries("Network & Security Pros - US/Europe"), {"US", "UK"})

    def test_other_country(self):
        self.assertIn("OTHER", c.detect_countries("AI Companion Study (Singapore residents aged over 21)"))

    def test_location_region(self):
        self.assertEqual(c.location_region("Irvine, CA"), ("US", "CA"))
        self.assertEqual(c.location_region("Toronto, ON"), ("CA", "ON"))
        self.assertEqual(c.location_region("multiple locations"), (None, None))


class Pay(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(c.pay_from_text("UK Employees - Earn £60"), "£60")
        self.assertEqual(c.pay_from_text("U.S. Adults Wanted – $75 for a 15-Minute Remote Study"), "$75")

    def test_raffle_only_is_not_paid(self):
        self.assertIsNone(c.pay_from_text("Complete the survey for a chance to win a $50 Amazon gift card"))

    def test_raffle_plus_guaranteed_is_paid(self):
        self.assertEqual(c.pay_from_text("Each participant gets $10, plus a raffle for $100"), "$10")

    def test_unpaid(self):
        self.assertIsNone(c.pay_from_text("Views on US Foreign Aid (US, 18+), 5 minute survey"))


class Routing(unittest.TestCase):
    def test_us_reddit_post(self):
        s = reddit("U.S. Adults of East Asian Heritage Wanted – $75 for a 15-Minute Remote Study")
        self.assertTrue(c.fits(s, "US"))
        self.assertFalse(c.fits(s, "UK"))
        self.assertFalse(c.fits(s, "CA"))

    def test_uk_post(self):
        s = reddit("UK Employees Who Work In Small Businesses - Earn £60")
        self.assertEqual([r for r in ("US", "UK", "CA") if c.fits(s, r)], ["UK"])

    def test_multi_country(self):
        s = reddit("Adults 18 to 64 in the US, Canada, Australia or UK who make work presentations - $40")
        self.assertTrue(all(c.fits(s, r) for r in ("US", "UK", "CA")))

    def test_singapore_only_goes_nowhere(self):
        s = reddit("AI Companion Study -- SGD $80, four weeks, (Singapore residents aged over 21)")
        self.assertFalse(any(c.fits(s, r) for r in ("US", "UK", "CA")))

    def test_unstated_goes_to_us_only(self):
        s = ui("Compare three websites", "Share your thoughts on the websites you use for shopping.")
        self.assertTrue(c.fits(s, "US"))
        self.assertFalse(c.fits(s, "UK"))

    def test_in_person_needs_matching_state(self):
        s = ui("In-Person Parent Discussion Study (Dallas)", "We are looking for parents in Dallas.",
               location="Irving, TX")
        self.assertFalse(c.fits(s, "US"))
        self.assertTrue(c.fits(s, "US:TX"))
        self.assertFalse(c.fits(s, "US:CA"))

    def test_canadian_in_person(self):
        s = ui("Ontario residents: try an insurance quote", "For people who live in Ontario.",
               location="Toronto, ON")
        self.assertFalse(c.fits(s, "CA"))       # in person, and no province set
        self.assertTrue(c.fits(s, "CA:ON"))


class Links(unittest.TestCase):
    def test_only_direct_survey_links_kept(self):
        s = reddit("$165 Online Focus Group (US)",
                   "Sign up here: [form](https://forms.gle/abc\\_def). Panel: https://www.thethoughtpanel.com/r/x "
                   "Also https://umich.qualtrics.com/jfe/form/SV_abc and https://www.reddit.com/r/x")
        self.assertEqual(s.links, ["https://forms.gle/abc_def", "https://umich.qualtrics.com/jfe/form/SV_abc"])

    def test_panel_only_post_dropped(self):
        self.assertIsNone(reddit("Ages 18 to 35 who shop at malls - US Only! $75",
                                 "Sign up: https://www.thethoughtpanel.com/r/brittany/K6zF21MF"))
        self.assertIsNone(reddit("Narcolepsy study - US Only! Earn $180",
                                 "https://share.realpatients.com/narcolepsy/?ref=abc"))

    def test_message_puts_link_first(self):
        from study_alerts.notify import format_study
        s = reddit("U.S. adults wanted - $75", "Apply: https://redcap.link/abc")
        text = format_study(s, ["US"])
        self.assertTrue(text.startswith('<a href="https://redcap.link/abc">'), text)
        self.assertIn("🇺🇸 US Location", text)


def tg(text, urls):
    return c.from_telegram({"id": "Surveyofficial:1", "channel": "Surveyofficial", "text": text,
                            "urls": urls, "date": 1765900000})


class TelegramPosts(unittest.TestCase):
    GUIDE = "https://telegra.ph/Survey-guide-01-01"
    GROUP = "https://t.me/+abcdef"

    def test_channel_survey_post(self):
        s = tg("NEW SURVEY USA $25\nCLICK HERE\nRead this survey guide before taking any survey/study\n"
               "Click here to join private group for non raffle, sure paying surveys",
               ["https://memphis.co1.qualtrics.com/jfe/form/SV_7Ql", self.GUIDE, self.GROUP])
        self.assertEqual(s.url, "https://memphis.co1.qualtrics.com/jfe/form/SV_7Ql")
        self.assertEqual(s.pay_text, "$25")
        self.assertEqual(s.countries, {"US"})
        self.assertEqual(s.snippet, "")          # only promo lines, so nothing kept
        self.assertTrue(c.fits(s, "US") and not c.fits(s, "UK"))

    def test_uk_and_canada(self):
        self.assertEqual(tg("NEW STUDY UK £40", ["https://survey.alchemer.eu/s3/x"]).countries, {"UK"})
        self.assertEqual(tg("NEW SURVEY CANADA $25", ["https://brock.ca1.qualtrics.com/jfe/form/SV_9"]).countries, {"CA"})

    def test_promo_posts_dropped(self):
        self.assertIsNone(tg("PROTON VPN 1 MONTH SUBSCRIPTION AVAILABLE $4", [self.GROUP]))
        self.assertIsNone(tg("NEW SURVEY USA $5 CLICK HERE", [self.GUIDE, self.GROUP]))   # no survey link
        self.assertIsNone(tg("Happy weekend guys", ["https://x.example.com"]))
        self.assertIsNone(tg("NEW SURVEY USA $50", ["https://eagleloans.netlify.app/apply", self.GROUP]))
        self.assertIsNone(tg("#AD NEW SURVEY USA $20", ["https://giftcardshop.app/x"]))


class Filters(unittest.TestCase):
    def test_low_pay_ui_dropped(self):
        self.assertIsNone(ui("Looking for people who want to share feedback on a product!", pay=1.0))

    def test_non_english_dropped(self):
        self.assertIsNone(ui("Krótka ankieta o Twoich zakupach online (10 minut)",
                             "Szukamy osób, które robią zakupy online."))

    def test_removed_reddit_dropped(self):
        self.assertIsNone(reddit("$50 study for you", removed_by_category="moderator"))

    def test_ui_pay_text(self):
        self.assertEqual(ui("Share your shopping habits with us", pay=155.0).pay_text, "$155")



class Sending(unittest.TestCase):
    def test_send_path(self):
        from study_alerts import notify
        calls = []
        orig_call, orig_sleep = notify.call, notify.time.sleep
        notify.call = lambda token, method, payload: calls.append((method, payload)) or {"ok": True}
        notify.time.sleep = lambda s: None
        try:
            s = reddit("U.S. adults wanted - $75", "Apply: https://redcap.link/abc")
            self.assertTrue(notify.send("t", "1", notify.format_study(s, ["US"])))
            self.assertTrue(notify.send("t", "1", notify.welcome(["US", "UK", "CA"])))
        finally:
            notify.call, notify.time.sleep = orig_call, orig_sleep
        self.assertEqual([m for m, _ in calls], ["sendMessage", "sendMessage"])
        self.assertEqual(calls[0][1]["parse_mode"], "HTML")


if __name__ == "__main__":
    unittest.main()
