import unittest
from datetime import datetime, timedelta, timezone

from hunter import letters, run, sources
from hunter.scoring import evaluate, parse_date, strip_html

PROFILE = {
    "name": "Test User", "email": "t@example.com", "keywords": ["react", "node.js"],
    "bonus_keywords": ["aws"], "exclude_keywords": ["intern"], "locations": ["remote"],
    "min_score": 20, "letter_min_score": 60, "max_age_days": 10, "keep_days": 10,
}
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def job(i, title, posted, summary="", url=None):
    return {"id": i, "source": "t", "title": title, "company": "Acme", "location": "Remote",
            "url": url or f"https://x.test/{i}", "posted": posted, "summary": summary}


class Scoring(unittest.TestCase):
    def test_strip_html(self):
        self.assertEqual(strip_html("<p>A &amp; <b>B</b></p>"), "A & B")

    def test_parse_date_formats(self):
        self.assertEqual(parse_date("2026-12-04T10:00:00Z").day, 4)
        self.assertEqual(parse_date("Fri, 04 Dec 2026 10:00:00 +0000").month, 12)
        self.assertEqual(parse_date(1796000000).tzinfo, timezone.utc)
        self.assertIsNone(parse_date("not a date"))

    def test_title_beats_body(self):
        a = evaluate(job("a", "React Developer", None), PROFILE)
        b = evaluate(job("b", "Developer", None, "we use react"), PROFILE)
        self.assertGreater(a["score"], b["score"])

    def test_exclude_and_irrelevant(self):
        self.assertFalse(evaluate(job("a", "React Intern", None), PROFILE)["relevant"])
        self.assertFalse(evaluate(job("b", "Interior Designer", None), PROFILE)["relevant"])

    def test_dotted_keyword_and_word_boundary(self):
        self.assertIn("node.js", evaluate(job("a", "Node.js Engineer", None), PROFILE)["matched"])
        self.assertEqual(evaluate(job("b", "Reactive Systems", None), PROFILE)["matched"], [])


class Feeds(unittest.TestCase):
    def test_rss_and_redirect_unwrap(self):
        xml = (b"<rss><channel><item><title>Acme: React Dev</title>"
               b"<link>https://www.google.com/url?q=x&amp;url=https%3A%2F%2Fjobs.test%2F1</link>"
               b"<pubDate>Fri, 04 Dec 2026 10:00:00 +0000</pubDate>"
               b"<description>&lt;p&gt;Build UI&lt;/p&gt;</description></item></channel></rss>")
        out = sources.parse_feed(xml, "We Work Remotely")
        self.assertEqual(out[0]["url"], "https://jobs.test/1")
        self.assertEqual(out[0]["company"], "Acme")
        self.assertEqual(out[0]["summary"], "Build UI")

    def test_atom(self):
        xml = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>React</title>'
               b'<link href="https://jobs.test/2"/><updated>2026-12-04T10:00:00Z</updated></entry></feed>')
        self.assertEqual(sources.parse_feed(xml, "Alert")[0]["url"], "https://jobs.test/2")

    def test_http_only_rejected(self):
        with self.assertRaises(ValueError):
            sources.http_get("http://insecure.test/feed")


class Pipeline(unittest.TestCase):
    def test_filters_age_dedupes_and_prunes(self):
        fresh = (NOW - timedelta(days=1)).isoformat()
        old = (NOW - timedelta(days=30)).isoformat()
        found = [job("1", "React Node.js AWS Developer", fresh, "remote"),
                 job("2", "React Developer", old),
                 job("3", "Accountant", fresh)]
        db = run.process(found, {}, {**PROFILE, "letter_min_score": 50}, NOW)
        self.assertEqual([j["id"] for j in db["jobs"]], ["1"])
        self.assertTrue(db["jobs"][0]["letter"])
        again = run.process(found, db, PROFILE, NOW + timedelta(days=11))
        self.assertEqual(again["jobs"], [])

    def test_letter_has_no_phone(self):
        self.assertNotIn("9000012345", letters.remove_phone_numbers("Call 9000012345 now"))
        clean = letters.remove_phone_numbers
        self.assertEqual(clean("Regards,\nTest\n+91 90000 12345\nt@example.com"),
                         "Regards,\nTest\nt@example.com")
        self.assertEqual(clean("Test | Phone: +91 90000 12345 | t@example.com"),
                         "Test | t@example.com")
        self.assertEqual(clean("Test, 9000012345, t@example.com"), "Test, t@example.com")
        self.assertEqual(clean("Hi,\n\nThanks"), "Hi,\n\nThanks")   # paragraph breaks stay

    def test_phone_filter_keeps_dates_and_numbers(self):
        for text in ("Interview on 2026-12-16 10:30", "Worked there 2019 - 2024",
                     "Posted 16/12/2026", "10+ years, budget 1500000"):
            self.assertEqual(letters.remove_phone_numbers(text), text)


class Settings(unittest.TestCase):
    def test_pitch(self):
        self.assertEqual(run.pitch({"pitch": "a React developer"}), "a React developer")
        self.assertEqual(run.pitch({"summary": "Full stack developer. Five years."}),
                         "a Full stack developer")
        self.assertEqual(run.pitch({"summary": "Engineer in Pune!"}), "an Engineer in Pune")
        self.assertEqual(run.pitch({"summary": "A tester."}), "A tester")
        self.assertEqual(run.pitch({}), "")

if __name__ == "__main__":
    unittest.main()
