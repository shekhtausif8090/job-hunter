"""Interview prep sheets for jobs you list under `interview_prep` in profile.json.

An entry is either a job URL or a company name. Matching jobs are kept on the
dashboard past the normal expiry so the sheet stays reachable.
"""
from __future__ import annotations

from datetime import datetime

from . import llm


def find_job(entry: str, jobs: list[dict]) -> dict | None:
    wanted = entry.strip().lower()
    for job in jobs:
        if job["url"].lower() == wanted:
            return job
    for job in jobs:
        if wanted and wanted in (job.get("company") or "").lower():
            return job
    return None


def is_pinned(job: dict, entries: list[str]) -> bool:
    url, company = job["url"].lower(), (job.get("company") or "").lower()
    return any(e.strip().lower() == url or (e.strip() and e.strip().lower() in company)
               for e in entries)


def template_sheet(job: dict, profile: dict) -> str:
    skills = job.get("matched") or profile.get("keywords", [])[:4]
    tech = "\n".join(f"- Explain a project where you used {s}. What went wrong and what did you change?"
                     for s in skills[:5])
    return (
        f"INTERVIEW PREP: {job['title']} at {job.get('company') or 'the company'}\n\n"
        "Research first\n"
        "- What the company sells, who its customers are, and one recent news item.\n"
        "- Read the full posting again and underline the three requirements that repeat.\n\n"
        f"Likely technical questions\n{tech}\n"
        "- Walk me through how you would design and debug a feature end to end.\n\n"
        "Likely behavioural questions\n"
        "- Tell me about a disagreement with a teammate and how it ended.\n"
        "- Describe a deadline you nearly missed.\n"
        "- Why this role, and why now?\n\n"
        "Talking points\n"
        f"- {profile.get('summary', 'Your one-line summary.')}\n"
        f"- Strongest overlap with this job: {', '.join(skills[:4]) or 'list it here'}.\n\n"
        "Questions to ask them\n"
        "- What does success look like in the first 90 days?\n"
        "- How does the team handle on-call and releases?\n"
        "- What is the interview process after this round?\n"
    )


def llm_sheet(job: dict, profile: dict) -> str | None:
    prompt = (
        "Write a concise interview prep sheet in plain text with these headings: "
        "Research first, Likely technical questions, Likely behavioural questions, "
        "Talking points, Questions to ask them.\n"
        f"Role: {job['title']} at {job.get('company')}\n"
        f"Posting: {job.get('summary', '')[:1200]}\n"
        f"Candidate: {profile.get('summary', '')}\n"
        "Do not invent facts about the company; say 'check' where unsure."
    )
    return llm.chat(profile, prompt)


def update(profile: dict, jobs: list[dict], preps: dict, now: datetime) -> dict:
    """Add sheets for listed entries that do not have one yet."""
    budget = profile.get("max_preps_per_run", 2)
    out = dict(preps)
    for entry in profile.get("interview_prep", []):
        job = find_job(entry, jobs)
        if not job or job["id"] in out or budget <= 0:
            continue
        text = llm_sheet(job, profile) or template_sheet(job, profile)
        out[job["id"]] = {"title": job["title"], "company": job.get("company", ""),
                          "text": text, "created": now.isoformat()}
        budget -= 1
    return out
