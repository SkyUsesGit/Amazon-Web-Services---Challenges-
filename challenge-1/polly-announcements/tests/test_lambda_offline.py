"""
Offline tests: no AWS account needed. Polly and S3 are replaced with botocore Stubbers.

Run from the project folder:
    python -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import unittest
from unittest import mock

os.environ["BUCKET_NAME"] = "test-bucket"
os.environ["AWS_DEFAULT_REGION"] = "ap-south-1"
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda"))

import lambda_function as fn  # noqa: E402
from botocore.stub import Stubber, ANY  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402

FAKE_MP3 = b"ID3fake-mp3-bytes"


def event(body):
    return {"body": json.dumps(body), "isBase64Encoded": False}


class LambdaTests(unittest.TestCase):
    def setUp(self):
        self.polly_stub = Stubber(fn.polly)
        self.s3_stub = Stubber(fn.s3)
        self.polly_stub.activate()
        self.s3_stub.activate()

    def tearDown(self):
        self.polly_stub.deactivate()
        self.s3_stub.deactivate()

    def _expect_save(self):
        self.s3_stub.add_response(
            "put_object",
            {},
            {"Bucket": "test-bucket", "Key": ANY, "Body": FAKE_MP3, "ContentType": "audio/mpeg"},
        )

    def test_english_uses_kajal_neural(self):
        self.polly_stub.add_response(
            "synthesize_speech",
            {"AudioStream": io.BytesIO(FAKE_MP3)},
            {"OutputFormat": "mp3", "Text": "Lunch is at one", "VoiceId": "Kajal",
             "Engine": "neural", "LanguageCode": "en-IN"},
        )
        self._expect_save()
        res = fn.lambda_handler(event({"text": "Lunch is at one"}), None)
        body = json.loads(res["body"])
        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(body["voice"], "Kajal")
        self.assertEqual(body["engine"], "neural")
        self.assertEqual(body["language"], "en-IN")
        self.assertEqual(body["expiresInSeconds"], 600)
        self.assertIn("test-bucket", body["url"])
        self.assertIn("announcements/", body["url"])
        self.polly_stub.assert_no_pending_responses()
        self.s3_stub.assert_no_pending_responses()

    def test_devanagari_auto_detects_hindi(self):
        self.polly_stub.add_response(
            "synthesize_speech",
            {"AudioStream": io.BytesIO(FAKE_MP3)},
            {"OutputFormat": "mp3", "Text": "कृपया ध्यान दें", "VoiceId": "Kajal",
             "Engine": "neural", "LanguageCode": "hi-IN"},
        )
        self._expect_save()
        res = fn.lambda_handler(event({"text": "कृपया ध्यान दें", "language": "auto"}), None)
        self.assertEqual(json.loads(res["body"])["language"], "hi-IN")

    def test_slow_mode_wraps_ssml_prosody_85_percent(self):
        self.polly_stub.add_response(
            "synthesize_speech",
            {"AudioStream": io.BytesIO(FAKE_MP3)},
            {"OutputFormat": "mp3", "TextType": "ssml",
             "Text": '<speak><prosody rate="85%">A &amp; B &lt;now&gt;</prosody></speak>',
             "VoiceId": "Kajal", "Engine": "neural", "LanguageCode": "en-IN"},
        )
        self._expect_save()
        res = fn.lambda_handler(event({"text": "A & B <now>", "slow": True}), None)
        self.assertTrue(json.loads(res["body"])["slow"])

    def test_neural_failure_falls_back_to_aditi_standard(self):
        self.polly_stub.add_client_error("synthesize_speech", service_error_code="ValidationException")
        self.polly_stub.add_response(
            "synthesize_speech",
            {"AudioStream": io.BytesIO(FAKE_MP3)},
            {"OutputFormat": "mp3", "Text": "Hello", "VoiceId": "Aditi",
             "Engine": "standard", "LanguageCode": "en-IN"},
        )
        self._expect_save()
        res = fn.lambda_handler(event({"text": "Hello"}), None)
        body = json.loads(res["body"])
        self.assertEqual(body["voice"], "Aditi")
        self.assertEqual(body["engine"], "standard")

    def test_empty_text_is_rejected(self):
        res = fn.lambda_handler(event({"text": "   "}), None)
        self.assertEqual(res["statusCode"], 400)

    def test_too_long_text_is_rejected(self):
        res = fn.lambda_handler(event({"text": "a" * 3001}), None)
        self.assertEqual(res["statusCode"], 400)

    def test_bad_json_is_rejected(self):
        res = fn.lambda_handler({"body": "{not json"}, None)
        self.assertEqual(res["statusCode"], 400)

    def test_both_voices_failing_returns_502(self):
        self.polly_stub.add_client_error("synthesize_speech", service_error_code="ThrottlingException")
        self.polly_stub.add_client_error("synthesize_speech", service_error_code="ThrottlingException")
        res = fn.lambda_handler(event({"text": "Hi"}), None)
        self.assertEqual(res["statusCode"], 502)


if __name__ == "__main__":
    unittest.main()
