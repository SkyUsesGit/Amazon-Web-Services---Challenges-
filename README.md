# Amazon Web Services Challenges

My solutions to AWS challenges and hackathons, built during the AWS Build Zone at IIT Bombay Techfest 2026.

Each challenge has its own folder with the code, deployment steps, and a written report.

## Challenges

| # | Challenge | Services | Status |
|---|-----------|----------|--------|
| 1 | [Talking Announcements with Amazon Polly](challenge-1/) | Polly, Lambda, S3, IAM | Built; live backend waiting on account verification |
| 2 | [Event Reminder Bot](challenge-2/) | Lambda, S3, SNS, EventBridge Scheduler, IAM, CloudWatch Logs | Built and deployed; live email test sent |
| 3 | [SessionSync](challenge-2/) | Lambda, API Gateway, DynamoDB, S3, SNS, Cognito, EventBridge Scheduler, IAM, CloudWatch Logs | Built and deployed: staff console, hall sign-up, reminders and feedback |

## Repository layout

```
Amazon-Web-services-challenges/
├── challenge-1/          # Talking announcements (Polly, Lambda, S3)
│   ├── README.md         # Challenge overview and quick start
│   ├── Challenge-1-Report.docx
│   └── polly-announcements/
├── challenge-2/          # Event reminder bot and SessionSync (Lambda, S3, SNS, DynamoDB, API Gateway)
│   ├── README.md         # Overview, links and cleanup
│   ├── SETUP.md          # Step-by-step rebuild guide
│   ├── SessionSync-Technical-Report.pdf
│   ├── Challenge-2-Report.docx
│   ├── lambda/           # Reminder, staff and attendee programs (Python)
│   ├── web/              # Staff console, sign-up and feedback pages
│   ├── iam/              # Least-privilege permission policies
│   └── tests/            # Offline tests, no AWS account needed
└── README.md             # This file
```

## Tools used
- AWS CLI
- AWS CloudShell
- Python 3.13 and boto3
- GitHub CLI

## Security
- No access keys or account IDs are stored in this repository.
- Use `aws login` or AWS CloudShell instead of storing credentials.
- Replace placeholders such as `YOUR-ACCOUNT-ID`, `your-markers-bucket`, `YOUR-STAFF-API-ID` and `your-email@example.com` before deploying.

## Author
Akash Kumar Maurya
