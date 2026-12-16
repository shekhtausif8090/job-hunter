import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from hunter import digest, links, news, prep, run

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
CFG = {"companies": [{"name": "OpenAI", "matches": ["ChatGPT"]},
                     {"name": "Google", "matches": ["Gemini"]}],
       "countries": [{"name": "USA", "matches": ["US"]}, {"name": "India", "matches": []}]}


def job(i="1", company="Acme", url="https://x.test/1", first_seen=None):
    return {"id": i, "title": "React Dev", "company": company, "url": url, "posted": None,
            "summary": "", "matched": ["react"], "score": 70,
            "first_seen": first_seen or NOW.isoformat()}


class News(unittest.TestCase):
    def test_tagging(self):
        t = news.tag("OpenAI to launch new ChatGPT model in India", CFG)
        self.assertEqual(t["companies"], ["OpenAI"])
        self.assertEqual(t["countries"], ["India"])
        self.assertEqual(t["type"], "Upcoming")

    def test_short_code_needs_capitals(self):
        self.assertEqual(news.tag("Tell us about it", CFG)["countries"], ["Global"])
        self.assertEqual(news.tag("US plans AI rules", CFG)["countries"], ["USA"])

    def test_parse_and_merge(self):
        xml = (b"<rss><channel><item><title>Gemini update lands - The Verge</title>"
               b"<link>https://news.test/a</link><pubDate>Tue, 15 Dec 2026 09:00:00 GMT</pubDate>"
               b"<source>The Verge</source></item></channel></rss>")
        fresh = news.parse(xml, CFG)
        self.assertEqual(fresh[0]["title"], "Gemini update lands")
        self.assertEqual(fresh[0]["companies"], ["Google"])
        old = [{"title": "old", "url": "https://news.test/b",
                "published": (NOW - timedelta(days=9)).isoformat()}]
        merged = news.merge(old, fresh + fresh, NOW)
        self.assertEqual([s["url"] for s in merged], ["https://news.test/a"])

    def test_types_match_whole_words(self):
        self.assertEqual(news.tag("Banks weigh AI impact on lending", CFG)["type"], "Other")
        self.assertEqual(news.tag("Car dealers try chatbots", CFG)["type"], "Other")
        self.assertEqual(news.tag("India plans ban on deepfakes", CFG)["type"], "Policy & rules")
        self.assertEqual(news.tag("EU AI Act takes effect", CFG)["type"], "Policy & rules")
        self.assertEqual(news.tag("Google launches Gemini 3", CFG)["type"], "Launch & update")
        self.assertEqual(news.tag("Startup raised $5M in funding", CFG)["type"], "Funding & deals")

    def test_same_headline_merged_with_tags(self):
        a = {"title": "OpenAI signs deal with Reliance", "url": "https://news.test/1",
             "published": NOW.isoformat(), "companies": ["OpenAI"], "countries": ["Global"]}
        b = {**a, "url": "https://news.test/2", "companies": [], "countries": ["India"]}
        merged = news.merge([], [a, b], NOW)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["companies"], ["OpenAI"])
        self.assertEqual(merged[0]["countries"], ["India"])

    def test_searched_name_is_tagged(self):
        xml = (b"<rss><channel><item><title>New model beats benchmarks</title>"
               b"<link>https://news.test/a</link></item></channel></rss>")
        cfg = {"companies": [{"name": "Anthropic"}], "countries": [{"name": "India", "edition": "IN"}]}
        with mock.patch.object(news.sources, "http_get", return_value=xml):
            found = news.fetch(cfg)
        self.assertEqual(found[0]["countries"], ["India"])     # from the "AI India" search
        self.assertEqual(found[1]["companies"], ["Anthropic"])  # from the company search
        self.assertEqual(len(news.merge([], found, NOW)), 1)

    def test_http_feed_urls_are_https(self):
        self.assertTrue(news.feed_url("AI India", "in").startswith("https://"))

    def test_unreachable_keeps_old(self):
        old = {"stories": [1]}
        with mock.patch.object(news, "fetch", return_value=[]):
            self.assertIs(news.update({"news": {"enabled": True}}, old, NOW), old)


class Prep(unittest.TestCase):
    def test_sheet_for_url_and_company(self):
        jobs = [job("1", "Acme Labs", "https://x.test/1"), job("2", "Beta", "https://x.test/2")]
        profile = {"interview_prep": ["https://x.test/2", "acme"], "summary": "S"}
        sheets = prep.update(profile, jobs, {}, NOW)
        self.assertEqual(set(sheets), {"1", "2"})
        self.assertIn("INTERVIEW PREP", sheets["1"]["text"])
        self.assertEqual(prep.update(profile, jobs, sheets, NOW), sheets)  # no rewrite

    def test_pinned_job_survives_expiry(self):
        old = job("1", "Acme", first_seen=(NOW - timedelta(days=30)).isoformat())
        db = run.process([], {"jobs": [old]}, {"interview_prep": ["acme"], "keep_days": 10}, NOW)
        self.assertEqual(len(db["jobs"]), 1)
        db = run.process([], {"jobs": [old]}, {"keep_days": 10}, NOW)
        self.assertEqual(db["jobs"], [])


class Digest(unittest.TestCase):
    def test_message_top_n(self):
        jobs = [dict(job(str(i)), score=i) for i in range(10)]
        msg = digest.build_message(jobs, 3)
        self.assertIn("top 3", msg)
        self.assertEqual(msg.count("https://x.test/1"), 3)

    def test_gating(self):
        profile = {"digest": {"daily_hour_utc": 14}}
        with mock.patch.object(digest, "send", return_value=True) as send:
            self.assertFalse(digest.notify(profile, [job()], 10))
            self.assertTrue(digest.notify(profile, [job()], 14))
            self.assertFalse(digest.notify(profile, [], 14))
            self.assertTrue(digest.notify({"digest": {"every_run": True}}, [job()], 3))
            self.assertEqual(send.call_count, 2)

    def test_no_secrets_no_send(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertFalse(digest.send("hi"))


class Links(unittest.TestCase):
    def test_links_are_encoded(self):
        out = links.build({"linkedin_searches": [{"keywords": "C++ dev", "location": "New York"}, {}]})
        self.assertEqual(len(out), 1)
        self.assertIn("keywords=C%2B%2B+dev", out[0]["jobs"])
        self.assertTrue(out[0]["posts"].startswith("https://www.google.com/search"))


if __name__ == "__main__":
    unittest.main()
