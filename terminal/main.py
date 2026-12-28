"""The Terminal (client).

Run it from the project folder with:  python3 -m terminal.main
Add --depot "<name>" to use only the Depot with that name.
It has three states: startup, looking for a Depot and waiting for a verdict.
"""
import argparse
import socket
import sys
import time

from common import protocol
from common.screen import show
from terminal import network, ui

MAX_SEND_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 2


def send_petition(citizen_name, text, wanted_depot=None):
    """Find a Depot and get a verdict. Returns None if every attempt failed."""
    for attempt in range(1, MAX_SEND_ATTEMPTS + 1):
        try:
            # State: looking for a Depot
            show("Terminal started, listening for offers...")
            if wanted_depot is not None:
                show(f"Waiting only for Depot {wanted_depot}")
            depot_ip, tcp_port, depot_name = network.wait_for_offer(
                wanted_depot=wanted_depot)
            show(f"Received offer from Depot {depot_name} at {depot_ip}")

            # State: waiting for a verdict
            show("Petition sent, waiting for the verdict...")
            return network.request_verdict(depot_ip, tcp_port, citizen_name, text)
        except socket.timeout:
            show("The Depot did not answer in time")
        except (OSError, protocol.ProtocolError) as error:
            show(f"Something went wrong: {error}")

        if attempt < MAX_SEND_ATTEMPTS:
            show("Looking for a Depot again")
            time.sleep(RETRY_WAIT_SECONDS)    # do not hammer a broken Depot

    show("Could not get a verdict, please try again")
    return None


def main():
    """Ask, send and show the verdict, again and again until Ctrl+C."""
    parser = argparse.ArgumentParser(description="Ration Depot terminal")
    parser.add_argument("--depot", help="use only the Depot with this name")
    args = parser.parse_args()

    # A broken byte from the keyboard becomes a replacement character, not a crash
    sys.stdin.reconfigure(errors="replace")

    statistics = ui.Statistics()
    try:
        while True:
            # State: startup
            citizen_name = ui.ask_name()
            text = ui.ask_petition()

            verdict = send_petition(citizen_name, text, args.depot)
            if verdict is not None:
                statistics.add(verdict[0])
                ui.show_verdict(*verdict)
                show(statistics.summary())
            show("")
    except (KeyboardInterrupt, EOFError):
        show("\nTerminal closed", keep_newlines=True)


if __name__ == "__main__":
    main()
