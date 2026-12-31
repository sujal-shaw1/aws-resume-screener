import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from scoring import extract_skills, estimate_years, score_resume, verdict

STRONG = """
Summary: Backend engineer with 5 years of experience.
Experience: Built serverless APIs on AWS Lambda with API Gateway and DynamoDB.
Skills: Python, AWS, Lambda, S3, Docker, Terraform, CI/CD, SQL, Git, Linux.
Projects: Resume screening service using Bedrock and machine learning.
Education: B.Tech Computer Science. Contact: dev@example.com
""" + "Delivered production systems with testing and agile practices. " * 8

WEAK = "I like computers. Looking for a job."


def test_extract_skills():
    skills = extract_skills("I know Python and AWS Lambda well")
    assert "python" in skills and "aws" in skills and "lambda" in skills


def test_estimate_years():
    assert estimate_years("5 years of experience") == 5.0
    assert estimate_years("no numbers here") == 0.0


def test_strong_resume_scores_high():
    result = score_resume(STRONG, ["python", "aws", "lambda"])
    assert result["score"] >= 70
    assert result["breakdown"]["job_match"] == 15


def test_weak_resume_scores_low():
    assert score_resume(WEAK)["score"] < 35


def test_empty_resume_scores_zero():
    assert score_resume("")["score"] == 0
    assert score_resume("   ")["score"] == 0


def test_score_capped_at_100():
    assert score_resume(STRONG * 5)["score"] <= 100


def test_verdict_bands():
    assert verdict(90) == "strong match"
    assert verdict(60) == "good match"
    assert verdict(40) == "possible match"
    assert verdict(10) == "weak match"
