# Architecture

```
Candidate resume (PDF, image, or text)
        |
        v
API Gateway  POST /screen
        |
        v
Lambda (Python 3.12)
   |            |              |
   v            v              v
Textract     Bedrock       DynamoDB
(document    (written      (score, verdict,
 text)        summary)      skills, summary)
   ^
   |
S3 bucket (uploaded resumes, private, encrypted)
```

## Request flow

1. A recruiter or ATS sends a POST request to `/screen` with one of:
   `resume_text`, `file_base64`, or `s3_key`, plus optional
   `job_keywords` from the job description.
2. Lambda extracts text. Plain text is used directly, files and S3
   objects go through Amazon Textract `DetectDocumentText`.
3. The heuristic scorer rates skills, experience, resume structure,
   and job keyword match, producing a 0 to 100 score with a breakdown.
4. If a Bedrock model ID is configured, Bedrock adds a short written
   summary with strengths, gaps, and a recommendation. Without it,
   the service still works on heuristics alone.
5. The result is stored in DynamoDB under a candidate ID and returned
   as JSON.

## Design choices

- Pay per request everywhere: Lambda, API Gateway, DynamoDB on-demand,
  Textract per page, Bedrock per token. Idle cost is effectively zero.
- Heuristic fallback means the stack deploys and runs before Bedrock
  model access is approved, and keeps working if the model is removed.
- The S3 bucket blocks all public access and uses server-side
  encryption, since resumes contain personal data.
