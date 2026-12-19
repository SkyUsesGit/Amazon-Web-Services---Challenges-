# SessionSync: setup guide

This guide rebuilds SessionSync in an AWS account, region **ap-southeast-2 (Sydney)**. Run the commands in **AWS CloudShell** (the browser terminal in the AWS console), from a folder that holds this repository's `challenge-2` files.

Replace the placeholders before you run anything:

| Placeholder | Meaning | Example |
|---|---|---|
| `YOUR-ACCOUNT-ID` | Your 12-digit AWS account number | `123456789012` |
| `your-markers-bucket` | Private bucket for reminder memory (globally unique, lowercase) | `sessionsync-markers-yourname-2026` |
| `your-staff-site-bucket` | Bucket that hosts the web pages (globally unique, lowercase) | `sessionsync-site-yourname-2026` |
| `your-email@example.com` | Address that receives reminder test emails | your email |
| `your-staff-email@example.com` | Organizer login for the staff console | your email |

Set these in CloudShell first (replace the values in quotes):

```bash
export AWS_PAGER=""
export REGION="ap-southeast-2"
export ACC=$(aws sts get-caller-identity --query Account --output text)
export MARKERS="your-markers-bucket"
export SITE="your-staff-site-bucket"
```

## Step 1: Tables

```bash
aws dynamodb create-table --table-name event-sessions --region $REGION --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=id,AttributeType=S --key-schema AttributeName=id,KeyType=HASH
aws dynamodb create-table --table-name event-feedback --region $REGION --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=id,AttributeType=S --key-schema AttributeName=id,KeyType=HASH
```

Load the sample timetable (optional, you can also add sessions in the staff console later):

```bash
python3 -c "import json,subprocess; d=json.load(open('config/schedule.json'))
[subprocess.run(['aws','dynamodb','put-item','--table-name','event-sessions','--region','ap-southeast-2','--item',json.dumps({'id':{'S':s['id']},'name':{'S':s['name']},'hall':{'S':s['hall']},'start':{'S':s['start']}})],check=True) for s in d['sessions']]"
```

## Step 2: Base reminder setup

Open `deploy.sh`, set `BUCKET` to your markers bucket and `EMAIL` to your email, then run:

```bash
bash deploy.sh
```

This creates the markers bucket, the SNS topic `event-reminders`, the log group, the reminder role, the reminder Lambda and the 5-minute schedule. Confirm the email from AWS when it arrives.

Step 6 replaces the reminder code and settings that this script created.

## Step 3: Staff sign-in (Cognito)

```bash
POOL=$(aws cognito-idp create-user-pool --pool-name event-staff --region $REGION \
  --policies "PasswordPolicy={MinimumLength=8,RequireUppercase=true,RequireLowercase=true,RequireNumbers=true,RequireSymbols=false}" \
  --auto-verified-attributes email --username-attributes email \
  --admin-create-user-config AllowAdminCreateUserOnly=true --query UserPool.Id --output text)
CLIENT=$(aws cognito-idp create-user-pool-client --user-pool-id $POOL --client-name staff-console --region $REGION \
  --no-generate-secret --explicit-auth-flows ALLOW_USER_PASSWORD_AUTH ALLOW_USER_SRP_AUTH ALLOW_REFRESH_TOKEN_AUTH \
  --query UserPoolClient.ClientId --output text)
aws cognito-idp admin-create-user --user-pool-id $POOL --region $REGION --username your-staff-email@example.com \
  --user-attributes Name=email,Value=your-staff-email@example.com Name=email_verified,Value=true \
  --desired-delivery-mediums EMAIL
echo "POOL=$POOL CLIENT=$CLIENT"
```

Cognito emails a temporary password to the staff address. Save the `POOL` and `CLIENT` values; the web pages need them in step 8.

## Step 4: Staff program (Lambda)

```bash
aws iam create-role --role-name event-staff-api-role \
  --assume-role-policy-document file://iam/lambda-trust-policy.json
sed -e "s#YOUR-ACCOUNT-ID#$ACC#g" -e "s#ap-southeast-2#$REGION#g" iam/staff-role-policy.json > /tmp/staff-policy.json
aws iam put-role-policy --role-name event-staff-api-role --policy-name staff-least-privilege --policy-document file:///tmp/staff-policy.json
aws logs create-log-group --log-group-name /aws/lambda/event-staff-api --region $REGION
sleep 15
python3 -c "import zipfile; z=zipfile.ZipFile('/tmp/staff.zip','w'); z.write('lambda/staff_api.py','staff_api.py'); z.close()"
aws lambda create-function --region $REGION --function-name event-staff-api --runtime python3.13 \
  --handler staff_api.lambda_handler --role arn:aws:iam::$ACC:role/event-staff-api-role \
  --zip-file fileb:///tmp/staff.zip --timeout 10 --memory-size 256 \
  --environment "Variables={SESSIONS_TABLE=event-sessions,FEEDBACK_TABLE=event-feedback}"
```

