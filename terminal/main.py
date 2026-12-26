"""The Terminal (client).

Run it from the project folder with:  python3 -m terminal.main
It has three states: startup, looking for a Depot and waiting for a verdict.
"""
import socket
import time

from common import protocol
from common.screen import show
from terminal import network, ui

MAX_SEND_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 2


def send_petition(citizen_name, text):
    """Find a Depot and get a verdict. Returns None if every attempt failed."""
    for attempt in range(1, MAX_SEND_ATTEMPTS + 1):
        try:
            # State: looking for a Depot
            show("Terminal started, listening for offers...")
            depot_ip, tcp_port, depot_name = network.wait_for_offer()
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
    statistics = ui.Statistics()
    try:
        while True:
            # State: startup
            citizen_name = ui.ask_name()
            text = ui.ask_petition()

            verdict = send_petition(citizen_name, text)
            if verdict is not None:
                statistics.add(verdict[0])
                ui.show_verdict(*verdict)
                show(statistics.summary())
            show("")
    except (KeyboardInterrupt, EOFError):
        show("\nTerminal closed", keep_newlines=True)


if __name__ == "__main__":
    main()
