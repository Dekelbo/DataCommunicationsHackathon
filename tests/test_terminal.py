"""Tests for the terminal folder."""
import os
import socket
import subprocess
import sys
import threading
import unittest
from unittest import mock

from common import protocol, screen
from depot import server
from mock_overseer import create_mock
from terminal import main, network, ui


class OfferTests(unittest.TestCase):
    def receive_offer(self, datagrams, wanted_depot=None):
        """Keep sending the datagrams and return what wait_for_offer accepts."""
        # Find a free UDP port for the test
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("", 0))
            port = sock.getsockname()[1]
        stop = threading.Event()

        def send():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                while not stop.wait(0.05):
                    for datagram in datagrams:
                        sender.sendto(datagram, ("127.0.0.1", port))

        thread = threading.Thread(target=send, daemon=True)
        thread.start()
        try:
            return network.wait_for_offer(port, wanted_depot)
        finally:
            stop.set()
            thread.join()

    def test_bad_datagrams_are_ignored(self):
        offer = self.receive_offer([b"noise", protocol.pack_offer(5000, "Static")])
        self.assertEqual(offer, ("127.0.0.1", 5000, "Static"))

    def test_only_the_wanted_depot_is_used(self):
        offers = [protocol.pack_offer(5000, "Other team"),
                  protocol.pack_offer(6000, "Our Depot")]
        self.assertEqual(self.receive_offer(offers, "Our Depot"),
                         ("127.0.0.1", 6000, "Our Depot"))

    def test_wanted_name_longer_than_32_bytes(self):
        name = "D" * 40
        offers = [protocol.pack_offer(5000, "Other team"), protocol.pack_offer(6000, name)]
        self.assertEqual(self.receive_offer(offers, name), ("127.0.0.1", 6000, "D" * 32))


class VerdictTests(unittest.TestCase):
    def fake_depot(self, answer):
        """A Depot that reads one petition, sends the given bytes and closes."""
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        release = threading.Event()
        self.addCleanup(release.set)

        def serve():
            connection = listener.accept()[0]
            with connection:
                protocol.read_petition(connection)
                if answer is None:
                    release.wait(5)    # a Depot that never answers
                else:
                    connection.sendall(answer)

        threading.Thread(target=serve, daemon=True).start()
        return listener.getsockname()[1]

    def test_verdict_is_read(self):
        port = self.fake_depot(protocol.pack_verdict(1, "Boris", "Good."))
        self.assertEqual(network.request_verdict("127.0.0.1", port, "Ada", "hi"),
                         (1, "Boris", "Good."))

    def test_depot_closes_early(self):
        port = self.fake_depot(b"\xab\xcd")
        with self.assertRaises(ConnectionError):
            network.request_verdict("127.0.0.1", port, "Ada", "hi")

    def test_corrupted_verdict(self):
        port = self.fake_depot(b"x" * protocol.VERDICT_HEADER.size)
        with self.assertRaises(protocol.ProtocolError):
            network.request_verdict("127.0.0.1", port, "Ada", "hi")

    def test_depot_never_answers(self):
        port = self.fake_depot(None)
        with self.assertRaises(socket.timeout):
            network.request_verdict("127.0.0.1", port, "Ada", "hi", verdict_timeout=0.3)

    def test_two_terminals_with_the_real_depot(self):
        overseer = create_mock(port=0)
        threading.Thread(target=overseer.serve_forever, daemon=True).start()
        self.addCleanup(overseer.server_close)
        self.addCleanup(overseer.shutdown)
        with mock.patch.object(server, "ui"):
            depot = server.Depot(overseer_url="http://127.0.0.1:"
                                 f"{overseer.server_address[1]}/adjudicate")
            depot.start_accepting()
            self.addCleanup(depot.stop)

            results = []
            threads = [threading.Thread(target=lambda name=name: results.append(
                network.request_verdict("127.0.0.1", depot.port, name, "please")))
                for name in ("Ada", "Boris")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
        self.assertEqual(sorted(result[0] for result in results), [0, 1])


class MainTests(unittest.TestCase):
    def test_gives_up_after_three_failures(self):
        offer = ("127.0.0.1", 5000, "Static")
        with mock.patch.object(network, "wait_for_offer", return_value=offer), \
                mock.patch.object(network, "request_verdict",
                                  side_effect=ConnectionRefusedError) as request, \
                mock.patch.object(main, "show"), mock.patch.object(main.time, "sleep"):
            self.assertIsNone(main.send_petition("Ada", "hi"))
        self.assertEqual(request.call_count, main.MAX_SEND_ATTEMPTS)


class ScreenTests(unittest.TestCase):
    def test_bad_petitions_are_asked_again(self):
        answers = ["", "x" * 1025, "food"]
        with mock.patch("builtins.input", side_effect=answers), mock.patch.object(ui, "show"):
            self.assertEqual(ui.ask_petition(), "food")

    def test_broken_bytes_from_the_keyboard(self):
        # Run the real Terminal: one broken name, then the input ends
        folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        done = subprocess.run([sys.executable, "-m", "terminal.main"], cwd=folder,
                              input=b"\xd7\n", capture_output=True, timeout=20,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8:strict"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(b"Petition:", done.stdout)
        self.assertIn(b"Terminal closed", done.stdout)

    def test_statistics(self):
        statistics = ui.Statistics()
        for result in (1, 0, 1, 0xF):
            statistics.add(result)
        self.assertEqual(statistics.summary(), "Rations won: 2 of 3 (1 without a verdict)")

    def test_control_characters_are_removed(self):
        self.assertEqual(screen.clean("a\x1b[2J\nb"), "a?[2J?b")
        self.assertEqual(screen.clean("a\nb", keep_newlines=True), "a\nb")


if __name__ == "__main__":
    unittest.main()