## Step 5: Attendee program (Lambda)

First create the attendee role, then the function. The attendee policy needs the account ID and region filled in, as in step 4.

```bash
aws iam create-role --role-name event-attendee-api-role \
  --assume-role-policy-document file://iam/lambda-trust-policy.json
sed -e "s#YOUR-ACCOUNT-ID#$ACC#g" -e "s#ap-southeast-2#$REGION#g" iam/attendee-role-policy.json > /tmp/attendee-policy.json
aws iam put-role-policy --role-name event-attendee-api-role --policy-name attendee-least-privilege --policy-document file:///tmp/attendee-policy.json
aws logs create-log-group --log-group-name /aws/lambda/event-attendee-api --region $REGION
sleep 15
python3 -c "import zipfile; z=zipfile.ZipFile('/tmp/attendee.zip','w'); z.write('lambda/attendee_api.py','attendee_api.py'); z.close()"
aws lambda create-function --region $REGION --function-name event-attendee-api --runtime python3.13 \
  --handler attendee_api.lambda_handler --role arn:aws:iam::$ACC:role/event-attendee-api-role \
  --zip-file fileb:///tmp/attendee.zip --timeout 10 --memory-size 256 \
  --environment "Variables={SESSIONS_TABLE=event-sessions,FEEDBACK_TABLE=event-feedback}"
```

## Step 6: Reminder bot (update)

Use the permissions in `iam/lambda-role-policy.json`, then replace the code and settings from step 2:

```bash
sed -e "s#YOUR-ACCOUNT-ID#$ACC#g" -e "s#ap-southeast-2#$REGION#g" -e "s#your-markers-bucket#$MARKERS#g" iam/lambda-role-policy.json > /tmp/reminder-policy.json
aws iam put-role-policy --role-name event-reminder-bot-role --policy-name event-reminder-least-privilege --policy-document file:///tmp/reminder-policy.json
python3 -c "import zipfile; z=zipfile.ZipFile('/tmp/reminder.zip','w'); z.write('lambda/reminder_lambda.py','reminder_lambda.py'); z.close()"
aws lambda update-function-code --function-name event-reminder-bot --zip-file fileb:///tmp/reminder.zip --region $REGION
aws lambda wait function-updated-v2 --function-name event-reminder-bot --region $REGION
aws lambda update-function-configuration --function-name event-reminder-bot --region $REGION \
  --environment "Variables={SESSIONS_TABLE=event-sessions,MARKERS_BUCKET=$MARKERS,TOPIC_ARN=arn:aws:sns:$REGION:$ACC:event-reminders,REMIND_MINUTES=15}"
```

## Step 7: Public web addresses (API Gateway)

**Staff API** (sign-in required, so Cognito checks every request):

```bash
STAFF_API=$(aws apigatewayv2 create-api --name event-staff-api --protocol-type HTTP --region $REGION \
  --cors-configuration AllowOrigins=YOUR-SITE-URL,AllowMethods='GET,POST,PUT,DELETE,OPTIONS',AllowHeaders='authorization,content-type' \
  --query ApiId --output text)
AUTH=$(aws apigatewayv2 create-authorizer --api-id $STAFF_API --authorizer-type JWT \
  --identity-source '$request.header.Authorization' --name cognito-staff \
  --jwt-configuration Audience=$CLIENT,Issuer=https://cognito-idp.$REGION.amazonaws.com/$POOL \
  --region $REGION --query AuthorizerId --output text)
INT=$(aws apigatewayv2 create-integration --api-id $STAFF_API --integration-type AWS_PROXY \
  --integration-uri arn:aws:lambda:$REGION:$ACC:function:event-staff-api --payload-format-version 2.0 \
  --region $REGION --query IntegrationId --output text)
for RT in "GET /sessions" "POST /sessions" "PUT /sessions/{id}" "DELETE /sessions/{id}" "GET /feedback"; do
  aws apigatewayv2 create-route --api-id $STAFF_API --route-key "$RT" --target integrations/$INT \
    --authorization-type JWT --authorizer-id $AUTH --region $REGION
done
aws apigatewayv2 create-stage --api-id $STAFF_API --stage-name '$default' --auto-deploy --region $REGION
aws lambda add-permission --function-name event-staff-api --statement-id apigw-invoke --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:$REGION:$ACC:$STAFF_API/*/*" --region $REGION
echo "STAFF_API=$STAFF_API"
```

