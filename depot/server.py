"""The Depot (server).

It broadcasts offers over UDP, accepts petitions over TCP, pairs them, asks
the Overseer who wins and sends each Terminal its verdict.

Run it from the project folder with:  python3 -m depot.server
"""
import argparse
import os
import select
import socket
import threading

from common import protocol
from depot import overseer_client, ui

DEPOT_NAME = "DeliciousRouter"
BROADCAST_ADDRESS = "255.255.255.255"
OFFER_INTERVAL_SECONDS = 1
RIVAL_WAIT_SECONDS = 30       # the assignment asks for at least 30
CLIENT_TIMEOUT_SECONDS = 30   # longest wait for a Terminal to send or receive
ACCEPT_ERROR_WAIT_SECONDS = 1 # pause after a failed accept

# The fake rival, used when no real rival arrives
FAKE_RIVAL_NAME = "Lazy Larry"
# The petition file is in the project folder, one level above this file
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORST_PETITION_FILE = os.path.join(PROJECT_FOLDER, "worst-petition.txt")
BACKUP_WORST_PETITION = "Give me food."


def load_worst_petition(path=WORST_PETITION_FILE):
    """Read the fake rival's petition, cut to the size the Overseer accepts."""
    try:
        with open(path, encoding=protocol.TEXT_ENCODING) as file:
            text = file.read().strip()
    except (OSError, UnicodeError) as error:
        ui.petition_file_error(error)
        text = ""
    data = protocol.encode_text(text, protocol.MAX_PETITION_BYTES)
    return data.decode(protocol.TEXT_ENCODING) or BACKUP_WORST_PETITION


