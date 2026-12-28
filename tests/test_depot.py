"""Tests for depot/server.py: real TCP connections on this computer and a mock Overseer."""
import socket
import threading
import time
import unittest
from unittest import mock

from common import protocol
from depot import server
from mock_overseer import create_mock


class DepotTests(unittest.TestCase):
    def setUp(self):
        # Keep the Depot's messages out of the test output
        patcher = mock.patch.object(server, "show")
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_depot(self, behaviors=(), thinking_seconds=0, rival_wait=5):
        self.overseer = create_mock(port=0, behaviors=behaviors,
                                    thinking_seconds=thinking_seconds)
        threading.Thread(target=self.overseer.serve_forever, daemon=True).start()
        self.addCleanup(self.overseer.server_close)
        self.addCleanup(self.overseer.shutdown)
        url = f"http://127.0.0.1:{self.overseer.server_address[1]}/adjudicate"

        self.depot = server.Depot(name="Test", overseer_url=url, rival_wait=rival_wait)
        self.depot.start_accepting()
        self.addCleanup(self.depot.stop)

    def connect(self, name, text):
        """Act like a Terminal: connect and send a petition."""
        sock = socket.create_connection(("127.0.0.1", self.depot.port), timeout=10)
        self.addCleanup(sock.close)
        sock.sendall(protocol.pack_petition(name, text))
        return sock

    def wait_until_waiting(self, name):
        for _ in range(200):
            waiting = self.depot.waiting
            if waiting is not None and waiting.name == name:
                return
            time.sleep(0.01)
        self.fail(f"{name} is not waiting for a rival")

    def test_pair_gets_one_winner_and_one_loser(self):
        self.start_depot()
        ada = self.connect("Ada", "I repaired the router")
        self.wait_until_waiting("Ada")
        boris = self.connect("Boris", "food")

        self.assertEqual(protocol.read_verdict(ada),
                         (protocol.RESULT_GRANTED, "Boris", "Petition 0 said more."))
        self.assertEqual(protocol.read_verdict(boris),
                         (protocol.RESULT_DENIED, "Ada", "Petition 0 said more."))
        self.assertEqual(ada.recv(1), b"")    # the Depot closed the connection

    def test_fake_rival_when_alone(self):
        self.start_depot(rival_wait=0.3)
        # The mock lets the longer text win, so use the longest one allowed
        ada = self.connect("Ada", "x" * protocol.MAX_PETITION_BYTES)

        result, rival, _ = protocol.read_verdict(ada)
        self.assertEqual((result, rival), (protocol.RESULT_GRANTED, server.FAKE_RIVAL_NAME))
        sent = self.overseer.requests[0]["petitions"][1]
        self.assertEqual(sent["text"], server.load_worst_petition())

    def test_overseer_failure_sends_0xf_to_both(self):
        self.start_depot(behaviors=["bad_request"])
        ada = self.connect("Ada", "one")
        boris = self.connect("Boris", "two")

        for sock in (ada, boris):
            result, _, rationale = protocol.read_verdict(sock)
            self.assertEqual(result, protocol.RESULT_UNAVAILABLE)
            self.assertIn("unavailable", rationale)

    def test_ten_terminals_make_five_pairs_at_the_same_time(self):
        self.start_depot(thinking_seconds=1)
        start = time.monotonic()
        socks = [self.connect(f"Citizen {i}", "please") for i in range(10)]
        results = [protocol.read_verdict(sock)[0] for sock in socks]

        self.assertEqual(results.count(protocol.RESULT_GRANTED), 5)
        self.assertEqual(results.count(protocol.RESULT_DENIED), 5)
        self.assertEqual(len(self.overseer.requests), 5)
        # One after another would take 5 seconds
        self.assertLess(time.monotonic() - start, 3)

    def test_terminal_that_left_is_not_paired(self):
        self.start_depot()
        ghost = self.connect("Ghost", "boo")
        self.wait_until_waiting("Ghost")
        ghost.close()
        time.sleep(0.1)    # let the close reach the Depot

        ada = self.connect("Ada", "one")
        self.wait_until_waiting("Ada")
        boris = self.connect("Boris", "two")
        self.assertEqual(protocol.read_verdict(ada)[1], "Boris")
        self.assertEqual(protocol.read_verdict(boris)[1], "Ada")

    def test_bad_packet_closes_only_that_connection(self):
        self.start_depot(rival_wait=0.3)
        bad = socket.create_connection(("127.0.0.1", self.depot.port), timeout=10)
        self.addCleanup(bad.close)
        bad.sendall(b"\x00" * protocol.PETITION_HEADER.size)
        self.assertEqual(bad.recv(1), b"")

        ada = self.connect("Ada", "one")
        self.assertEqual(protocol.read_verdict(ada)[1], server.FAKE_RIVAL_NAME)

    def test_offer_is_sent(self):
        self.start_depot()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 0))
            receiver.settimeout(5)
            threading.Thread(target=self.depot.broadcast_offers,
                             args=(receiver.getsockname(),), daemon=True).start()
            data = receiver.recv(1024)
        self.assertEqual(protocol.unpack_offer(data), (self.depot.port, "Test"))


if __name__ == "__main__":
    unittest.main()
