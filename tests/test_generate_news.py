import unittest
from unittest.mock import Mock, call, patch

from generate_news import generate_content_with_retry


class GeminiRetryTests(unittest.TestCase):
    @patch("generate_news.time.sleep")
    def test_retries_unavailable_with_exponential_backoff(self, sleep):
        client = Mock()
        client.models.generate_content.side_effect = [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            "response",
        ]

        response = generate_content_with_retry(client, "prompt")

        self.assertEqual(response, "response")
        self.assertEqual(sleep.call_args_list, [call(1), call(2)])
        self.assertEqual(client.models.generate_content.call_count, 3)

    @patch("generate_news.time.sleep")
    def test_does_not_retry_non_retryable_errors(self, sleep):
        client = Mock()
        client.models.generate_content.side_effect = ValueError("invalid request")

        with self.assertRaisesRegex(ValueError, "invalid request"):
            generate_content_with_retry(client, "prompt")

        sleep.assert_not_called()
        self.assertEqual(client.models.generate_content.call_count, 1)

    @patch("generate_news.time.sleep")
    def test_stops_after_maximum_attempts(self, sleep):
        client = Mock()
        client.models.generate_content.side_effect = RuntimeError("503 UNAVAILABLE")

        with self.assertRaisesRegex(RuntimeError, "503 UNAVAILABLE"):
            generate_content_with_retry(client, "prompt")

        self.assertEqual(client.models.generate_content.call_count, 5)
        self.assertEqual(sleep.call_args_list, [call(1), call(2), call(4), call(8)])


if __name__ == "__main__":
    unittest.main()
