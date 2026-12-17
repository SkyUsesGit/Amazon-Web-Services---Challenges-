# Event Reminder Bot (AWS)

Students miss sessions when the schedule changes. This bot sends an email reminder before each session starts. The schedule lives in one file in S3, so changing it takes effect at once, with no redeploy.

## How it works

```
schedule.json (S3)  ◄── read ──  Lambda: event-reminder-bot  ── publish ──► SNS topic ──► email
                                      ▲
EventBridge Scheduler ────────────────┘
  • recurring: every 5 minutes, mode "check"   (reminds for the next session in the next 15 min)
  • one-time:  at a chosen time, mode "session" (reminds for one session)
```

- Only the next upcoming session is reminded, and each session is reminded once (markers in `reminded/` in S3).
- Each session's start time must include a UTC offset, for example `+05:30`.

- Full write-up: [Challenge-2-Report.docx](Challenge-2-Report.docx)

## What each AWS service does

| Service | Simple job in this project |
|---|---|
| Amazon S3 | Cloud storage: holds the timetable file and the "already reminded" markers |
| AWS Lambda | Runs the Python reminder script only when it is called |
| Amazon EventBridge Scheduler | Alarm clock: wakes the Lambda every 5 minutes |
| Amazon SNS | Sends the email to all confirmed subscribers |
| AWS IAM | Permissions: each part can do only what it needs |
| CloudWatch Logs | The program's diary, used to check runs and errors |
| AWS CLI | Creates everything from scripts in PowerShell or a terminal |

## Files

| Path | Purpose |
|---|---|
| `lambda/reminder_lambda.py` | The reminder logic |
| `config/schedule.json` | Sample schedule (uploaded to S3 by `deploy.sh`) |
| `iam/` | Least-privilege trust and permission policies |
| `deploy.sh` | Creates everything: S3, SNS, Lambda, IAM, recurring schedule |
| `create-onetime-reminder.sh` | Creates a one-time reminder for one session |
| `tests/test_reminder_offline.py` | 9 offline tests (no AWS needed) |
| `test-event.json` | Payload for the test email (`{"mode": "test"}`) |

## Deploy (AWS CloudShell or Git Bash with the CLI logged in)

1. In `deploy.sh`, set `BUCKET` (lowercase, unique) and `EMAIL`.
2. Run `bash deploy.sh`.
3. Open the confirmation email from AWS and click **Confirm subscription**. No reminders arrive until you do.
4. Test: `aws lambda invoke --function-name event-reminder-bot --cli-binary-format raw-in-base64-out --payload fileb://test-event.json out.json` (with `test-event.json` containing `{"mode": "test"}`).

## Change the schedule

Edit `config/schedule.json` and upload it:

```bash
aws s3 cp config/schedule.json s3://YOUR-BUCKET/schedule.json
```

## One-time reminder

```bash
bash create-onetime-reminder.sh s2 "2026-12-17T11:15:00"
```

It sends the reminder for session `s2` at that time (India time), then deletes itself.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

## Cleanup

Run these after the event (replace the names if you changed them):

```bash
aws scheduler delete-schedule --name event-reminder-check
aws scheduler delete-schedule --name one-time-reminder-s2
aws lambda delete-function --function-name event-reminder-bot
aws sns delete-topic --topic-arn YOUR-TOPIC-ARN
aws s3 rm s3://YOUR-BUCKET --recursive
aws s3 rb s3://YOUR-BUCKET
aws iam delete-role-policy --role-name event-reminder-bot-role --policy-name event-reminder-least-privilege
aws iam delete-role --role-name event-reminder-bot-role
aws iam delete-role-policy --role-name event-reminder-scheduler-role --policy-name invoke-reminder-function
aws iam delete-role --role-name event-reminder-scheduler-role
aws logs delete-log-group --log-group-name /aws/lambda/event-reminder-bot
```

## Notes
- Emails go only to confirmed subscribers.
- The reminder window is 15 minutes, checked every 5 minutes, so a reminder can arrive up to 5 minutes early or late.
- Never commit AWS keys. Use `aws login` or CloudShell.
