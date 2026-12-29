import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from tracker import get_json


def refusal(code):
    return HTTPError("https://example.com", code, "no", {}, io.BytesIO())


@patch("tracker.time.sleep")
@patch("tracker.urlopen")
class RetryTests(unittest.TestCase):
    def test_tries_again_after_too_many_requests(self, urlopen, sleep):
        urlopen.side_effect = [refusal(429), refusal(429), io.BytesIO(b'{"jobs": []}')]
        self.assertEqual(get_json("https://example.com"), {"jobs": []})
        self.assertEqual(sleep.call_count, 2)

    def test_gives_up_after_four_tries(self, urlopen, sleep):
        urlopen.side_effect = [refusal(429) for _ in range(4)]
        with self.assertRaises(HTTPError):
            get_json("https://example.com")

    def test_other_errors_are_not_repeated(self, urlopen, sleep):
        urlopen.side_effect = [refusal(500)]
        with self.assertRaises(HTTPError):
            get_json("https://example.com")
        self.assertEqual(urlopen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
