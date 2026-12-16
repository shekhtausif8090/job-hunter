"""Optional Telegram digest. Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID."""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request


def build_message(jobs: list[dict], top: int, dashboard_url: str = "") -> str:
    best = sorted(jobs, key=lambda j: j["score"], reverse=True)[:top]
    lines = [f"Job Hunter: {len(jobs)} new job(s), top {len(best)}"]
    for j in best:
        lines.append(f"\n{j['score']}  {j['title']} - {j.get('company') or 'n/a'}\n{j['url']}")
    if dashboard_url:
        lines.append(f"\nDashboard: {dashboard_url}")
    return "\n".join(lines)[:4000]   # Telegram limit is 4096


def send(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
            return bool(json.loads(resp.read()).get("ok"))
    except Exception as err:  # noqa: BLE001
        # Never print the URL: it contains the bot token.
        print(f"[telegram] failed: {type(err).__name__}", file=sys.stderr)
        return False


def notify(profile: dict, new_jobs: list[dict], hour_utc: int) -> bool:
    """Send after every run if `digest_every_run`, else only in the last run of the day."""
    cfg = profile.get("digest", {})
    if not cfg.get("enabled", True) or not new_jobs:
        return False
    if not cfg.get("every_run", False) and hour_utc != cfg.get("daily_hour_utc", 14):
        return False
    return send(build_message(new_jobs, cfg.get("top", 5), profile.get("dashboard_url", "")))
