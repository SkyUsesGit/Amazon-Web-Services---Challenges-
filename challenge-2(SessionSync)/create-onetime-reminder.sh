#!/bin/bash
# One-time reminder: sends the reminder for one session at a chosen time, then deletes itself.
#   bash create-onetime-reminder.sh s2 "2026-12-17T11:15:00"
# The time is in the timezone below (India time by default).
set -e
export AWS_PAGER=""

SESSION_ID="$1"
WHEN="$2"
TZ_NAME="Asia/Kolkata"
REGION="ap-southeast-2"
FN="event-reminder-bot"
SCHED_ROLE="event-reminder-scheduler-role"

if [ -z "$SESSION_ID" ] || [ -z "$WHEN" ]; then
  echo "Usage: bash create-onetime-reminder.sh <session-id> \"YYYY-MM-DDTHH:MM:SS\""
  exit 1
fi

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
FN_ARN="arn:aws:lambda:$REGION:$ACCOUNT:function:$FN"

cat > target-once.json <<EOF
{
  "Arn": "$FN_ARN",
  "RoleArn": "arn:aws:iam::$ACCOUNT:role/$SCHED_ROLE",
  "Input": "{\"mode\":\"session\",\"session_id\":\"$SESSION_ID\"}"
}
EOF

aws scheduler create-schedule --name "one-time-reminder-$SESSION_ID" --region "$REGION" \
  --schedule-expression "at($WHEN)" --schedule-expression-timezone "$TZ_NAME" \
  --flexible-time-window Mode=OFF --action-after-completion DELETE \
  --target file://target-once.json
echo "One-time reminder for $SESSION_ID set at $WHEN ($TZ_NAME)."
