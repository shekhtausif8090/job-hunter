"""Text clean-up, date parsing and profile matching."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def strip_html(raw: str) -> str:
    """Turn an HTML fragment into plain single-spaced text."""
    return _SPACE.sub(" ", html.unescape(_TAG.sub(" ", raw or ""))).strip()


def parse_date(value) -> datetime | None:
    """Best-effort conversion of feed date values to an aware UTC datetime."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    text = str(value).strip()
    if text.isdigit():
        return datetime.fromtimestamp(int(text), tz=timezone.utc)
    for parser in (_parse_iso, _parse_rfc822):
        try:
            parsed = parser(text)
        except (ValueError, TypeError):
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def _parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _parse_rfc822(text: str) -> datetime:
    return parsedate_to_datetime(text)


def _has_term(text: str, term: str) -> bool:
    pattern = r"(?<![\w])" + re.escape(term.lower()) + r"(?![\w])"
    return re.search(pattern, text) is not None


def evaluate(job: dict, profile: dict) -> dict:
    """Return {"score", "matched", "missing", "relevant"} for one job."""
    title = (job.get("title") or "").lower()
    body = (job.get("summary") or "").lower()
    place = (job.get("location") or "").lower()
    both = f"{title} {body}"

    if any(_has_term(both, t) for t in profile.get("exclude_keywords", [])):
        return {"score": 0, "matched": [], "missing": [], "relevant": False}

    wanted = profile.get("keywords", [])
    matched, missing, points = [], [], 0
    for kw in wanted:
        if _has_term(title, kw):
            points += 20
            matched.append(kw)
        elif _has_term(body, kw):
            points += 8
            matched.append(kw)
        else:
            missing.append(kw)
    for kw in profile.get("bonus_keywords", []):
        if _has_term(both, kw):
            points += 4
    places = profile.get("locations", [])
    if places and any(_has_term(place, p) or _has_term(both, p) for p in places):
        points += 10

    relevant = bool(matched) or not profile.get("require_keyword_match", True)
    return {
        "score": min(100, points),
        "matched": matched,
        "missing": missing,
        "relevant": relevant,
    }
