"""Cover-letter drafting: a local template, optionally polished by an LLM."""
from __future__ import annotations

import re

from . import llm

# A run of digits with phone-style separators, optionally after a "Phone:" style label.
_PHONE = re.compile(
    r"(?:\b(?:phone|mobile|mob|tel|ph|cell)\b\s*[:.-]?\s*)?(?<![\w-])(\+?\d[\d \t().-]{8,}\d)(?![\w-])",
    re.IGNORECASE)
# Things that look like digit runs but are not phone numbers.
_NOT_PHONE = (
    re.compile(r"\d{4}-\d{1,2}-\d{1,2}"),            # 2026-12-16
    re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"),  # 16/12/2026
    re.compile(r"(?:19|20)\d{2}\s*[-–]\s*(?:19|20)?\d{2}\b"),  # 2019 - 2024
)
_LEFTOVER = re.compile(r"[\s,|:-]*")


def _drop_phone(match: re.Match) -> str:
    number = match.group(1)
    digits = sum(c.isdigit() for c in number)
    if not 10 <= digits <= 15 or any(p.search(number) for p in _NOT_PHONE):
        return match.group(0)
    return ""


def remove_phone_numbers(text: str) -> str:
    out = []
    for line in text.split("\n"):
        cleaned = _PHONE.sub(_drop_phone, line)
        if cleaned != line:
            if _LEFTOVER.fullmatch(cleaned):          # the line was only a phone number
                continue
            cleaned = re.sub(r"\|\s*\|", "|", cleaned)   # "Name | | email" -> "Name | email"
            cleaned = re.sub(r",\s*,", ",", cleaned)
            cleaned = re.sub(r"  +", " ", cleaned).rstrip()
        out.append(cleaned)
    return "\n".join(out)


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
