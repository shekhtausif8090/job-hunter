"""Fetchers for public job feeds. Every fetcher returns a list of job dicts.

Only openly published APIs and RSS/Atom feeds are used. Nothing here logs in
to a site, scrapes protected pages, or applies to a job on your behalf.
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .scoring import parse_date, strip_html

USER_AGENT = "job-hunter/1.0 (personal job feed reader)"
TIMEOUT = 25
MAX_BYTES = 5_000_000


def http_get(url: str) -> bytes:
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError(f"only https URLs are allowed: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
        return resp.read(MAX_BYTES)


def make_id(source: str, url: str) -> str:
    return hashlib.sha1(f"{source}|{url}".encode()).hexdigest()[:16]


def _job(source, title, company, location, url, posted, summary) -> dict:
    when = parse_date(posted)
    return {
        "id": make_id(source, url),
        "source": source,
        "title": strip_html(title),
        "company": strip_html(company),
        "location": strip_html(location),
        "url": url,
        "posted": when.isoformat() if when else None,
        "summary": strip_html(summary)[:1500],
    }


def remotive(categories: list[str]) -> list[dict]:
    jobs = []
    for cat in categories:
        query = urllib.parse.urlencode({"category": cat, "limit": 100})
        data = json.loads(http_get(f"https://remotive.com/api/remote-jobs?{query}"))
        for j in data.get("jobs", []):
            jobs.append(_job("Remotive", j.get("title", ""), j.get("company_name", ""),
                             j.get("candidate_required_location", "Remote"),
                             j.get("url", ""), j.get("publication_date"),
                             j.get("description", "")))
    return jobs


def remoteok(_enabled=True) -> list[dict]:
    data = json.loads(http_get("https://remoteok.com/api"))
    jobs = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue  # first element is a notice, not a job
        text = f"{j.get('description', '')} {' '.join(j.get('tags', []))}"
        jobs.append(_job("RemoteOK", j["position"], j.get("company", ""),
                         j.get("location") or "Remote", j.get("url", ""),
                         j.get("date"), text))
    return jobs


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(node, name: str) -> str:
    for child in node:
        if _local(child.tag) == name:
            return (child.text or "").strip()
    return ""


def unwrap_redirect(link: str) -> str:
    """Google Alerts wraps targets as google.com/url?...&url=<real link>."""
    parsed = urllib.parse.urlparse(link)
    if parsed.netloc.endswith("google.com") and parsed.path == "/url":
        real = urllib.parse.parse_qs(parsed.query).get("url")
        if real:
            return real[0]
    return link


def parse_feed(xml_bytes: bytes, source: str) -> list[dict]:
    """Parse RSS 2.0 or Atom into job dicts."""
    root = ET.fromstring(xml_bytes)
    jobs = []
    for node in root.iter():
        kind = _local(node.tag)
        if kind not in ("item", "entry"):
            continue
        title = _child_text(node, "title")
        link = _child_text(node, "link")
        if not link:  # Atom stores the target in an href attribute
            for child in node:
                if _local(child.tag) == "link" and child.get("href"):
                    link = child.get("href")
                    break
        link = unwrap_redirect(link)
        if not title or not link.startswith("http"):
            continue
        company = ""
        if ": " in title and source.lower().startswith("we work remotely"):
            company, title = title.split(": ", 1)
        posted = (_child_text(node, "pubDate") or _child_text(node, "published")
                  or _child_text(node, "updated"))
        body = _child_text(node, "description") or _child_text(node, "summary") \
            or _child_text(node, "content")
        jobs.append(_job(source, title, company, "", link, posted, body))
    return jobs


def rss(feeds: list[dict]) -> list[dict]:
    jobs = []
    for feed in feeds:
        jobs.extend(parse_feed(http_get(feed["url"]), feed.get("name", "Feed")))
    return jobs


def collect(config: dict) -> list[dict]:
    """Run every configured source; one failing source never stops the rest."""
    plan = [
        ("remotive", lambda: remotive(config["remotive"]) if config.get("remotive") else []),
        ("remoteok", lambda: remoteok() if config.get("remoteok") else []),
        ("feeds", lambda: rss(config.get("feeds", []))),
    ]
    found = []
    for name, run in plan:
        try:
            batch = run()
            print(f"[{name}] {len(batch)} listings", file=sys.stderr)
            found.extend(batch)
        except Exception as err:  # noqa: BLE001 - report and keep going
            print(f"[{name}] skipped: {err}", file=sys.stderr)
    return found
