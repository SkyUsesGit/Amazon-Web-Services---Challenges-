# Challenge 1: Talking Announcements with Amazon Polly

Volunteers type a message in English or Hindi, press **Create audio**, and get an MP3 to play on the PA.
Built for the AWS Build Zone challenge at IIT Bombay Techfest 2026.

- Full write-up: [Challenge-1-Report.docx](Challenge-1-Report.docx)
- Code and deployment: [polly-announcements/](polly-announcements/) (see its [README](polly-announcements/README.md))

## What it uses
- Amazon Polly (Kajal neural, Aditi standard fallback)
- AWS Lambda with a Function URL (Python 3.13)
- Amazon S3 (private bucket, 1-day lifecycle rule)
- IAM least-privilege role
- Plain HTML, CSS and JavaScript for the page

## Before you deploy
This repository has placeholders instead of real values:
- `your-bucket-name`: choose a unique, lowercase S3 bucket name in `cloudshell/deploy.sh`.
- `YOUR-FUNCTION-URL`: paste the URL printed by `deploy.sh` into `web/index.html`.

Never commit access keys. Use `aws login` or AWS CloudShell.

## Tests
```powershell
cd polly-announcements
python -m unittest discover -s tests -v
```
The 8 offline tests use stubs and need no AWS account.

## Status
The live backend is blocked until the AWS account verification finishes: Polly is denied for the Lambda role by an AWS Organizations policy. See section 4 of the report.