def find_my_ip():
    """Find the IP address of this computer, to print it at startup."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            # connect() on a UDP socket sends nothing, it only picks a route
            sock.connect((overseer_client.OVERSEER_HOST, overseer_client.OVERSEER_PORT))
            return sock.getsockname()[0]
        except OSError:
            return "unknown"


def is_connected(connection):
    """Check, without blocking, that a waiting Terminal did not close the connection."""
    try:
        readable = select.select([connection], [], [], 0)[0]
        # Readable with no data means the other side closed
        return not readable or connection.recv(1, socket.MSG_PEEK) != b""
    except OSError:
        return False


class Petition:
    """One petition, and later the verdict that its Terminal should get."""

    def __init__(self, name, text, connection=None):
        """Keep what we know about one petition."""
        self.name = name
        self.text = text
        self.connection = connection    # None for the fake rival
        self.verdict = None             # (result, rival_name, rationale)
        self.done = threading.Event()   # set when there is nothing left to wait for


class Depot:
    """Sends offers, accepts Terminals and pairs their petitions."""

    def __init__(self, name=DEPOT_NAME, overseer_url=overseer_client.OVERSEER_URL,
                 rival_wait=RIVAL_WAIT_SECONDS):
        """Get ready: load the fake rival and open the TCP listening socket."""
        self.name = name
        self.overseer_url = overseer_url
        self.rival_wait = rival_wait
        self.worst_petition = load_worst_petition()

        # The petition that waits for a rival. There is never more than one,
        # because the next petition to arrive is paired with it at once.
        self.waiting = None
        self.lock = threading.Lock()    # protects self.waiting
        self.stopping = threading.Event()

        # Port 0: the operating system picks a free port, and the offer announces it
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(("", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]

    def start_accepting(self):
        """Accept Terminals in a background thread."""
        threading.Thread(target=self.accept_loop, daemon=True).start()

    def accept_loop(self):
        """Give every new Terminal its own thread, until stop() is called."""
        while not self.stopping.is_set():
            try:
                connection, address = self.listener.accept()    # blocks
            except OSError as error:
                if not self.stopping.is_set():
                    ui.accept_failed(error)
                    # Do not spin if the error repeats
                    self.stopping.wait(ACCEPT_ERROR_WAIT_SECONDS)
                continue
            threading.Thread(target=self.handle_terminal,
                             args=(connection, address), daemon=True).start()

    def broadcast_offers(self, destination=(BROADCAST_ADDRESS, protocol.OFFER_PORT)):
        """Send an offer every second until stop() is called."""
        offer = protocol.pack_offer(self.port, self.name)
        last_error = None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            while not self.stopping.is_set():
                try:
                    sock.sendto(offer, destination)
                    last_error = None
                except OSError as error:
                    # Report a new problem once, not every second
                    if str(error) != last_error:
                        last_error = str(error)
                        ui.offer_failed(error)
                self.stopping.wait(OFFER_INTERVAL_SECONDS)

    def stop(self):
        """Stop sending offers and accepting Terminals."""
        self.stopping.set()
        self.listener.close()

    def handle_terminal(self, connection, address):
        """Serve one Terminal from its petition to its verdict (one thread each)."""
        with connection:
            try:
                connection.settimeout(CLIENT_TIMEOUT_SECONDS)
                name, text = protocol.read_petition(connection)
                ui.petition_received(name, address[0])

                petition = Petition(name, text, connection)
                self.find_rival(petition)
                if petition.verdict is None:
                    ui.terminal_left(name)
                    return
                connection.sendall(protocol.pack_verdict(*petition.verdict))
                ui.verdict_sent(name)
            except (OSError, protocol.ProtocolError) as error:
                # A bad packet or a lost connection ends only this Terminal
                ui.terminal_error(address[0], error)

    def find_rival(self, petition):
        """Return only when the petition has its verdict (or its Terminal left)."""
        with self.lock:
            rival = self.waiting
            if rival is not None and not is_connected(rival.connection):
                rival.done.set()    # drop it, its Terminal is gone
                rival = None
            self.waiting = petition if rival is None else None

        if rival is not None:
            # We arrived second, so this thread asks the Overseer for both
            self.judge_pair(rival, petition)
        elif not petition.done.wait(self.rival_wait):
            # Time is up. Unless someone just took us, we are still alone
            with self.lock:
                alone = self.waiting is petition
                if alone:
                    self.waiting = None
            if not alone:
                petition.done.wait()
            elif is_connected(petition.connection):
                ui.fake_rival(petition.name, FAKE_RIVAL_NAME)
                self.judge_pair(petition, Petition(FAKE_RIVAL_NAME, self.worst_petition))

    def judge_pair(self, first, second):
        """Ask the Overseer about two petitions and fill in both verdicts.

        The lock is not held here, so other Terminals go on during the slow call.
        """
        ui.asking_overseer(first.name, second.name)
        winner = None
        rationale = "The Depot could not get a verdict."
        try:
            winner, rationale = overseer_client.judge(
                first.name, first.text, second.name, second.text,
                url=self.overseer_url, on_retry=ui.overseer_problem)
        except overseer_client.OverseerError as error:
            rationale = str(error)
            ui.overseer_problem(rationale)
        finally:
            # Always wake the other thread, even after an unexpected error
            for index, (petition, rival) in enumerate([(first, second), (second, first)]):
                if winner is None:
                    result = protocol.RESULT_UNAVAILABLE
                elif winner == index:
                    result = protocol.RESULT_GRANTED
                else:
                    result = protocol.RESULT_DENIED
                petition.verdict = (result, rival.name, rationale)
                petition.done.set()


def main():
    """Read the options and run the Depot until Ctrl+C."""
    parser = argparse.ArgumentParser(description="Ration Depot server")
    parser.add_argument("--name", default=DEPOT_NAME, help="Depot name in the offers")
    parser.add_argument("--overseer", default=overseer_client.OVERSEER_URL,
                        help="Overseer URL (change it only for testing)")
    args = parser.parse_args()

    depot = Depot(name=args.name, overseer_url=args.overseer)
    depot.start_accepting()
    ui.started(find_my_ip(), depot.port)
    try:
        depot.broadcast_offers()    # the main thread sends the offers
    except KeyboardInterrupt:
        ui.closed()
    finally:
        depot.stop()


if __name__ == "__main__":
    main()
