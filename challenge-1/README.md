# Talking Announcements with Amazon Polly

Type a message in English or Hindi, press **Create audio**, and get an MP3 to play over the PA. Built for the AWS Build Zone challenge at IIT Bombay Techfest 2026.

## What it does
- Turns text into speech using **Amazon Polly** (Kajal neural voice, with Aditi as a backup)
- Detects Hindi automatically, or lets volunteers pick English or Hindi
- Slow mode for noisy halls (SSML speaking rate 85%)
- Saves each MP3 to a private **Amazon S3** bucket and returns a link that works for 10 minutes
- Deletes files after one day with an S3 lifecycle rule

## How it's built
- **AWS Lambda** (Python 3.13) behind a public Function URL
- **Amazon S3** for audio files, with a 1-day cleanup rule
- **IAM** role with least-privilege permissions
- A plain HTML, CSS and JavaScript page for volunteers

## Quick start
1. Replace `your-bucket-name` in `cloudshell/deploy.sh` with a unique, lowercase bucket name.
2. Run `deploy.sh` in AWS CloudShell (or Git Bash with the AWS CLI logged in).
3. Paste the Function URL it prints into `DEFAULT_API_URL` in `web/index.html`.
4. Open the page and make an announcement.

## Run the tests
```bash
cd polly-announcements
python -m unittest discover -s tests -v
```
The 8 offline tests use stubs, so no AWS account is needed.

## Notes
- Never commit AWS access keys. Use `aws login` or CloudShell.
- The full write-up, including challenges and fixes, is in [Challenge-1-Report.docx](Challenge-1-Report.docx).
