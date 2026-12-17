#!/bin/bash
# Finishes deploy.sh after the bucket, role and Lambda were already created.
export AWS_PAGER=""
set -e

REGION="ap-southeast-2"
FN="polly-announcements"

echo "Waiting for the Lambda to become active..."
aws lambda wait function-active-v2 --function-name "$FN" --region "$REGION"

echo "Creating the public Function URL..."
aws lambda create-function-url-config --region "$REGION" --function-name "$FN" --auth-type NONE \
  --cors '{"AllowOrigins":["*"],"AllowMethods":["POST"],"AllowHeaders":["content-type"]}' > /dev/null

aws lambda add-permission --region "$REGION" --function-name "$FN" --statement-id public-function-url \
  --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE > /dev/null

aws lambda put-function-concurrency --region "$REGION" --function-name "$FN" \
  --reserved-concurrent-executions 5 > /dev/null || \
  echo "Skipped reserved concurrency (quota too low for a new account)."

echo ""
echo "=== YOUR FUNCTION URL (paste into web/index.html) ==="
aws lambda get-function-url-config --region "$REGION" --function-name "$FN" --query FunctionUrl --output text
