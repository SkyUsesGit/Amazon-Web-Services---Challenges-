"""
Runs the real Lambda handler on this PC using your AWS CLI login, and prints the exact error.
    python tests\run_live_once.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lambda"))

# Borrow the CLI login's temporary credentials.
out = subprocess.run(
    ["aws", "configure", "export-credentials", "--format", "env-no-export"],
    capture_output=True, text=True, shell=True,
)
for line in out.stdout.splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        os.environ[k.strip()] = v.strip()
if "AWS_ACCESS_KEY_ID" not in os.environ:
    print("Could not read CLI credentials:", out.stdout, out.stderr)
    sys.exit(1)

os.environ["AWS_REGION"] = "ap-southeast-2"
os.environ["BUCKET_NAME"] = "your-bucket-name"

import logging
logging.basicConfig(level=logging.INFO)

import lambda_function as fn  # noqa: E402

event = {"body": json.dumps({"text": "Testing one two three", "language": "en"})}
print(fn.lambda_handler(event, None))
