"""
Event reminder bot.

Students miss sessions when the timetable changes. This Lambda reads the current
sessions from DynamoDB (so staff edits take effect at once, no redeploy), and
sends an email reminder through an SNS topic before each session starts.

Each hall has its own SNS topic (event-reminders-<hall>). Attendees are
subscribed only to the halls they picked, so each reminder reaches only the
people who chose that hall.

Two ways to run it (set by the EventBridge schedule's Input):
    {"mode": "check"}                      recurring: remind for the next session in the window
    {"mode": "session", "session_id": "s2"} one-time: remind for one session now
    {"mode": "test"}                       send a test email to confirm the subscription

Environment variables:
    SESSIONS_TABLE    DynamoDB table holding the sessions (required)
    MARKERS_BUCKET    S3 bucket where "already reminded" markers are stored (required)
    TOPIC_ARN         SNS topic that emails subscribers (required)
    REMIND_MINUTES    how long before a session to remind (default 15)
"""

import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

SESSIONS_TABLE = os.environ.get("SESSIONS_TABLE", "")
MARKERS_BUCKET = os.environ.get("MARKERS_BUCKET", "")
TOPIC_ARN = os.environ.get("TOPIC_ARN", "")
REMIND_MINUTES = int(os.environ.get("REMIND_MINUTES", "15"))
MARKER_PREFIX = "reminded/"

s3 = boto3.client("s3")
sns = boto3.client("sns")
dynamodb = boto3.resource("dynamodb")


def load_schedule():
    table = dynamodb.Table(SESSIONS_TABLE)
    items = []
    scan_kwargs = {}
    while True:
        page = table.scan(**scan_kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        scan_kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    sessions = []
    for item in items:
        sessions.append({
            "id": str(item["id"]),
            "name": str(item["name"]),
            "hall": str(item.get("hall", "")),
            "start": datetime.fromisoformat(item["start"]),  # keeps the +05:30 style offset
        })
    sessions.sort(key=lambda s: s["start"])
    return sessions


def already_reminded(session_id):
    try:
        s3.head_object(Bucket=MARKERS_BUCKET, Key=MARKER_PREFIX + session_id + ".json")
        return True
    except ClientError as err:
        if err.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def mark_reminded(session_id, start):
    body = json.dumps({"session_id": session_id, "start": start.isoformat()})
    s3.put_object(
        Bucket=MARKERS_BUCKET,
        Key=MARKER_PREFIX + session_id + ".json",
        Body=body.encode("utf-8"),
        ContentType="application/json",
    )


def build_message(session, now):
    local_time = session["start"].strftime("%d %b %Y, %I:%M %p")
    minutes_left = max(0, int((session["start"] - now).total_seconds() // 60))
    subject = f"Reminder: {session['name']} starts in {minutes_left} min"[:100]
    lines = [
        f"Session: {session['name']}",
        f"Hall: {session['hall'] or 'See the schedule board'}",
        f"Starts: {local_time}",
        "",
        f"This session starts in about {minutes_left} minutes. Please head to the hall now.",
        "",
        "Automatic reminder from the event reminder bot.",
    ]
    return subject, "\n".join(lines)


_hall_topics = {}


def hall_topic_arn(hall):
    """One SNS topic per hall, e.g. event-reminders-hall-a. Created on first use."""
    slug = re.sub(r"[^a-z0-9]+", "-", (hall or "general").lower()).strip("-") or "general"
    if slug not in _hall_topics:
        _hall_topics[slug] = sns.create_topic(Name=f"event-reminders-{slug}")["TopicArn"]
    return _hall_topics[slug]


def send_reminder(session, now):
    subject, body = build_message(session, now)
    sns.publish(TopicArn=hall_topic_arn(session["hall"]), Subject=subject, Message=body)
    mark_reminded(session["id"], session["start"])
    logger.info("Reminder sent for %s", session["id"])
    return {"sent": session["id"], "subject": subject}


def lambda_handler(event, context):
    if not SESSIONS_TABLE or not MARKERS_BUCKET or not TOPIC_ARN:
        logger.error("SESSIONS_TABLE, MARKERS_BUCKET and TOPIC_ARN must be set")
        return {"ok": False, "error": "Server is not configured."}

    event = event or {}
    mode = event.get("mode", "check")
    now = datetime.now(timezone.utc)

    if mode == "test":
        sns.publish(
            TopicArn=TOPIC_ARN,
            Subject="Test: event reminder bot is working",
            Message="If you can read this, your reminder emails are set up correctly.",
        )
        return {"ok": True, "sent": "test"}

    try:
        sessions = load_schedule()
    except ClientError as err:
        logger.error("Could not read sessions: %s", err)
        return {"ok": False, "error": "Could not read the sessions."}

    if mode == "session":
        wanted = str(event.get("session_id", ""))
        match = [s for s in sessions if s["id"] == wanted]
        if not match:
            return {"ok": False, "error": f"No session with id {wanted}."}
        session = match[0]
        if already_reminded(session["id"]):
            return {"ok": True, "skipped": session["id"], "reason": "already reminded"}
        return {"ok": True, **send_reminder(session, now)}

    # mode == "check": only the next session that starts inside the window.
    window_end = now + timedelta(minutes=REMIND_MINUTES)
    upcoming = [s for s in sessions if now < s["start"] <= window_end]
    for session in upcoming:
        if already_reminded(session["id"]):
            continue
        return {"ok": True, **send_reminder(session, now)}
    return {"ok": True, "sent": None, "reason": "no session in the next window"}
