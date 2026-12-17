#!/bin/bash
# Deploys the Talking Announcements backend from AWS CloudShell.
# Edit BUCKET below (must be globally unique), upload the 4 files in this folder
# plus deploy.sh to CloudShell, then run:  bash deploy.sh
set -e

REGION="ap-southeast-2"
BUCKET="your-bucket-name"   # <-- change this
ROLE="polly-announcements-role"
FN="polly-announcements"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
echo "Account: $ACCOUNT  Region: $REGION  Bucket: $BUCKET"

# 1) Private S3 bucket (no public access) + 1-day cleanup rule
aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" \
  --lifecycle-configuration file://lifecycle.json

# 2) Least-privilege IAM role for the Lambda
sed -e "s/REPLACE_BUCKET_NAME/$BUCKET/" -e "s/REPLACE_REGION/$REGION/" \
    -e "s/REPLACE_ACCOUNT_ID/$ACCOUNT/" lambda-role-policy.json > role-policy.json
aws iam create-role --role-name "$ROLE" --assume-role-policy-document file://lambda-trust-policy.json
aws iam put-role-policy --role-name "$ROLE" --policy-name polly-announcements-least-privilege \
  --policy-document file://role-policy.json
echo "Waiting for IAM role to propagate..."; sleep 15

# 3) Lambda function (15 s timeout, 256 MB, settings as environment variables)
aws lambda create-function --region "$REGION" --function-name "$FN" \
  --runtime python3.13 --handler lambda_function.lambda_handler \
  --role "arn:aws:iam::$ACCOUNT:role/$ROLE" --zip-file fileb://lambda.zip \
  --timeout 15 --memory-size 256 \
  --environment "Variables={BUCKET_NAME=$BUCKET,LINK_EXPIRY_SEC=600,MAX_CHARS=3000}"
aws lambda wait function-active-v2 --function-name "$FN"

# 4) Public Function URL (auth NONE) with CORS so the web page can call it
aws lambda create-function-url-config --function-name "$FN" --auth-type NONE \
  --cors '{"AllowOrigins":["*"],"AllowMethods":["POST"],"AllowHeaders":["content-type"]}'
aws lambda add-permission --function-name "$FN" --statement-id public-function-url \
  --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE

# 5) Cost guard: cap concurrent runs at 5 (skip this line if AWS says the quota is too low)
aws lambda put-function-concurrency --function-name "$FN" --reserved-concurrent-executions 5 || \
  echo "Skipped reserved concurrency (new accounts may need a quota increase first)."

echo ""
echo "=== YOUR FUNCTION URL (paste into web/index.html) ==="
aws lambda get-function-url-config --function-name "$FN" --query FunctionUrl --output text