**Attendee API** (public, throttled):

```bash
ATT_API=$(aws apigatewayv2 create-api --name event-attendee-api --protocol-type HTTP --region $REGION \
  --cors-configuration AllowOrigins=YOUR-SITE-URL,AllowMethods='GET,POST,OPTIONS',AllowHeaders='content-type' \
  --query ApiId --output text)
INT2=$(aws apigatewayv2 create-integration --api-id $ATT_API --integration-type AWS_PROXY \
  --integration-uri arn:aws:lambda:$REGION:$ACC:function:event-attendee-api --payload-format-version 2.0 \
  --region $REGION --query IntegrationId --output text)
for RT in "GET /halls" "GET /sessions" "POST /subscribe" "POST /feedback"; do
  aws apigatewayv2 create-route --api-id $ATT_API --route-key "$RT" --target integrations/$INT2 --region $REGION
done
aws apigatewayv2 create-stage --api-id $ATT_API --stage-name '$default' --auto-deploy \
  --default-route-settings ThrottlingBurstLimit=10,ThrottlingRateLimit=5 --region $REGION
aws lambda add-permission --function-name event-attendee-api --statement-id apigw-invoke --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:$REGION:$ACC:$ATT_API/*/*" --region $REGION
echo "ATT_API=$ATT_API"
```

Replace `YOUR-SITE-URL` with the staff site address from step 8 (for example `http://your-staff-site-bucket.s3-website-ap-southeast-2.amazonaws.com`) before running these two blocks, or set it afterwards with `aws apigatewayv2 update-api`.

## Step 8: Web pages

1. In `web/staff.html`, set `apiUrl` to `https://<STAFF_API>.execute-api.ap-southeast-2.amazonaws.com`, `clientId` to `$CLIENT`, and in the pool region check that it is `ap-southeast-2`.
2. In `web/signup.html` and `web/feedback.html`, set `API_URL` to `https://<ATT_API>.execute-api.ap-southeast-2.amazonaws.com`.
3. Create the site bucket, turn on website hosting, and allow public reading of the three pages only:

```bash
aws s3api create-bucket --bucket $SITE --region $REGION --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket $SITE --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=false,RestrictPublicBuckets=false
aws s3api put-bucket-website --bucket $SITE --website-configuration '{"IndexDocument":{"Suffix":"index.html"}}'
aws s3api put-bucket-policy --bucket $SITE --policy "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Sid\":\"PublicReadPagesOnly\",\"Effect\":\"Allow\",\"Principal\":\"*\",\"Action\":\"s3:GetObject\",\"Resource\":[\"arn:aws:s3:::$SITE/index.html\",\"arn:aws:s3:::$SITE/signup.html\",\"arn:aws:s3:::$SITE/feedback.html\"]}]}"
aws s3 cp web/staff.html s3://$SITE/index.html --content-type text/html
aws s3 cp web/signup.html s3://$SITE/signup.html --content-type text/html
aws s3 cp web/feedback.html s3://$SITE/feedback.html --content-type text/html
```

The staff console is `http://<SITE>.s3-website-ap-southeast-2.amazonaws.com/`.

## Step 9: Spending alert

Edit the email in `budget-notifications.json` (create this file with your email and the 80% and 100% alerts from the handover notes), then:

```bash
aws budgets create-budget --account-id $ACC --budget '{"BudgetName":"event-demo-10-usd","BudgetLimit":{"Amount":"10","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST"}' --notifications-with-subscribers file://budget-notifications.json
```

## Step 10: Check it works

1. Open the staff console and sign in with the staff email. Choose a new password when asked.
2. Add a session, edit it, then delete it.
3. Open the sign-up page, pick a hall, and confirm the email for it.
4. Open the feedback page, send a rating, and check it appears in the staff console.
5. Send a test reminder: `aws lambda invoke --function-name event-reminder-bot --cli-binary-format raw-in-base64-out --payload '{"mode":"test"}' --region $REGION out.json`

## Notes

- The offline tests run without AWS: `python -m unittest discover -s tests -v`.
- Real AI (Comprehend, Translate, Bedrock) was blocked on the account where this was built, so the feedback labels use a keyword check.
- Clean up with the commands in `README.md`.
- This guide was written from the commands that built the working system. It has not been run from scratch in a new account, so expect to fix small things on the first run.
