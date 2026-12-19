"""
Staff API for the event reminder bot (Phase 1).

Called through API Gateway (HTTP API). API Gateway checks the Cognito sign-in
token before this code runs, so only signed-in organizers reach it.

Routes:
    GET    /sessions          list all sessions
    POST   /sessions          add a session
    PUT    /sessions/{id}     change a session
    DELETE /sessions/{id}     remove a session

Environment variables:
    SESSIONS_TABLE   DynamoDB table holding the sessions (required)
"""

import json
import os
import re
from datetime import datetime

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ.get("SESSIONS_TABLE", "")
FEEDBACK_TABLE_NAME = os.environ.get("FEEDBACK_TABLE", "event-feedback")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME) if TABLE_NAME else None
feedback_table = dynamodb.Table(FEEDBACK_TABLE_NAME)

ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_NAME = 120
MAX_HALL = 60


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def clean_session(data, session_id=None):
    """Check the fields a staff member sent. Returns (session, error_message)."""
    sid = str(session_id or data.get("id", "")).strip()
    name = str(data.get("name", "")).strip()
    hall = str(data.get("hall", "")).strip()
    start = str(data.get("start", "")).strip()

    if not ID_PATTERN.match(sid):
        return None, "Session id must be 1-40 letters, numbers, dashes or underscores."
    if not name or len(name) > MAX_NAME:
        return None, f"Name is required and must be at most {MAX_NAME} characters."
    if not hall or len(hall) > MAX_HALL:
        return None, f"Hall is required and must be at most {MAX_HALL} characters."
    try:
        parsed = datetime.fromisoformat(start)
    except ValueError:
        return None, "Start must look like 2026-12-17T10:00:00+05:30 (with a UTC offset)."
    if parsed.tzinfo is None:
        return None, "Start must include a UTC offset, for example +05:30."

    return {"id": sid, "name": name, "hall": hall, "start": start}, None


def list_sessions():
    items = []
    scan_kwargs = {}
    while True:
        page = table.scan(**scan_kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        scan_kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    items.sort(key=lambda s: s.get("start", ""))
    return items


def feedback_summary():
    """Counts and average rating per session, plus the latest comments."""
    items = []
    scan_kwargs = {}
    while True:
        page = feedback_table.scan(**scan_kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        scan_kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    per_session = {}
    for item in items:
        key = item.get("session_id", "")
        s = per_session.setdefault(key, {
            "session_id": key,
            "session_name": item.get("session_name", ""),
            "responses": 0,
            "positive": 0,
            "neutral": 0,
            "negative": 0,
            "ratings": [],
            "comments": [],
        })
        s["responses"] += 1
        s[item.get("sentiment", "neutral")] += 1
        rating = int(item.get("rating", 0) or 0)
        if rating:
            s["ratings"].append(rating)
        if item.get("comment"):
            s["comments"].append({
                "comment": item["comment"],
                "sentiment": item.get("sentiment", "neutral"),
                "created": item.get("created", ""),
            })

    summary = []
    for s in per_session.values():
        ratings = s.pop("ratings")
        s["average_rating"] = round(sum(ratings) / len(ratings), 1) if ratings else None
        s["comments"].sort(key=lambda c: c["created"], reverse=True)
        s["comments"] = s["comments"][:10]
        summary.append(s)
    summary.sort(key=lambda s: s["session_name"])
    return {"summary": summary, "total": len(items)}


def lambda_handler(event, context):
    if table is None:
        return respond(500, {"error": "Server is not configured."})

    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")
    raw_body = event.get("body") or "{}"

    try:
        data = json.loads(raw_body) if raw_body.strip() else {}
    except json.JSONDecodeError:
        return respond(400, {"error": "Request body must be valid JSON."})

    try:
        if method == "GET" and path == "/sessions":
            return respond(200, {"sessions": list_sessions()})

        if method == "GET" and path == "/feedback":
            return respond(200, feedback_summary())

        if method == "POST" and path == "/sessions":
            session, error = clean_session(data)
            if error:
                return respond(400, {"error": error})
            table.put_item(
                Item=session,
                ConditionExpression="attribute_not_exists(id)",
            )
            return respond(201, {"session": session})

        match = re.match(r"^/sessions/([^/]+)$", path)
        if match and method == "PUT":
            session, error = clean_session(data, session_id=match.group(1))
            if error:
                return respond(400, {"error": error})
            table.put_item(
                Item=session,
                ConditionExpression="attribute_exists(id)",
            )
            return respond(200, {"session": session})

        if match and method == "DELETE":
            table.delete_item(
                Key={"id": match.group(1)},
                ConditionExpression="attribute_exists(id)",
            )
            return respond(200, {"deleted": match.group(1)})

    except ClientError as err:
        code = err.response.get("Error", {}).get("Code", "")
        if code == "ConditionalCheckFailedException":
            return respond(409, {"error": "That session id already exists, or the session was not found."})
        raise

    return respond(404, {"error": "Not found."})
