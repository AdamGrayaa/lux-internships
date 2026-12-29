import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen
from server import JobsCache, make_server


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.now, self.calls, self.ok = 0, 0, True
        self.cache = JobsCache(self.collect, lambda: self.now)

    def collect(self):
        self.calls += 1
        return {"jobs": [], "sources": [{"ok": self.ok}]}

    def calls_after(self, seconds):
        self.cache.get()
        self.now += seconds
        self.cache.get()
        return self.calls

    def test_good_answer_is_kept_for_six_hours(self):
        self.assertEqual(self.calls_after(21599), 1)
        self.now += 1
        self.cache.get()
        self.assertEqual(self.calls, 2)

    def test_answer_with_a_failed_source_is_kept_for_five_minutes(self):
        self.ok = False
        self.assertEqual(self.calls_after(300), 2)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cache = JobsCache(lambda: {"jobs": [{"id": "1"}], "sources": []})
        cls.server = make_server(0, cache)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_pages(self):
        for path, expected in (("/", b"<html"), ("/app.js", b"/api/jobs"), ("/health", b"true")):
            with urlopen(self.base + path) as response:
                self.assertIn(expected, response.read(), path)

    def test_jobs(self):
        with urlopen(self.base + "/api/jobs") as response:
            self.assertEqual(json.load(response)["jobs"], [{"id": "1"}])

    def test_code_is_not_served(self):
        for path in ("/tracker.py", "/../tracker.py", "/%2e%2e/tracker.py"):
            with self.assertRaises(HTTPError) as caught:
                urlopen(self.base + path)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()


if __name__ == "__main__":
    unittest.main()
