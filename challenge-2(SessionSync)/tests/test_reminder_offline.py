"""
Offline tests: DynamoDB, S3 and SNS are replaced with mocks, so no AWS account is needed.

    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
os.environ["AWS_DEFAULT_REGION"] = "ap-southeast-2"
os.environ["SESSIONS_TABLE"] = "event-sessions"
os.environ["MARKERS_BUCKET"] = "test-bucket"
os.environ["TOPIC_ARN"] = "arn:aws:sns:ap-southeast-2:123456789012:event-reminders"
os.environ["REMIND_MINUTES"] = "15"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda"))

import reminder_lambda as fn  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def not_found():
    return ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.s3 = mock.Mock()
        self.sns = mock.Mock()
        self.dynamo = mock.Mock()
        self.sns.create_topic.side_effect = lambda Name: {
            "TopicArn": "arn:aws:sns:ap-southeast-2:123456789012:" + Name
        }
        fn._hall_topics.clear()
        self.patches = [
            mock.patch.object(fn, "s3", self.s3),
            mock.patch.object(fn, "sns", self.sns),
            mock.patch.object(fn, "dynamodb", self.dynamo),
        ]
        for p in self.patches:
            p.start()
        self.now = datetime.now(timezone.utc)

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def set_sessions(self, start_times, halls=None):
        items = []
        for i, t in enumerate(start_times):
            items.append({
                "id": f"s{i+1}",
                "name": f"Session {i+1}",
                "hall": (halls or ["Hall A"] * len(start_times))[i],
                "start": t.isoformat(),
            })
        self.dynamo.Table.return_value.scan.return_value = {"Items": items}

    def test_check_sends_reminder_for_session_inside_window(self):
        start = (self.now + timedelta(minutes=10)).astimezone(IST)
        self.set_sessions([start])
        self.s3.head_object.side_effect = not_found()
        res = fn.lambda_handler({"mode": "check"}, None)
        self.assertTrue(res["ok"])
        self.assertEqual(res["sent"], "s1")
        self.sns.publish.assert_called_once()
        self.s3.put_object.assert_called_once()

    def test_check_sends_nothing_outside_window(self):
        start = (self.now + timedelta(hours=2)).astimezone(IST)
        self.set_sessions([start])
        res = fn.lambda_handler({"mode": "check"}, None)
        self.assertIsNone(res["sent"])
        self.sns.publish.assert_not_called()

    def test_check_does_not_repeat_a_reminder(self):
        start = (self.now + timedelta(minutes=10)).astimezone(IST)
        self.set_sessions([start])
        self.s3.head_object.return_value = {}  # marker already exists
        res = fn.lambda_handler({"mode": "check"}, None)
        self.assertIsNone(res["sent"])
        self.sns.publish.assert_not_called()

    def test_check_only_reminds_the_next_session(self):
        soon = (self.now + timedelta(minutes=5)).astimezone(IST)
        later = (self.now + timedelta(minutes=12)).astimezone(IST)
        self.set_sessions([soon, later])
        self.s3.head_object.side_effect = not_found()
        res = fn.lambda_handler({"mode": "check"}, None)
        self.assertEqual(res["sent"], "s1")
        self.assertEqual(self.sns.publish.call_count, 1)

    def test_session_mode_sends_for_one_id(self):
        start = (self.now + timedelta(days=1)).astimezone(IST)
        self.set_sessions([start])
        self.s3.head_object.side_effect = not_found()
        res = fn.lambda_handler({"mode": "session", "session_id": "s1"}, None)
        self.assertEqual(res["sent"], "s1")
        self.sns.publish.assert_called_once()

    def test_session_mode_unknown_id_is_an_error(self):
        start = (self.now + timedelta(days=1)).astimezone(IST)
        self.set_sessions([start])
        res = fn.lambda_handler({"mode": "session", "session_id": "zzz"}, None)
        self.assertFalse(res["ok"])
        self.sns.publish.assert_not_called()

    def test_reminder_goes_to_the_session_hall_topic(self):
        start = (self.now + timedelta(minutes=10)).astimezone(IST)
        self.set_sessions([start], halls=["Hall B"])
        self.s3.head_object.side_effect = not_found()
        fn.lambda_handler({"mode": "check"}, None)
        self.sns.create_topic.assert_called_with(Name="event-reminders-hall-b")
        kwargs = self.sns.publish.call_args.kwargs
        self.assertTrue(kwargs["TopicArn"].endswith(":event-reminders-hall-b"))

    def test_test_mode_publishes_a_test_message(self):
        res = fn.lambda_handler({"mode": "test"}, None)
        self.assertTrue(res["ok"])
        self.sns.publish.assert_called_once()

    def test_message_contains_name_hall_and_time(self):
        start = datetime(2026, 12, 17, 11, 30, tzinfo=IST)
        session = {"id": "s2", "name": "Amazon Polly", "hall": "Hall B", "start": start}
        now = start - timedelta(minutes=12)
        subject, body = fn.build_message(session, now)
        self.assertIn("Amazon Polly", subject)
        self.assertIn("starts in 12 min", subject)
        self.assertIn("Hall B", body)
        self.assertIn("17 Dec 2026, 11:30 AM", body)

    def test_missing_config_is_reported_not_crashed(self):
        with mock.patch.object(fn, "TOPIC_ARN", ""):
            res = fn.lambda_handler({"mode": "check"}, None)
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
