"""
Talking announcements: text -> MP3 (Amazon Polly) -> S3 -> 10-minute pre-signed link.

Called through a Lambda Function URL. Request body (JSON):
    {"text": "Lunch is at 1 pm", "language": "auto" | "en" | "hi", "slow": false}

Response (JSON):
    {"url": "...", "voice": "Kajal", "engine": "neural", "language": "en-IN",
     "slow": false, "expiresInSeconds": 600}

Environment variables (set in the Lambda console):
    BUCKET_NAME      - S3 bucket that stores the MP3 files (required)
    LINK_EXPIRY_SEC  - pre-signed link lifetime in seconds (default 600 = 10 min)
    MAX_CHARS        - longest text accepted (default 3000, Polly's sync limit)
"""

import base64
import json
import logging
import os
import re
import uuid
from xml.sax.saxutils import escape

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

BUCKET_NAME = os.environ.get("BUCKET_NAME", "")
LINK_EXPIRY_SEC = int(os.environ.get("LINK_EXPIRY_SEC", "600"))
MAX_CHARS = int(os.environ.get("MAX_CHARS", "3000"))

# Primary voice: Kajal (neural, bilingual en-IN / hi-IN).
# Fallback voice: Aditi (standard) if the neural call fails.
PRIMARY_VOICE = "Kajal"
PRIMARY_ENGINE = "neural"
FALLBACK_VOICE = "Aditi"
FALLBACK_ENGINE = "standard"

SLOW_RATE = "85%"  # SSML prosody rate for "slow mode" (stretch goal)

DEVANAGARI = re.compile(r"[ऀ-ॿ]")

polly = boto3.client("polly")
s3 = boto3.client("s3")


def _response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _parse_event(event):
    """Read the JSON body from a Function URL event (handles base64 bodies)."""
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if isinstance(raw, str):
        return json.loads(raw or "{}")
    return raw


def _pick_language_code(text, language):
    """'auto' looks for Devanagari (Hindi) characters; otherwise English."""
    if language == "hi":
        return "hi-IN"
    if language == "en":
        return "en-IN"
    return "hi-IN" if DEVANAGARI.search(text) else "en-IN"


def _synthesize(text, language_code, voice, engine, slow):
    params = {
        "OutputFormat": "mp3",
        "Text": text,
        "VoiceId": voice,
        "Engine": engine,
        "LanguageCode": language_code,
    }
    if slow:
        params["TextType"] = "ssml"
        params["Text"] = f'<speak><prosody rate="{SLOW_RATE}">{escape(text)}</prosody></speak>'
    return polly.synthesize_speech(**params)["AudioStream"].read()


def lambda_handler(event, context):
    if not BUCKET_NAME:
        logger.error("BUCKET_NAME is not set")
        return _response(500, {"error": "Server is not configured yet."})

    try:
        data = _parse_event(event)
    except (ValueError, UnicodeDecodeError):
        return _response(400, {"error": "Request body must be JSON."})

    text = str(data.get("text", "")).strip()
    language = str(data.get("language", "auto")).lower()
    slow = bool(data.get("slow", False))

    if not text:
        return _response(400, {"error": "Please type some text."})
    if len(text) > MAX_CHARS:
        return _response(400, {"error": f"Text is too long (max {MAX_CHARS} characters)."})
    if language not in ("auto", "en", "hi"):
        return _response(400, {"error": "language must be auto, en or hi."})

    language_code = _pick_language_code(text, language)

    # 1) Try Kajal neural; 2) fall back to Aditi standard.
    try:
        audio = _synthesize(text, language_code, PRIMARY_VOICE, PRIMARY_ENGINE, slow)
        voice, engine = PRIMARY_VOICE, PRIMARY_ENGINE
    except ClientError as err:
        logger.warning("Neural voice failed, using fallback: %s", err)
        try:
            audio = _synthesize(text, language_code, FALLBACK_VOICE, FALLBACK_ENGINE, slow)
            voice, engine = FALLBACK_VOICE, FALLBACK_ENGINE
        except ClientError as err2:
            logger.error("Polly failed on fallback too: %s", err2)
            return _response(502, {"error": "Speech service is busy. Please try again."})

    key = f"announcements/{uuid.uuid4().hex}.mp3"
    try:
        s3.put_object(
            Bucket=BUCKET_NAME,
            Key=key,
            Body=audio,
            ContentType="audio/mpeg",
        )
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET_NAME, "Key": key},
            ExpiresIn=LINK_EXPIRY_SEC,
        )
    except ClientError as err:
        logger.error("S3 failed: %s", err)
        return _response(500, {"error": "Could not save the audio file."})

    logger.info("Saved %s with %s/%s (%d chars, slow=%s)", key, voice, engine, len(text), slow)
    return _response(
        200,
        {
            "url": url,
            "voice": voice,
            "engine": engine,
            "language": language_code,
            "slow": slow,
            "expiresInSeconds": LINK_EXPIRY_SEC,
        },
    )
