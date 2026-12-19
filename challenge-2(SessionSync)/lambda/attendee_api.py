"""
Attendee API for the event reminder bot.

Public routes, no sign-in needed (the pages are for everyone):
    GET  /halls          list the halls that have sessions
    GET  /sessions       list sessions (id, name, hall, start) for the feedback form
    POST /subscribe      subscribe an email to the halls the person picked
    POST /feedback       send feedback about one session

Subscribing works through SNS. Each chosen hall has its own topic
(event-reminders-<hall>), and SNS emails a "Confirm subscription" link for each
one. Nothing is sent until that link is clicked.

Feedback is labelled with a simple keyword check (positive, negative or neutral).
It is not AI: it counts a short list of good and bad words, and uses the star
rating when no words match.

Environment variables:
    SESSIONS_TABLE   DynamoDB table holding the sessions (required)
    FEEDBACK_TABLE   DynamoDB table holding the feedback (required)
"""

import json
import os
import re
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

SESSIONS_TABLE = os.environ.get("SESSIONS_TABLE", "")
FEEDBACK_TABLE = os.environ.get("FEEDBACK_TABLE", "")

dynamodb = boto3.resource("dynamodb")
sns = boto3.client("sns")

EMAIL_PATTERN = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
MAX_HALLS_PER_SIGNUP = 20
MAX_COMMENT = 500

POSITIVE_WORDS = {
    "good", "great", "helpful", "clear", "love", "loved", "excellent", "nice", "useful",
    "enjoyed", "awesome", "thanks", "thank", "amazing", "interesting", "fun", "well",
}
NEGATIVE_WORDS = {
    "bad", "boring", "confusing", "confused", "unclear", "slow", "poor", "hard", "waste",
    "dislike", "rushed", "fast", "difficult", "long", "terrible", "worst", "missed",
}


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def scan_all(table_name, **kwargs):
    table = dynamodb.Table(table_name)
    items = []
    scan_kwargs = dict(kwargs)
    while True:
        page = table.scan(**scan_kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        scan_kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return items


def all_halls():
    items = scan_all(SESSIONS_TABLE, ProjectionExpression="hall")
    return sorted({i["hall"] for i in items if i.get("hall")})


def hall_topic_arn(hall):
    slug = re.sub(r"[^a-z0-9]+", "-", hall.lower()).strip("-") or "general"
    return sns.create_topic(Name=f"event-reminders-{slug}")["TopicArn"]


def keyword_sentiment(comment, rating):
    words = re.findall(r"[a-z']+", comment.lower())
    pos = sum(1 for w in words if w in POSITIVE_WORDS)
    neg = sum(1 for w in words if w in NEGATIVE_WORDS)
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    if rating is not None:
        if rating >= 4:
            return "positive"
        if rating <= 2:
            return "negative"
    return "neutral"


def lambda_handler(event, context):
    if not SESSIONS_TABLE or not FEEDBACK_TABLE:
        return respond(500, {"error": "Server is not configured."})

    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")

    try:
        if method == "GET" and path == "/halls":
            return respond(200, {"halls": all_halls()})

        if method == "GET" and path == "/sessions":
            items = scan_all(SESSIONS_TABLE, ProjectionExpression="id, #n, hall, #s",
                             ExpressionAttributeNames={"#n": "name", "#s": "start"})
            items.sort(key=lambda s: s.get("start", ""))
            return respond(200, {"sessions": items})

        if method == "POST" and path == "/subscribe":
            return subscribe(event)

        if method == "POST" and path == "/feedback":
            return feedback(event)

    except ClientError:
        return respond(500, {"error": "Something went wrong. Please try again in a minute."})

    return respond(404, {"error": "Not found."})


def read_body(event):
    raw_body = event.get("body") or "{}"
    try:
        return json.loads(raw_body) if raw_body.strip() else {}
    except json.JSONDecodeError:
        return None


def subscribe(event):
    data = read_body(event)
    if data is None:
        return respond(400, {"error": "The form data could not be read."})

    email = str(data.get("email", "")).strip().lower()
    halls = data.get("halls", [])

    if not EMAIL_PATTERN.match(email) or len(email) > 254:
        return respond(400, {"error": "Please enter a valid email address."})

    if not isinstance(halls, list) or not halls:
        return respond(400, {"error": "Pick at least one hall."})
    if len(halls) > MAX_HALLS_PER_SIGNUP:
        return respond(400, {"error": "Too many halls were picked."})

    # Only accept halls that really exist in the timetable.
    known = set(all_halls())
    chosen = sorted({str(h) for h in halls})
    if any(h not in known for h in chosen):
        return respond(400, {"error": "One of the halls picked is not in the timetable."})

    for hall in chosen:
        sns.subscribe(
            TopicArn=hall_topic_arn(hall),
            Protocol="email",
            Endpoint=email,
            ReturnSubscriptionArn=False,
        )
    return respond(200, {
        "ok": True,
        "message": "Almost done. Check your email and click the confirmation link for each hall you picked. "
                   "Reminders start once you confirm.",
    })


def feedback(event):
    data = read_body(event)
    if data is None:
        return respond(400, {"error": "The form data could not be read."})

    session_id = str(data.get("session_id", "")).strip()
    comment = str(data.get("comment", "")).strip()
    rating_raw = data.get("rating")

    if not session_id:
        return respond(400, {"error": "Pick a session."})
    if len(comment) > MAX_COMMENT:
        return respond(400, {"error": f"Comments must be {MAX_COMMENT} characters or fewer."})

    rating = None
    if rating_raw not in (None, "", 0):
        try:
            rating = int(rating_raw)
        except (TypeError, ValueError):
            return respond(400, {"error": "Rating must be a number from 1 to 5."})
        if not 1 <= rating <= 5:
            return respond(400, {"error": "Rating must be a number from 1 to 5."})

    if rating is None and not comment:
        return respond(400, {"error": "Please give a star rating or write a comment."})

    # The session must exist in the timetable.
    table = dynamodb.Table(SESSIONS_TABLE)
    found = table.get_item(Key={"id": session_id}).get("Item")
    if not found:
        return respond(400, {"error": "That session is not in the timetable."})

    label = keyword_sentiment(comment, rating)
    item = {
        "id": uuid.uuid4().hex,
        "session_id": session_id,
        "session_name": found.get("name", ""),
        "rating": rating if rating is not None else 0,
        "comment": comment,
        "sentiment": label,
        "created": datetime.now(timezone.utc).isoformat(),
    }
    dynamodb.Table(FEEDBACK_TABLE).put_item(Item=item)
    return respond(200, {"ok": True, "message": "Thank you. Your feedback has been saved."})
