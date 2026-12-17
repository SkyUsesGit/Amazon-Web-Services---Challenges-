# Amazon Web Services Challenges

My solutions to AWS challenges and hackathons, built during the AWS Build Zone at IIT Bombay Techfest 2026.

Each challenge has its own folder with the code, deployment steps, and a written report.

## Challenges

| # | Challenge | Services | Status |
|---|-----------|----------|--------|
| 1 | [Talking Announcements with Amazon Polly](challenge-1/) | Polly, Lambda, S3, IAM | Built; live backend waiting on account verification |

## Repository layout

```
Amazon-Web-services-challenges/
├── challenge-1/          # Talking announcements (Polly, Lambda, S3)
│   ├── README.md         # Challenge overview and quick start
│   ├── Challenge-1-Report.docx
│   └── polly-announcements/
└── README.md             # This file
```

## Tools used
- AWS CLI and AWS SAM CLI
- AWS CloudShell
- Python 3.13 and boto3
- GitHub CLI

## Security
- No access keys or account IDs are stored in this repository.
- Use `aws login` or AWS CloudShell instead of storing credentials.
- Replace placeholders such as `your-bucket-name` and `YOUR-FUNCTION-URL` before deploying.

## Author
Akash Kumar Maurya
