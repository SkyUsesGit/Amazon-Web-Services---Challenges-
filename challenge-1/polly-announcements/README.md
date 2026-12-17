# Talking Announcements (Amazon Polly)

Volunteers type a message in English or Hindi, press **Make MP3**, and get a link that plays on the PA.

```
Browser (web/index.html)
   │  POST {text, language, slow}
   ▼
Lambda Function URL  ──►  Lambda (lambda/lambda_function.py)
                              │ 1. Amazon Polly: Kajal (neural) → Aditi (standard) fallback
                              │ 2. Save MP3 to S3 under announcements/
                              │ 3. Return a pre-signed link valid for 10 minutes
                              ▼
                          S3 bucket (auto-deletes files after 1 day)
```

## Folder map

| Path | What it is |
|---|---|
| `lambda/lambda_function.py` | The backend: text → MP3 → S3 → link |
| `web/index.html` | The volunteer page (one file, no build step) |
| `iam/lambda-trust-policy.json` | Lets Lambda use the role |
| `iam/lambda-role-policy.json` | Least-privilege permissions (only Polly, one S3 folder, its own logs) |
| `s3/lifecycle.json` | Deletes `announcements/*` after 1 day |
| `tests/test_lambda_offline.py` | 8 offline tests (no AWS needed) |

## Requirements from the challenge, and where they are met

| Requirement | Where |
|---|---|
| English + Hindi MP3s | `_pick_language_code` (Devanagari → hi-IN, else en-IN, or chosen in the page) |
| Kajal neural voice | `PRIMARY_VOICE`, `PRIMARY_ENGINE` |
| Fall back to Aditi standard | `except ClientError` block in `lambda_handler` |
| Save to S3, return pre-signed URL (10 min) | `put_object` + `generate_presigned_url(ExpiresIn=600)` |
| Least-privilege IAM | `iam/lambda-role-policy.json` (voice condition, one S3 prefix, one log group) |
| Stretch: slow mode, SSML prosody 85% | `_synthesize` with `TextType="ssml"` and `<prosody rate="85%">` |
| Cleanup commands | Section "Cleanup" below + the S3 lifecycle rule |

## Run the offline tests

```powershell
cd "D:\AI Video Editor\AWS\polly-announcements"
python -m unittest discover -s tests -v
```

All 8 tests should say `ok`. They use fake Polly/S3 responses, so they cost nothing.

## Hosting on AWS (after you approve the design)

Everything is in the AWS Console (ap-south-1 = Mumbai region, closest to you). Do not paste your access keys into chat. Use AWS CloudShell (the terminal icon in the top bar of the console), which is already logged in as you.

1. **Check Polly voices.** Console → search *Polly* → Voices. Confirm **Kajal** shows *Neural* for `en-IN` and `hi-IN`. If Kajal is not listed in Mumbai, change the region to one that has it; the code still works because it falls back to Aditi.
2. **Create the S3 bucket** (for MP3s): S3 → Create bucket → name `fest-announce-<yourname>-<4 digits>` → keep **Block all public access ON** (the links are pre-signed, so the bucket stays private).
3. **Add the 1-day cleanup rule:** bucket → Management → Lifecycle rules → Create → prefix `announcements/` → Expire current versions after 1 day.
4. **Create the IAM role:** IAM → Roles → Create role → AWS service → Lambda → name `polly-announcements-role`. Then Create inline policy → JSON → paste `iam/lambda-role-policy.json` with these replacements:
   - `REPLACE_BUCKET_NAME` → your bucket name
   - `REPLACE_REGION` → `ap-south-1`
   - `REPLACE_ACCOUNT_ID` → your 12-digit account number (top-right menu)
   - Name the policy `polly-announcements-least-privilege`.
5. **Zip the code** on your PC:
   ```powershell
   cd "D:\AI Video Editor\AWS\polly-announcements\lambda"
   Compress-Archive -Path lambda_function.py -DestinationPath ..\lambda.zip -Force
   ```
6. **Create the Lambda:** Lambda → Create function → Author from scratch → name `polly-announcements` → Python 3.13 (or newest) → Execution role: *Use an existing role* → `polly-announcements-role`. Then Upload from → `.zip file` → pick `lambda.zip`.
   - Configuration → General → Timeout **15 seconds**, Memory **256 MB**.
   - Configuration → Environment variables: `BUCKET_NAME` = your bucket, `LINK_EXPIRY_SEC` = `600`, `MAX_CHARS` = `3000`.
   - Handler stays `lambda_function.lambda_handler`.
7. **Test the Lambda:** Test tab → new event → `{"body": "{\"text\":\"Testing one two three\",\"language\":\"en\"}"}` → Test. You should see `statusCode 200` and a `url`. Open the URL in a browser: the MP3 plays.
8. **Create the public Function URL:** Configuration → Function URL → Create → Auth type **NONE** → CORS: Allow origin `*`, Allowed methods `POST`, Allowed headers `content-type`. Copy the URL.
9. **Protect your credits:** Configuration → Concurrency → Reserved concurrency = `5` (stops a flood of requests from running up cost). Also Billing → Budgets → create a $5 monthly budget with an email alert.
10. **Host the page with AWS Amplify:** Amplify → Host web app → Deploy without Git → drag the `web` folder (after pasting your Function URL into `DEFAULT_API_URL` in `web/index.html`, or type it in the page's setup box). Amplify gives you an HTTPS link to share with volunteers.
11. **End-to-end check:** open the Amplify link, type English and Hindi text, press Make MP3, play it. Try slow mode too.

## Cleanup (when the fest is over)

Run these in CloudShell (or your PC after `aws configure`). Replace the placeholder names.

```powershell
aws lambda delete-function-url-config --function-name polly-announcements
aws lambda delete-function --function-name polly-announcements
aws s3 rm s3://YOUR-BUCKET-NAME --recursive
aws s3 rb s3://YOUR-BUCKET-NAME
aws iam delete-role-policy --role-name polly-announcements-role --policy-name polly-announcements-least-privilege
aws iam delete-role --role-name polly-announcements-role
aws logs delete-log-group --log-group-name /aws/lambda/polly-announcements
```

Then delete the Amplify app: Amplify → your app → Actions → Delete app.

## Known limits (good to mention in the demo)

- The Function URL is public (anyone with the link can make MP3s). Reserved concurrency and the 3000-character limit keep cost small. For a real deployment, put Amazon Cognito or an API key in front.
- Lyrics and signage are not part of this; only speech.
- Pre-signed links expire after 10 minutes by design; the MP3 file itself is deleted after 1 day.
