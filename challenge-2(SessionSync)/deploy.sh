#!/bin/bash
# Deploys the event reminder bot: S3 schedule, SNS email topic, Lambda, and a
# recurring EventBridge Scheduler job that checks for reminders every 5 minutes.
# Run in AWS CloudShell, or in Git Bash with the AWS CLI logged in.
#   bash deploy.sh
set -e
export AWS_PAGER=""

# ---- Edit these three lines ----
BUCKET="your-markers-bucket"   # lowercase, globally unique
EMAIL="your-email@example.com"  # the reminder recipient
REGION="ap-southeast-2"
# --------------------------------

FN="event-reminder-bot"
LOG_GROUP="/aws/lambda/$FN"
ROLE="event-reminder-bot-role"
SCHED_ROLE="event-reminder-scheduler-role"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
PY=$(command -v python3 || command -v python)
echo "Account: $ACCOUNT  Region: $REGION  Bucket: $BUCKET"

# 1) Private bucket with the schedule file
aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3 cp config/schedule.json "s3://$BUCKET/schedule.json" --region "$REGION"

# 2) SNS topic that emails students. Each subscriber must click the confirmation link.
TOPIC_ARN=$(aws sns create-topic --name event-reminders --region "$REGION" --query TopicArn --output text)
aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email \
  --notification-endpoint "$EMAIL" --region "$REGION" > /dev/null
echo "Check $EMAIL and click 'Confirm subscription' in the AWS email."

# 3) Log group first (the role is not allowed to create it)
aws logs create-log-group --log-group-name "$LOG_GROUP" --region "$REGION" 2>/dev/null || true

# 4) Least-privilege Lambda role
aws iam create-role --role-name "$ROLE" --assume-role-policy-document file://iam/lambda-trust-policy.json > /dev/null
sed -e "s#REPLACE_BUCKET#$BUCKET#g" -e "s#REPLACE_SCHEDULE_KEY#schedule.json#g" \
    -e "s#REPLACE_TOPIC_ARN#$TOPIC_ARN#g" -e "s#REPLACE_REGION#$REGION#g" \
    -e "s#REPLACE_ACCOUNT_ID#$ACCOUNT#g" -e "s#REPLACE_FUNCTION#$FN#g" \
    iam/lambda-role-policy.json > role-policy.json
aws iam put-role-policy --role-name "$ROLE" --policy-name event-reminder-least-privilege \
  --policy-document file://role-policy.json
echo "Waiting for IAM to propagate..."; sleep 15

# 5) Package and create the Lambda
(cd lambda && "$PY" -c "import zipfile; z=zipfile.ZipFile('../reminder.zip','w'); z.write('reminder_lambda.py'); z.close()")
aws lambda create-function --region "$REGION" --function-name "$FN" \
  --runtime python3.13 --handler reminder_lambda.lambda_handler \
  --role "arn:aws:iam::$ACCOUNT:role/$ROLE" --zip-file fileb://reminder.zip \
  --timeout 20 --memory-size 256 \
  --environment "Variables={SCHEDULE_BUCKET=$BUCKET,SCHEDULE_KEY=schedule.json,TOPIC_ARN=$TOPIC_ARN,REMIND_MINUTES=15}"
aws lambda wait function-active-v2 --function-name "$FN" --region "$REGION"
FN_ARN=$(aws lambda get-function --function-name "$FN" --region "$REGION" --query Configuration.FunctionArn --output text)

# 6) Role that EventBridge Scheduler uses to call the Lambda (only this function)
aws iam create-role --role-name "$SCHED_ROLE" --assume-role-policy-document file://iam/scheduler-trust-policy.json > /dev/null
sed -e "s#REPLACE_FUNCTION_ARN#$FN_ARN#g" iam/scheduler-role-policy.json > sched-policy.json
aws iam put-role-policy --role-name "$SCHED_ROLE" --policy-name invoke-reminder-function \
  --policy-document file://sched-policy.json
echo "Waiting for IAM to propagate..."; sleep 15

# 7) Recurring schedule: check for reminders every 5 minutes
cat > target-check.json <<EOF
{
  "Arn": "$FN_ARN",
  "RoleArn": "arn:aws:iam::$ACCOUNT:role/$SCHED_ROLE",
  "Input": "{\"mode\":\"check\"}"
}
EOF
aws scheduler create-schedule --name event-reminder-check --region "$REGION" \
  --schedule-expression "rate(5 minutes)" --flexible-time-window Mode=OFF \
  --target file://target-check.json > /dev/null

echo ""
echo "=== Deployed ==="
echo "Test email: aws lambda invoke --function-name $FN --payload '{\"mode\":\"test\"}' --cli-binary-format raw-in-base64-out out.json"
echo "Schedule file lives at s3://$BUCKET/schedule.json (edit it to change sessions)."
