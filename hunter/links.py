"""Ready-made LinkedIn search links.

LinkedIn does not allow automated scraping, and most of its job pages need a
login. So instead of fetching anything, this builds links that open LinkedIn's
own search (or a Google search of public LinkedIn hiring posts) in YOUR
browser, where you are already signed in. Nothing is requested from LinkedIn
by this program.
"""
from __future__ import annotations

from urllib.parse import quote_plus


def build(profile: dict) -> list[dict]:
    out = []
    for s in profile.get("linkedin_searches", []):
        kw, loc = s.get("keywords", ""), s.get("location", "")
        if not kw:
            continue
        label = f"{kw} · {loc}" if loc else kw
        jobs = (f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(kw)}"
                f"&location={quote_plus(loc)}&f_TPR=r86400&sortBy=DD")
        posts = ("https://www.google.com/search?q="
                 + quote_plus(f'site:linkedin.com/posts hiring "{kw}" {loc}') + "&tbs=qdr:w")
        out.append({"label": label, "jobs": jobs, "posts": posts})
    return out
