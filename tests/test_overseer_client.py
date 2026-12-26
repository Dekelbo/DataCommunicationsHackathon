"""Tests for depot/overseer_client.py against the mock Overseer."""
import socket
import threading
import unittest

from depot import overseer_client
from mock_overseer import create_mock


class JudgeTests(unittest.TestCase):
    def start_mock(self, *behaviors):
        """Start a mock Overseer in the background and return its URL."""
        self.server = create_mock(port=0, behaviors=behaviors)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        return f"http://127.0.0.1:{self.server.server_address[1]}/adjudicate"

    def ask(self, url, **options):
        options.setdefault("retry_delay", 0.05)
        self.messages = []
        return overseer_client.judge("Ada", "I fixed the router", "Boris", "food",
                                     url=url, on_retry=self.messages.append,
                                     **options)

    def test_success_sends_the_right_json(self):
        url = self.start_mock()
        self.assertEqual(self.ask(url), (0, "Petition 0 said more."))
        self.assertEqual(self.server.requests[0], {"petitions": [
            {"citizen": "Ada", "text": "I fixed the router"},
            {"citizen": "Boris", "text": "food"}]})

    def test_empty_name_is_replaced(self):
        url = self.start_mock()
        overseer_client.judge("", "one", "Boris", "two", url=url)
        self.assertEqual(self.server.requests[0]["petitions"][0]["citizen"], "Anonymous")

    def test_temporary_problems_are_retried(self):
        for behavior in ["server_error", "bad_json", "bad_winner", "drop"]:
            with self.subTest(behavior):
                url = self.start_mock(behavior)
                self.assertEqual(self.ask(url)[0], 0)
                self.assertEqual(len(self.server.requests), 2)

    def test_retry_after_is_obeyed(self):
        url = self.start_mock("rate_limit")
        self.assertEqual(self.ask(url)[0], 0)
        self.assertIn("Trying again in 1 s", self.messages[0])

    def test_timeout_is_retried(self):
        url = self.start_mock("slow")
        self.assertEqual(self.ask(url, request_timeout=0.5)[0], 0)
        self.assertEqual(len(self.server.requests), 2)

    def test_bad_request_is_not_retried(self):
        url = self.start_mock("bad_request")
        with self.assertRaises(overseer_client.OverseerError):
            self.ask(url)
        self.assertEqual(len(self.server.requests), 1)

    def test_gives_up_after_max_attempts(self):
        url = self.start_mock(*["server_error"] * 10)
        with self.assertRaises(overseer_client.OverseerError):
            self.ask(url)
        self.assertEqual(len(self.server.requests), overseer_client.MAX_ATTEMPTS)

    def test_gives_up_when_the_wait_passes_the_deadline(self):
        url = self.start_mock("rate_limit")
        with self.assertRaises(overseer_client.OverseerError):
            self.ask(url, total_deadline=0.5)    # Retry-After asks for 1 second
        self.assertEqual(len(self.server.requests), 1)

    def test_overseer_is_down(self):
        # Take a free port and close it, so nothing is listening there
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with self.assertRaises(overseer_client.OverseerError):
            self.ask(f"http://127.0.0.1:{port}/adjudicate",
                     request_timeout=0.5, total_deadline=2)


if __name__ == "__main__":
    unittest.main()
