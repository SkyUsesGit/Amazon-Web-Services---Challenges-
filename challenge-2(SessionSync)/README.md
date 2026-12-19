# Event Reminder Bot (Final Product)

Attendees sign up for the halls they plan to visit and get an email 15 minutes before each session in those halls. Organizers manage the timetable and see attendee feedback from a staff page.

Everything runs in the AWS region **ap-southeast-2 (Sydney)**.

## Links

| What | Link | Who uses it |
|---|---|---|
| Staff console (timetable and feedback) | http://your-staff-site-bucket.s3-website-ap-southeast-2.amazonaws.com/ | Organizers, sign-in required |
| Attendee sign-up for reminders | http://your-staff-site-bucket.s3-website-ap-southeast-2.amazonaws.com/signup.html | Attendees |
| Session feedback form | http://your-staff-site-bucket.s3-website-ap-southeast-2.amazonaws.com/feedback.html | Attendees |

## How it works (simple terms)

- **Staff console:** organizers sign in, then add, edit or delete sessions and read the feedback summary. The timetable is stored in a database.
- **Sign-up:** attendees pick halls. For each hall, they get one confirmation email and confirm it. After that, they get reminders for that hall only.
- **Reminder bot:** a small program checks the timetable every 5 minutes. When a session starts within 15 minutes and has no reminder yet, it emails everyone subscribed to that session's hall.
- **Feedback:** attendees rate a session and can leave a comment. Each comment is marked positive, neutral or negative by a keyword check. This is not AI.

## What is running on AWS

| Part | Name | Simple job |
|---|---|---|
| Lambda (program) | `event-reminder-bot` | Sends reminders |
| Lambda (program) | `event-staff-api` | Staff timetable and feedback summary |
| Lambda (program) | `event-attendee-api` | Hall list, sign-up, session list, feedback |
| API Gateway | `YOUR-STAFF-API-ID` (staff, sign-in required) | Connects the staff page to its program |
| API Gateway | `YOUR-ATTENDEE-API-ID` (public, throttled) | Connects the sign-up and feedback pages to their program |
| DynamoDB table | `event-sessions` | The timetable |
| DynamoDB table | `event-feedback` | Feedback entries |
| SNS topic | `event-reminders` | Used for test messages only |
| SNS topics | `event-reminders-<hall>` (for example `event-reminders-hall-a`) | One email list per hall |
| EventBridge Scheduler | `event-reminder-check` (every 5 minutes) | Wakes the reminder bot |
| S3 bucket | `your-staff-site-bucket` | Hosts the three web pages |
| S3 bucket | `your-markers-bucket` | Stores "already reminded" markers |
| Cognito user pool | `event-staff` (`YOUR-USER-POOL-ID`) | Staff sign-in |
| CloudWatch log groups | `/aws/lambda/event-reminder-bot`, `/aws/lambda/event-staff-api`, `/aws/lambda/event-attendee-api` | Run history and errors |
| Budget | `event-demo-10-usd` | Emails when spending nears $10 a month |

Staff login: `your-staff-email@example.com` (password chosen by you on first sign-in).

## Before the event

1. Sign in to the staff console and replace the sample sessions with the real timetable (the three sample sessions are dated 17 Dec 2026, which has passed).
2. Check the sessions show the right hall names. Attendees can only pick halls that appear in the timetable.
3. Share the sign-up link and the feedback link with attendees.
4. Send a test email for the demo: `aws lambda invoke --function-name event-reminder-bot --region ap-southeast-2 --cli-binary-format raw-in-base64-out --payload fileb://test-event.json out.json`

## Known limits

- A session edited after its reminder has gone out will not get a second reminder.
- Signing up again with the same email does not change the halls already picked. Confirmed emails stay on their existing halls.
- Feedback labels are keyword-based. Real AI (Amazon Comprehend, Translate, Claude through Bedrock) is blocked on this AWS account by an organization policy.
- The sign-up and feedback pages are public, so anyone can submit them. Sign-ups are throttled, and each hall requires an email confirmation.
- Reminders can arrive up to 5 minutes early or late, because checks run every 5 minutes.

## Deleting everything after the event

Run these in PowerShell, after the event is over:

```powershell
aws scheduler delete-schedule --name event-reminder-check --region ap-southeast-2
aws lambda delete-function --function-name event-reminder-bot --region ap-southeast-2
aws lambda delete-function --function-name event-staff-api --region ap-southeast-2
aws lambda delete-function --function-name event-attendee-api --region ap-southeast-2
aws dynamodb delete-table --table-name event-sessions --region ap-southeast-2
aws dynamodb delete-table --table-name event-feedback --region ap-southeast-2
aws apigatewayv2 delete-api --api-id YOUR-STAFF-API-ID --region ap-southeast-2
aws apigatewayv2 delete-api --api-id YOUR-ATTENDEE-API-ID --region ap-southeast-2
aws s3 rm s3://your-staff-site-bucket --recursive --region ap-southeast-2
aws s3 rb s3://your-staff-site-bucket --region ap-southeast-2
aws s3 rm s3://your-markers-bucket --recursive --region ap-southeast-2
aws s3 rb s3://your-markers-bucket --region ap-southeast-2
aws cognito-idp delete-user-pool --user-pool-id YOUR-USER-POOL-ID --region ap-southeast-2
aws budgets delete-budget --account-id YOUR-ACCOUNT-ID --budget-name event-demo-10-usd
```

Delete the SNS topics and log groups from the AWS console (SNS → Topics, CloudWatch → Log groups) if you want them gone too. The IAM roles `event-reminder-bot-role`, `event-reminder-scheduler-role`, `event-staff-api-role` and `event-attendee-api-role` can be removed from the IAM console.
