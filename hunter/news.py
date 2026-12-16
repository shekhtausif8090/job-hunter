"""AI news from Google News RSS, tagged by company, country and story type."""
from __future__ import annotations

import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

from . import llm, sources
from .scoring import parse_date, strip_html

# Whole words only (\b on both sides), so "ban" never matches "bank" and "act" never
# matches "impact". Stems that should take endings say so explicitly with \w*.
TYPES = {
    "Upcoming": r"\b(?:upcoming|will launch|to launch|set to|expected to|coming soon|"
                r"rumou?rs?|rumou?red|next week|next month|roadmap)\b",
    "Launch & update": r"\b(?:launch\w*|releas\w*|unveil\w*|introduc\w*|rolls? out|rolled out|"
                       r"announc\w*|new model|updates?|updated)\b",
    "Funding & deals": r"\b(?:funding|funds?|funded|raises?|raised|invest\w*|acquir\w*|acquisitions?|"
                       r"valuation|partnerships?|deals?|ipo)\b",
    "Policy & rules": r"\b(?:regulat\w*|laws?|policy|policies|bans?|banned|act|copyright|"
                      r"lawsuits?|government|safety rules)\b",
    "Jobs & skills": r"\b(?:jobs?|hiring|layoffs?|workforce|skills|talent|upskill\w*)\b",
    "Research": r"\b(?:research\w*|papers?|study|studies|benchmarks?|breakthroughs?|scientists?)\b",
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


def queries(cfg: dict) -> list[tuple[str, str, str, str]]:
    """(query, edition, "countries" | "companies", name searched for)."""
    qs = [(f"AI {c['name']}", c.get("edition", "US"), "countries", c["name"])
          for c in cfg.get("countries", [])]
    qs += [(f'"{c["name"]}" AI', "US", "companies", c["name"]) for c in cfg.get("companies", [])]
    return qs[: cfg.get("max_queries", 20)]


def _add_tag(story: dict, key: str, name: str) -> None:
    values = story.setdefault(key, [])
    if name not in values:
        values.append(name)
    if key == "countries" and len(values) > 1 and "Global" in values:
        values.remove("Global")


def fetch(cfg: dict) -> list[dict]:
    found = []
    for q, edition, key, name in queries(cfg):
        try:
            batch = parse(sources.http_get(feed_url(q, edition)), cfg)
        except Exception as err:  # noqa: BLE001
            print(f"[news] '{q}' skipped: {err}", file=sys.stderr)
            continue
        for story in batch:             # a story found by searching "OpenAI" is about OpenAI
            _add_tag(story, key, name)
        found.extend(batch)
    return found


def story_key(title: str) -> str:
    """Same headline from different searches gets a different Google News link, so match on
    the headline itself: lowercase letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", title.lower())[:90]


def merge(old: list[dict], fresh: list[dict], now: datetime, keep_days: int = 7,
          cap: int = 300) -> list[dict]:
    by_key: dict[str, dict] = {}
    for story in fresh + old:
        if story.get("published") and \
                now - datetime.fromisoformat(story["published"]) > timedelta(days=keep_days):
            continue
        key = story_key(story["title"]) or story["url"]
        kept = by_key.get(key)
        if kept is None:
            by_key[key] = {**story, "companies": list(story.get("companies", [])),
                           "countries": list(story.get("countries", []))}
            continue
        for tag_key in ("companies", "countries"):   # same story: combine its tags
            for name in story.get(tag_key, []):
                _add_tag(kept, tag_key, name)
    merged = sorted(by_key.values(), key=lambda s: s.get("published") or "", reverse=True)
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
