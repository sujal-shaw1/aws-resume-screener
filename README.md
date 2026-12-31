# AI Resume Screener

A serverless resume screening service on AWS. Send a resume, get a
0 to 100 score, a verdict, detected skills, a score breakdown, and an
optional AI-written summary in seconds.

Built with API Gateway, Lambda, Amazon Textract, Amazon Bedrock,
DynamoDB, and S3. Deployed with AWS SAM.

## How it works

1. POST a resume to `/screen` as plain text, base64 file content, or
   an S3 key, with optional job keywords.
2. Lambda extracts the text. PDFs and images go through Textract.
3. A heuristic scorer rates skills, experience, structure, and job
   keyword match.
4. If a Bedrock model is configured, it adds a written summary with
   strengths, gaps, and a hiring recommendation.
5. Results are stored in DynamoDB and returned as JSON.

See [docs/architecture.md](docs/architecture.md) for the full diagram
and design notes. Open `index.html` for a browser demo that runs the
same scoring logic locally.

## Example

```bash
curl -X POST "$API_URL" -H "Content-Type: application/json" -d '{
  "resume_text": "Backend engineer, 5 years experience. Python, AWS Lambda, DynamoDB...",
  "job_keywords": ["python", "aws", "lambda"]
}'
```

Response:

```json
{
  "candidate_id": "a1b2c3d4e5f6",
  "score": 82,
  "verdict": "strong match",
  "skills": ["aws", "dynamodb", "lambda", "python"],
  "years_experience": 5.0,
  "breakdown": {"skills": 32, "experience": 20, "structure": 15, "job_match": 15},
  "summary": null,
  "engine": "heuristic"
}
```

## Deploy

Requires the AWS SAM CLI and AWS credentials with permission to create
Lambda, API Gateway, DynamoDB, S3, and IAM resources.

```bash
sam build
sam deploy --guided
```

During guided deploy you can pass a Bedrock model ID, for example
`BedrockModelId=anthropic.claude-3-haiku-20240307-v1:0`, if your
account has model access in the chosen region. Leave it empty to run
heuristic only. The stack outputs the API URL when done.

To remove everything:

```bash
sam delete
```

## Tests

```bash
python -m pytest tests/ -q
```

The scoring logic is pure Python with no AWS dependency, so tests run
anywhere.

## Cost estimate

Everything is pay per request, so idle cost is near zero. Rough
monthly cost at 1,000 resumes screened:

| Service | Usage | Approx. cost |
| --- | --- | --- |
| Lambda | 1,000 requests, 512 MB, ~1 s | under $0.01 |
| API Gateway | 1,000 requests | $0.004 |
| DynamoDB on-demand | 1,000 writes | under $0.01 |
| Textract | 1,000 pages (PDF/image only) | $1.50 |
| Bedrock (Haiku class) | 1,000 summaries, ~2k tokens each | $0.50 to $1.00 |
| S3 | small resume storage | under $0.01 |

Text-only screening without Bedrock costs well under $1 per month at
this volume. Prices vary by region; check the AWS pricing pages for
current rates before production use.

## Notes

- Resumes contain personal data. The S3 bucket is private and
  encrypted by default. Add authentication to the API before exposing
  it publicly.
- The heuristic scorer is a starting point. Tune `SKILL_KEYWORDS` in
  `src/scoring.py` for your roles.

## Payments (Razorpay, Rs 29 full report)

The free preview shows the score and verdict. The full report
(4-part breakdown, skill gaps, tips) stays blurred until payment.

Flow:

1. User clicks "Unlock full report - Rs 29".
2. Frontend calls `POST /pay/order`. The payment Lambda
   (`src/payment.py`) creates a Razorpay order for 2900 paise.
3. Razorpay Checkout (`checkout.js`) opens for UPI, card or
   netbanking.
4. On success the frontend posts the Razorpay fields to
   `POST /pay/verify`. The Lambda checks the HMAC SHA256 signature
   with the key secret. Only then does the report unlock.

### Setup (test mode first)

1. Create a Razorpay account and stay in Test Mode. Copy the test
   Key Id (`rzp_test_...`) and Key Secret from Settings, API Keys.
2. In `index.html`, replace the `RAZORPAY_KEY_ID` placeholder with
   the test Key Id, and set `API_BASE` to your API Gateway base URL
   (for example `https://xxxx.execute-api.us-east-1.amazonaws.com/Prod`).
3. Deploy with the keys as parameters. The secret is `NoEcho` and
   must never be committed to git:

   ```bash
   sam build
   sam deploy --parameter-overrides \
     RazorpayKeyId=rzp_test_xxxxxxxx \
     RazorpayKeySecret=your_test_secret
   ```

   The keys reach the Lambda as the `RAZORPAY_KEY_ID` and
   `RAZORPAY_KEY_SECRET` environment variables. For production,
   prefer AWS Secrets Manager or SSM Parameter Store over plain
   environment variables.
4. Test with Razorpay test UPI or the test card `4111 1111 1111 1111`
   with any future expiry and CVV. A successful payment unlocks the
   report; a failed or dismissed checkout keeps it locked.

### Going live checklist

- Complete Razorpay KYC and switch the dashboard to Live Mode.
- Generate live keys, update `index.html` Key Id and redeploy the
  Lambda parameters with the live secret. Test keys will not charge
  real money, and live keys must never be used in test builds.
- Add a Razorpay webhook for `payment.captured` and
  `payment.failed` as the source of truth, in case a user closes
  the tab after paying but before verification returns.
- Serve the site over HTTPS, publish refund and contact pages, and
  restrict the API CORS origin from `*` to your domain.
