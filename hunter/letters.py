"""Cover-letter drafting: a local template, optionally polished by an LLM."""
from __future__ import annotations

import re

from . import llm

_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{8,}\d)(?!\w)")


def remove_phone_numbers(text: str) -> str:
    return _PHONE.sub("", text)


def template_letter(job: dict, profile: dict, evaluation: dict) -> str:
    skills = ", ".join(evaluation["matched"][:4]) or "software development"
    company = job.get("company") or "your team"
    return (
        f"Hello {company} hiring team,\n\n"
        f"I'm writing about the {job['title']} role. {profile.get('summary', '')} "
        f"My strongest overlap with this position is {skills}.\n\n"
        "I'd welcome a short conversation about how I can contribute.\n\n"
        f"Regards,\n{profile.get('name', '')}\n{profile.get('email', '')}"
    )


def llm_letter(job: dict, profile: dict, evaluation: dict) -> str | None:
    prompt = (
        f"Write a {profile.get('cover_letter_tone', 'warm, professional')} job "
        f"application email under 170 words.\nCandidate: {profile.get('name')} - "
        f"{profile.get('summary', '')}\nJob: {job['title']} at {job.get('company')}\n"
        f"Job description: {job.get('summary', '')[:900]}\n"
        f"Skills to highlight: {', '.join(evaluation['matched'][:5])}\n"
        f"End with the name and email only: {profile.get('name')}, {profile.get('email')}."
    )
    reply = llm.chat(profile, prompt)
    return remove_phone_numbers(reply).strip() if reply else None


def write_letter(job: dict, profile: dict, evaluation: dict) -> str:
    return llm_letter(job, profile, evaluation) or template_letter(job, profile, evaluation)
