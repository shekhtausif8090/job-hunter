"""AI news from Google News RSS, tagged by company, country and story type."""
from __future__ import annotations

import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

from . import llm, sources
from .scoring import parse_date, strip_html

TYPES = {
    "Upcoming": r"upcoming|will launch|to launch|set to|expected to|coming soon|rumou?r|next week|roadmap",
    "Launch & update": r"launch|release|unveil|introduc|rolls? out|announces?|new model|update",
    "Funding & deals": r"fund|raises?|invest|acquir|acquisition|valuation|partnership|deal|ipo",
    "Policy & rules": r"regulat|law|policy|ban|act\b|copyright|lawsuit|government|safety rules",
    "Jobs & skills": r"jobs?|hiring|layoffs?|workforce|skills|talent|upskill",
    "Research": r"research|paper|study|benchmark|breakthrough|scientists?",
}


def feed_url(query: str, edition: str = "US") -> str:
    ed = edition.upper()
    q = urllib.parse.quote_plus(f"{query} when:7d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-{ed}&gl={ed}&ceid={ed}:en"


def _hit(text: str, term: str) -> bool:
    """Short all-caps codes (US, UK, EU) only count in capitals."""
    if term.isupper() and len(term) <= 3:
        return re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text) is not None
    return re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", text.lower()) is not None


def tag(title: str, cfg: dict) -> dict:
    def names(groups):
        return [g["name"] for g in groups
                if any(_hit(title, t) for t in [g["name"], *g.get("matches", [])])]
    story_type = next((n for n, rx in TYPES.items()
                       if re.search(rx, title, re.IGNORECASE)), "Other")
    return {"companies": names(cfg.get("companies", [])),
            "countries": names(cfg.get("countries", [])) or ["Global"],
            "type": story_type}


def parse(xml_bytes: bytes, cfg: dict) -> list[dict]:
    out = []
    for item in ET.fromstring(xml_bytes).iter("item"):
        title = strip_html(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        if not title or not link.startswith("https://"):
            continue
        publisher = strip_html(item.findtext("source") or "")
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        when = parse_date(item.findtext("pubDate"))
        out.append({"title": title, "url": link, "source": publisher,
                    "published": when.isoformat() if when else None, **tag(title, cfg)})
    return out


def queries(cfg: dict) -> list[tuple[str, str]]:
    qs = [(f"AI {c['name']}", c.get("edition", "US")) for c in cfg.get("countries", [])]
    qs += [(f"{c['name']} AI", "US") for c in cfg.get("companies", [])]
    return qs[: cfg.get("max_queries", 20)]


def fetch(cfg: dict) -> list[dict]:
    found = []
    for q, edition in queries(cfg):
        try:
            found.extend(parse(sources.http_get(feed_url(q, edition)), cfg))
        except Exception as err:  # noqa: BLE001
            print(f"[news] '{q}' skipped: {err}", file=sys.stderr)
    return found


def merge(old: list[dict], fresh: list[dict], now: datetime, keep_days: int = 7,
          cap: int = 300) -> list[dict]:
    seen, merged = set(), []
    for story in fresh + old:
        key = story["url"]
        if key in seen:
            continue
        seen.add(key)
        if story["published"] and now - datetime.fromisoformat(story["published"]) > timedelta(days=keep_days):
            continue
        merged.append(story)
    merged.sort(key=lambda s: s["published"] or "", reverse=True)
    return merged[:cap]


def briefing(profile: dict, stories: list[dict]) -> str:
    """Five-point summary built only from headlines; plain list if no LLM key."""
    top = stories[:25]
    if not top:
        return ""
    headlines = "\n".join(f"{i + 1}. {s['title']}" for i, s in enumerate(top))
    reply = llm.chat(profile, "Using ONLY these headlines, write a 5-point AI briefing, one "
                     f"short sentence each, then one 'Coming up' line.\n{headlines}", 0.3)
    return reply or "\n".join(f"- {s['title']}" for s in top[:5])


def update(profile: dict, old: dict, now: datetime) -> dict:
    cfg = profile.get("news", {})
    if not cfg.get("enabled", False):
        return old
    fresh = fetch(cfg)
    if not fresh:                       # feed unreachable: keep what we had
        return old
    stories = merge(old.get("stories", []), fresh, now)
    return {"updated": now.isoformat(), "stories": stories,
            "briefing": briefing(profile, stories)}
