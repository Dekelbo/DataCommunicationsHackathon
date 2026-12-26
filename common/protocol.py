"""Packet formats shared by the Terminal and the Depot.

Every packet starts with a magic cookie and a message type.
All numbers are big-endian (network byte order) and all text is UTF-8.
"""
import struct

# Values that every packet must use
MAGIC_COOKIE = 0xabcddcba
MSG_OFFER = 0x2
MSG_PETITION = 0x3
MSG_VERDICT = 0x4

# Verdict results, from the point of view of the Terminal that receives it
RESULT_DENIED = 0x0
RESULT_GRANTED = 0x1
RESULT_UNAVAILABLE = 0xF

# The UDP port on which all Terminals listen for offers
OFFER_PORT = 13137

# Size limits, in bytes
NAME_SIZE = 32
MAX_PETITION_BYTES = 1024
MAX_RATIONALE_BYTES = 65535    # largest number that fits in 2 bytes
TEXT_ENCODING = "utf-8"

# Fixed parts of the packets. "!" means big-endian with no padding between fields.
# B = 1 byte, H = 2 bytes, I = 4 bytes, 32s = 32 bytes of text
OFFER_FORMAT = struct.Struct("!IBH32s")        # cookie, type, port, depot name
PETITION_HEADER = struct.Struct("!IB32sH")     # cookie, type, citizen name, length
VERDICT_HEADER = struct.Struct("!IBB32sH")     # cookie, type, result, rival name, length


class ProtocolError(Exception):
    """Raised when a packet does not follow the protocol."""


def encode_text(text, max_bytes):
    """Encode text to UTF-8 and cut it to max_bytes without breaking a character."""
    data = text.encode(TEXT_ENCODING, errors="replace")[:max_bytes]
    # A cut may leave half of a character at the end, so drop it
    return data.decode(TEXT_ENCODING, errors="ignore").encode(TEXT_ENCODING)


def decode_name(field):
    """Turn a 32 byte name field back into text, without the zero padding."""
    return field.rstrip(b"\x00").decode(TEXT_ENCODING, errors="replace")


def check_header(cookie, message_type, expected_type):
    """Reject a packet with a wrong magic cookie or message type."""
    if cookie != MAGIC_COOKIE:
        raise ProtocolError(f"wrong magic cookie: {cookie:#x}")
    if message_type != expected_type:
        raise ProtocolError(f"wrong message type: {message_type:#x}")


def recv_exact(sock, size):
    """Read exactly size bytes from a TCP socket.

    TCP is a stream of bytes, so one recv() may return only part of a packet.
    """
    data = b""
    while len(data) < size:
        # Ask only for what is missing, so we never read into the next packet
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("connection closed before the whole packet arrived")
        data += chunk
    return data


def pack_offer(tcp_port, depot_name):
    """Build an offer packet (sent by the Depot over UDP)."""
    # struct pads a short name with zero bytes up to 32
    return OFFER_FORMAT.pack(MAGIC_COOKIE, MSG_OFFER, tcp_port,
                             encode_text(depot_name, NAME_SIZE))


def unpack_offer(data):
    """Return (tcp_port, depot_name) from a received offer packet."""
    # UDP keeps message boundaries, so one datagram is one whole offer
    if len(data) != OFFER_FORMAT.size:
        raise ProtocolError(f"offer has {len(data)} bytes, not {OFFER_FORMAT.size}")
    cookie, message_type, tcp_port, name = OFFER_FORMAT.unpack(data)
    check_header(cookie, message_type, MSG_OFFER)
    if tcp_port == 0:
        raise ProtocolError("offer has TCP port 0")
    return tcp_port, decode_name(name)


def pack_petition(citizen_name, text):
    """Build a petition packet (sent by the Terminal over TCP)."""
    body = text.encode(TEXT_ENCODING, errors="replace")
    # A petition is not cut silently: the user has to shorten it
    if not 1 <= len(body) <= MAX_PETITION_BYTES:
        raise ValueError(f"petition must be 1 to {MAX_PETITION_BYTES} bytes")
    header = PETITION_HEADER.pack(MAGIC_COOKIE, MSG_PETITION,
                                  encode_text(citizen_name, NAME_SIZE), len(body))
    return header + body


def read_petition(sock):
    """Read one petition from a TCP socket. Returns (citizen_name, text)."""
    # First the fixed part, which tells us how long the text is
    header = recv_exact(sock, PETITION_HEADER.size)
    cookie, message_type, name, length = PETITION_HEADER.unpack(header)
    check_header(cookie, message_type, MSG_PETITION)
    if not 1 <= length <= MAX_PETITION_BYTES:
        raise ProtocolError(f"bad petition length: {length}")
    text = recv_exact(sock, length).decode(TEXT_ENCODING, errors="replace")
    return decode_name(name), text


def pack_verdict(result, rival_name, rationale):
    """Build a verdict packet (sent by the Depot over TCP)."""
    body = encode_text(rationale, MAX_RATIONALE_BYTES)
    header = VERDICT_HEADER.pack(MAGIC_COOKIE, MSG_VERDICT, result,
                                 encode_text(rival_name, NAME_SIZE), len(body))
    return header + body


def read_verdict(sock):
    """Read one verdict from a TCP socket. Returns (result, rival_name, rationale)."""
    header = recv_exact(sock, VERDICT_HEADER.size)
    cookie, message_type, result, name, length = VERDICT_HEADER.unpack(header)
    check_header(cookie, message_type, MSG_VERDICT)
    if result not in (RESULT_DENIED, RESULT_GRANTED, RESULT_UNAVAILABLE):
        raise ProtocolError(f"unknown result: {result:#x}")
    rationale = recv_exact(sock, length).decode(TEXT_ENCODING, errors="replace")
    return result, decode_name(name), rationale
