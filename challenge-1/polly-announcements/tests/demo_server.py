"""
Local demo: serves the volunteer page and runs the real Lambda code on this PC,
using your AWS CLI login (Polly is blocked for the Lambda role until AWS verification finishes).

    python tests\demo_server.py
    then open http://localhost:8080 in your browser
"""
import os
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "lambda"))

# Borrow the CLI login's temporary credentials.
creds = subprocess.run(
    ["aws", "configure", "export-credentials", "--format", "env-no-export"],
    capture_output=True, text=True, shell=True,
)
for line in creds.stdout.splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        os.environ[k.strip()] = v.strip()
if "AWS_ACCESS_KEY_ID" not in os.environ:
    print("Could not read CLI credentials. Run 'aws login --region ap-southeast-2' first.")
    sys.exit(1)

os.environ["AWS_REGION"] = "ap-southeast-2"
os.environ["BUCKET_NAME"] = "your-bucket-name"

import lambda_function as fn  # noqa: E402

PAGE = os.path.join(ROOT, "web", "index.html")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        # Serve the real page, but point it at this local /api instead of the Lambda URL.
        html = open(PAGE, encoding="utf-8").read()
        html = re.sub(r'const DEFAULT_API_URL = "[^"]*";', 'const DEFAULT_API_URL = "/api";', html)
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        result = fn.lambda_handler({"body": raw, "isBase64Encoded": False}, None)
        body = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("Demo running at http://localhost:8080  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
