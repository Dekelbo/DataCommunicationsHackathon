"""Network code of the Terminal: finding a Depot and sending it a petition."""
import socket

from common import protocol

CONNECT_TIMEOUT_SECONDS = 5
# A Depot may wait 30 s or more for a rival and then up to 90 s for the Overseer
VERDICT_TIMEOUT_SECONDS = 180
DATAGRAM_BUFFER_SIZE = 65535    # large enough for any UDP datagram
SOCKET_POLL_SECONDS = 1         # how often a waiting socket wakes up


def open_offer_socket(port):
    """Open the UDP socket that listens for offers."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # SO_REUSEPORT lets two Terminals on one computer use the same port.
        # Windows does not have it, and SO_REUSEADDR does the same there.
        option = getattr(socket, "SO_REUSEPORT", socket.SO_REUSEADDR)
        sock.setsockopt(socket.SOL_SOCKET, option, 1)
        sock.bind(("", port))
    except OSError:
        sock.close()
        raise
    return sock


def wait_for_offer(port=protocol.OFFER_PORT, wanted_depot=None):
    """Block until a valid offer arrives. Returns (depot_ip, tcp_port, depot_name).

    With wanted_depot, offers from Depots with any other name are ignored.
    """
    if wanted_depot is not None:
        # An offer holds only 32 bytes of the name, so cut ours the same way
        short_name = protocol.encode_text(wanted_depot, protocol.NAME_SIZE)
        wanted_depot = short_name.decode(protocol.TEXT_ENCODING)

    # A new socket each time, so we never read old offers that piled up
    with open_offer_socket(port) as sock:
        # Waking up once a second lets Ctrl+C work, and uses almost no CPU
        sock.settimeout(SOCKET_POLL_SECONDS)
        while True:
            try:
                data, address = sock.recvfrom(DATAGRAM_BUFFER_SIZE)
                tcp_port, depot_name = protocol.unpack_offer(data)
            except (socket.timeout, protocol.ProtocolError):
                continue    # nothing yet, or not a real offer
            if wanted_depot is not None and depot_name != wanted_depot:
                continue    # a real offer, but not the Depot we asked for
            # The Depot's IP is the sender of the datagram
            return address[0], tcp_port, depot_name


def request_verdict(depot_ip, tcp_port, citizen_name, text,
                    verdict_timeout=VERDICT_TIMEOUT_SECONDS):
    """Send the petition over TCP and wait. Returns (result, rival_name, rationale)."""
    packet = protocol.pack_petition(citizen_name, text)
    with socket.create_connection((depot_ip, tcp_port),
                                  timeout=CONNECT_TIMEOUT_SECONDS) as sock:
        sock.sendall(packet)
        sock.settimeout(verdict_timeout)
        return protocol.read_verdict(sock)
