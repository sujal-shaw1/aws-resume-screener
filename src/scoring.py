"""Scoring logic for the AI Resume Screener.

Pure functions with no AWS dependency so they can be unit tested locally.
The heuristic scorer is used when Bedrock is not configured, and also
as a sanity check alongside the model output.
"""
import re

SKILL_KEYWORDS = {
    "python": 8, "aws": 10, "lambda": 8, "dynamodb": 6, "s3": 5,
    "api gateway": 6, "bedrock": 8, "docker": 5, "kubernetes": 6,
    "sql": 5, "javascript": 5, "react": 5, "java": 5, "go": 5,
    "terraform": 6, "ci/cd": 5, "git": 3, "linux": 4, "rest": 4,
    "machine learning": 7, "data": 3, "testing": 4, "agile": 3,
}

SECTION_WORDS = ["experience", "education", "skills", "projects", "summary"]


def extract_skills(text):
    lowered = text.lower()
    found = []
    for skill in SKILL_KEYWORDS:
        if re.search(r"\b" + re.escape(skill) + r"\b", lowered):
            found.append(skill)
    return sorted(found)


def estimate_years(text):
    match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?", text.lower())
    if not match:
        return 0.0
    return min(float(match.group(1)), 40.0)


def score_resume(text, job_keywords=None):
    """Return a 0-100 score with a breakdown.

    job_keywords: optional list of skills from the job description.
    When given, matching those skills carries extra weight.
    """
    if not text or not text.strip():
        return {"score": 0, "skills": [], "years": 0.0,
                "breakdown": {"skills": 0, "experience": 0, "structure": 0, "job_match": 0}}

    skills = extract_skills(text)
    skill_points = min(sum(SKILL_KEYWORDS[s] for s in skills), 45)

    years = estimate_years(text)
    experience_points = min(int(years * 4), 25)

    lowered = text.lower()
    sections = sum(1 for word in SECTION_WORDS if word in lowered)
    structure_points = min(sections * 3, 15)
    if "@" in text:
        structure_points = min(structure_points + 3, 15)
    if len(text.split()) >= 150:
        structure_points = min(structure_points + 2, 15)

    job_match_points = 0
    if job_keywords:
        wanted = [k.lower() for k in job_keywords]
        matched = [k for k in wanted if k in skills]
        job_match_points = int(15 * len(matched) / max(len(wanted), 1))
    else:
        job_match_points = min(len(skills), 15)

    total = skill_points + experience_points + structure_points + job_match_points
    return {
        "score": max(0, min(total, 100)),
        "skills": skills,
        "years": years,
        "breakdown": {
            "skills": skill_points,
            "experience": experience_points,
            "structure": structure_points,
            "job_match": job_match_points,
        },
    }


def verdict(score):
    if score >= 75:
        return "strong match"
    if score >= 55:
        return "good match"
    if score >= 35:
        return "possible match"
    return "weak match"
