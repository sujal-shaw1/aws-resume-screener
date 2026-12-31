"""Razorpay payment Lambda for the AI Resume Screener.

Routes (API Gateway, Lambda proxy):
  POST /pay/order   Create a Razorpay order for one full report (Rs 29).
  POST /pay/verify  Verify the checkout signature after payment.

Credentials come from environment variables only:
  RAZORPAY_KEY_ID      Test key id (rzp_test_...) or live key id.
  RAZORPAY_KEY_SECRET  Matching key secret. Never hardcode this.

No Razorpay SDK is needed. Orders are created with the Razorpay REST
API using only the Python standard library, and signatures are checked
with HMAC SHA256 as Razorpay documents.
"""
import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
import uuid

KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "")
KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "")

AMOUNT_PAISE = 2900  # Rs 29
CURRENCY = "INR"
ORDERS_URL = "https://api.razorpay.com/v1/orders"

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
}


def _response(status, payload):
    return {"statusCode": status, "headers": CORS_HEADERS,
            "body": json.dumps(payload)}


def _configured():
    return bool(KEY_ID and KEY_SECRET and KEY_ID != "RAZORPAY_KEY_ID")


def create_order(body):
    """Create a Razorpay order for one Rs 29 full report."""
    if not _configured():
        return _response(501, {
            "error": "Payments are not configured yet. Set "
                     "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET on the "
                     "payment Lambda (test keys first).",
        })
    receipt = "report_" + uuid.uuid4().hex[:16]
    payload = json.dumps({
        "amount": AMOUNT_PAISE,
        "currency": CURRENCY,
        "receipt": receipt,
        "notes": {"product": "ResumeScore full report"},
    }).encode("utf-8")
    auth = base64.b64encode(
        ("%s:%s" % (KEY_ID, KEY_SECRET)).encode("utf-8")).decode("ascii")
    request = urllib.request.Request(
        ORDERS_URL, data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Basic " + auth})
    try:
        with urllib.request.urlopen(request, timeout=20) as resp:
            order = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        return _response(502, {"error": "Razorpay order failed",
                               "detail": detail})
    except urllib.error.URLError as exc:
        return _response(502, {"error": "Razorpay unreachable",
                               "detail": str(exc.reason)})
    return _response(200, {
        "order_id": order["id"],
        "amount": order["amount"],
        "currency": order["currency"],
        "key_id": KEY_ID,
    })


def verify_signature(order_id, payment_id, signature):
    """Check the Razorpay checkout signature (HMAC SHA256)."""
    if not (order_id and payment_id and signature and KEY_SECRET):
        return False
    message = ("%s|%s" % (order_id, payment_id)).encode("utf-8")
    expected = hmac.new(KEY_SECRET.encode("utf-8"), message,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_payment(body):
    """Verify a completed checkout before unlocking the full report."""
    if not _configured():
        return _response(501, {"error": "Payments are not configured yet."})
    ok = verify_signature(body.get("razorpay_order_id"),
                          body.get("razorpay_payment_id"),
                          body.get("razorpay_signature"))
    if not ok:
        return _response(400, {"verified": False,
                               "error": "Signature verification failed"})
    return _response(200, {"verified": True,
                           "payment_id": body.get("razorpay_payment_id")})


def handler(event, context=None):
    if event.get("httpMethod") == "OPTIONS":
        return _response(200, {})
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})
    path = event.get("path") or event.get("rawPath") or ""
    if path.endswith("/pay/order"):
        return create_order(body)
    if path.endswith("/pay/verify"):
        return verify_payment(body)
    return _response(404, {"error": "Unknown payment route"})
