"""Entry point: collect, filter, score, draft letters, and update jobs.json.

Usage: python -m hunter.run [--profile profile.json] [--out site/jobs.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import digest, letters, links, news, prep, sources
from .scoring import evaluate


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def process(found: list[dict], stored: dict, profile: dict, now: datetime) -> dict:
    """Merge fresh listings into the stored database and return it."""
    max_age = timedelta(days=profile.get("max_age_days", 10))
    keep = timedelta(days=profile.get("keep_days", 10))
    min_score = profile.get("min_score", 30)
    letter_min = profile.get("letter_min_score", 60)
    letter_budget = profile.get("letters_per_run", 5)
    pins = profile.get("interview_prep", [])

    jobs = {j["id"]: j for j in stored.get("jobs", [])}
    added = 0
    for job in sorted(found, key=lambda j: j["posted"] or "", reverse=True):
        if job["id"] in jobs or not job["url"]:
            continue
        if job["posted"]:
            posted = datetime.fromisoformat(job["posted"])
            if now - posted > max_age:
                continue
        result = evaluate(job, profile)
        if not result["relevant"] or result["score"] < min_score:
            continue
        job.update(score=result["score"], matched=result["matched"],
                   missing=result["missing"], first_seen=now.isoformat(), letter="")
        if result["score"] >= letter_min and letter_budget > 0:
            job["letter"] = letters.write_letter(job, profile, result)
            letter_budget -= 1
        jobs[job["id"]] = job
        added += 1

    cutoff = now - keep
    kept = [j for j in jobs.values()
            if datetime.fromisoformat(j["first_seen"]) >= cutoff
            or prep.is_pinned(j, pins)]
    kept.sort(key=lambda j: (j["posted"] or j["first_seen"]), reverse=True)

    runs = (stored.get("runs", []) + [{"at": now.isoformat(), "found": len(found),
                                       "added": added}])[-60:]
    return {"updated": now.isoformat(), "profile_name": profile.get("name", ""),
            "jobs": kept, "runs": runs}


def finish(db: dict, stored: dict, profile: dict, now: datetime) -> dict:
    """Add the non-job parts: prep sheets, news, settings and search links."""
    db["preps"] = prep.update(profile, db["jobs"], stored.get("preps", {}), now)
    db["news"] = news.update(profile, stored.get("news", {}), now)
    db["links"] = links.build(profile)
    db["settings"] = {"follow_up_days": profile.get("follow_up_days", 6),
                      "name": profile.get("name", ""), "email": profile.get("email", ""),
                      "pitch": pitch(profile)}
    return db


def pitch(profile: dict) -> str:
    """One line about you for the dashboard's message templates: `pitch` in profile.json,
    else the first sentence of `summary`, written so it follows "I'm ..."."""
    text = (profile.get("pitch") or "").strip()
    if not text:
        summary = (profile.get("summary") or "").strip()
        text = re.split(r"(?<=[.!?])\s", summary, maxsplit=1)[0].rstrip(".!? ")
        if text and not re.match(r"(?i)(a|an|the)\b", text):
            text = f"{'an' if text[0].lower() in 'aeiou' else 'a'} {text}"
    return text[:200]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="profile.json")
    ap.add_argument("--out", default="site/jobs.json")
    args = ap.parse_args(argv)

    profile = load_json(Path(args.profile), None)
    if not profile:
        print(f"cannot read profile: {args.profile}", file=sys.stderr)
        return 2
    out = Path(args.out)
    stored = load_json(out, {})
    now = datetime.now(timezone.utc)

    found = sources.collect(profile.get("sources", {}))
    db = finish(process(found, stored, profile, now), stored, profile, now)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(db, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"saved {len(db['jobs'])} jobs -> {out}", file=sys.stderr)

    fresh = [j for j in db["jobs"] if j["first_seen"] == now.isoformat()]
    if digest.notify(profile, fresh, now.hour):
        print(f"telegram digest sent ({len(fresh)} new)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
