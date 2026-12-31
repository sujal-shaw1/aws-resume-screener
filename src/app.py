"""AI Resume Screener Lambda handler.

Flow: API Gateway POST /screen -> this function -> S3/Textract for
document text, Bedrock for a written summary, DynamoDB for results.

If BEDROCK_MODEL_ID is not set, the function skips Bedrock and uses
the local heuristic scorer only, so the stack works with zero model
access and near-zero cost.
"""
import base64
import io
import json
import re
import zipfile
import os
import uuid
from datetime import datetime, timezone

from scoring import score_resume, verdict

TABLE_NAME = os.environ.get("RESULTS_TABLE", "")
BUCKET_NAME = os.environ.get("RESUME_BUCKET", "")
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "")

_clients = {}


def client(name):
    if name not in _clients:
        import boto3
        _clients[name] = boto3.client(name)
    return _clients[name]


def extract_text(event_body):
    """Accept plain text, base64 file content, or an S3 reference."""
    if event_body.get("resume_text"):
        return event_body["resume_text"]

    if event_body.get("s3_key") and BUCKET_NAME:
        response = client("textract").detect_document_text(
            Document={"S3Object": {"Bucket": BUCKET_NAME, "Name": event_body["s3_key"]}}
        )
        lines = [b["Text"] for b in response.get("Blocks", []) if b["BlockType"] == "LINE"]
        return "\n".join(lines)

    if event_body.get("file_base64"):
        raw = base64.b64decode(event_body["file_base64"])
        filename = (event_body.get("filename") or "").lower()
        # DOCX is a zip of XML and Textract cannot read it, so extract
        # the document text locally with the standard library only.
        if filename.endswith(".docx") or raw[:2] == b"PK":
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    xml = archive.read("word/document.xml").decode("utf-8", "ignore")
                text = re.sub(r"</w:p>", "\n", xml)
                text = re.sub(r"<[^>]+>", " ", text)
                return re.sub(r"[ \t]+", " ", text).strip()
            except Exception:
                pass
        # Legacy DOC is a binary format. Best effort printable text;
        # PDF or DOCX gives a cleaner result.
        if filename.endswith(".doc"):
            text = raw.decode("utf-8", "ignore")
            text = "".join(ch if ch.isprintable() or ch in "\n\t" else " " for ch in text)
            return re.sub(r"\s+", " ", text).strip()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            # PDF, PNG and JPG go to Textract.
            response = client("textract").detect_document_text(Document={"Bytes": raw})
            lines = [b["Text"] for b in response.get("Blocks", []) if b["BlockType"] == "LINE"]
            return "\n".join(lines)

    raise ValueError("Provide resume_text, file_base64, or s3_key")


def bedrock_summary(text, result):
    if not BEDROCK_MODEL_ID:
        return None
    prompt = (
        "You are screening a resume. In 3 short sentences, summarise the "
        "candidate strengths, gaps, and a hiring recommendation. "
        "Heuristic score: %d/100. Skills found: %s.\n\nResume:\n%s"
        % (result["score"], ", ".join(result["skills"]) or "none", text[:6000])
    )
    response = client("bedrock-runtime").converse(
        modelId=BEDROCK_MODEL_ID,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.2},
    )
    return response["output"]["message"]["content"][0]["text"]


def save_result(candidate_id, result, summary):
    if not TABLE_NAME:
        return
    client("dynamodb").put_item(
        TableName=TABLE_NAME,
        Item={
            "candidate_id": {"S": candidate_id},
            "created_at": {"S": datetime.now(timezone.utc).isoformat()},
            "score": {"N": str(result["score"])},
            "verdict": {"S": verdict(result["score"])},
            "skills": {"SS": result["skills"]} if result["skills"] else {"NULL": True},
            "summary": {"S": summary or ""},
        },
    )


def handler(event, context=None):
    try:
        body = json.loads(event.get("body") or "{}")
        text = extract_text(body)
        result = score_resume(text, body.get("job_keywords"))
        summary = bedrock_summary(text, result)
        candidate_id = body.get("candidate_id") or uuid.uuid4().hex[:12]
        save_result(candidate_id, result, summary)
        payload = {
            "candidate_id": candidate_id,
            "score": result["score"],
            "verdict": verdict(result["score"]),
            "skills": result["skills"],
            "years_experience": result["years"],
            "breakdown": result["breakdown"],
            "summary": summary,
            "engine": "bedrock+heuristic" if summary else "heuristic",
        }
        return {"statusCode": 200, "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps(payload)}
    except (ValueError, json.JSONDecodeError) as exc:
        return {"statusCode": 400, "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"error": str(exc)})}
