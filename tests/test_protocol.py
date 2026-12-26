"""Tests for common/protocol.py. Run from the project folder:
python -m unittest discover -s tests -v
"""
import unittest

from common import protocol


class FakeSocket:
    """Returns the data in small pieces, like a slow TCP connection."""

    def __init__(self, data, chunk_size=1):
        self.data = data
        self.chunk_size = chunk_size

    def recv(self, size):
        step = min(size, self.chunk_size)
        chunk, self.data = self.data[:step], self.data[step:]
        return chunk


class OfferTests(unittest.TestCase):
    def test_byte_layout(self):
        packet = protocol.pack_offer(0x1234, "Static")
        self.assertEqual(len(packet), 39)
        self.assertEqual(packet[0:4], b"\xab\xcd\xdc\xba")
        self.assertEqual(packet[4], 0x2)
        self.assertEqual(packet[5:7], b"\x12\x34")
        # The name is in bytes 7 to 38, padded with zeros
        self.assertEqual(packet[7:39], b"Static" + b"\x00" * 26)

    def test_round_trip(self):
        packet = protocol.pack_offer(5000, "Uplink")
        self.assertEqual(protocol.unpack_offer(packet), (5000, "Uplink"))

    def test_long_name_is_cut_on_a_whole_character(self):
        # A Hebrew letter takes 2 bytes, so 31 + 2 does not fit in 32
        packet = protocol.pack_offer(5000, "a" * 31 + "א")
        self.assertEqual(len(packet), 39)
        self.assertEqual(protocol.unpack_offer(packet)[1], "a" * 31)

    def test_bad_offers_are_rejected(self):
        good = protocol.pack_offer(5000, "Static")
        bad_packets = [
            b"",
            good[:-1],                          # too short
            good + b"\x00",                     # too long
            b"\x00" + good[1:],                 # wrong cookie
            good[:4] + b"\x03" + good[5:],      # wrong type
            protocol.pack_offer(0, "Static"),   # port 0
        ]
        for packet in bad_packets:
            with self.assertRaises(protocol.ProtocolError):
                protocol.unpack_offer(packet)


class PetitionTests(unittest.TestCase):
    def test_byte_layout(self):
        packet = protocol.pack_petition("Ada", "food")
        self.assertEqual(packet[4], 0x3)
        self.assertEqual(packet[5:37], b"Ada" + b"\x00" * 29)
        self.assertEqual(packet[37:39], b"\x00\x04")
        self.assertEqual(packet[39:], b"food")

    def test_read_one_byte_at_a_time(self):
        packet = protocol.pack_petition("Ada", "שלום, I fixed the router")
        result = protocol.read_petition(FakeSocket(packet))
        self.assertEqual(result, ("Ada", "שלום, I fixed the router"))

    def test_two_packets_in_the_same_stream(self):
        stream = FakeSocket(protocol.pack_petition("Ada", "one")
                            + protocol.pack_petition("Boris", "two"), chunk_size=4096)
        self.assertEqual(protocol.read_petition(stream), ("Ada", "one"))
        self.assertEqual(protocol.read_petition(stream), ("Boris", "two"))

    def test_length_limits(self):
        protocol.pack_petition("Ada", "x" * 1024)
        for text in ["", "x" * 1025, "א" * 513]:    # 513 letters are 1026 bytes
            with self.assertRaises(ValueError):
                protocol.pack_petition("Ada", text)

    def test_bad_length_field_is_rejected(self):
        for length in [0, 1025]:
            header = protocol.PETITION_HEADER.pack(
                protocol.MAGIC_COOKIE, protocol.MSG_PETITION, b"Ada", length)
            with self.assertRaises(protocol.ProtocolError):
                protocol.read_petition(FakeSocket(header))

    def test_wrong_cookie_is_rejected(self):
        packet = b"\x00" + protocol.pack_petition("Ada", "food")[1:]
        with self.assertRaises(protocol.ProtocolError):
            protocol.read_petition(FakeSocket(packet))

    def test_disconnect_in_the_middle(self):
        packet = protocol.pack_petition("Ada", "food")
        with self.assertRaises(ConnectionError):
            protocol.read_petition(FakeSocket(packet[:-2]))


class VerdictTests(unittest.TestCase):
    def test_byte_layout(self):
        packet = protocol.pack_verdict(protocol.RESULT_UNAVAILABLE, "Boris", "down")
        self.assertEqual(packet[4], 0x4)
        self.assertEqual(packet[5], 0xF)
        self.assertEqual(packet[6:38], b"Boris" + b"\x00" * 27)
        self.assertEqual(packet[38:40], b"\x00\x04")
        self.assertEqual(packet[40:], b"down")

    def test_round_trip(self):
        packet = protocol.pack_verdict(protocol.RESULT_GRANTED, "Boris", "Well done.")
        result = protocol.read_verdict(FakeSocket(packet, chunk_size=3))
        self.assertEqual(result, (protocol.RESULT_GRANTED, "Boris", "Well done."))

    def test_very_long_rationale_is_cut(self):
        packet = protocol.pack_verdict(protocol.RESULT_DENIED, "Boris", "x" * 70000)
        rationale = protocol.read_verdict(FakeSocket(packet, chunk_size=4096))[2]
        self.assertEqual(len(rationale), 65535)

    def test_unknown_result_is_rejected(self):
        packet = protocol.pack_verdict(0x7, "Boris", "?")
        with self.assertRaises(protocol.ProtocolError):
            protocol.read_verdict(FakeSocket(packet))


if __name__ == "__main__":
    unittest.main()
