"""Screen output of the Depot, kept apart from the network code.

depot/server.py says what happened, and the words are written here.
"""
from common.screen import show


def started(ip_address, tcp_port):
    show(f"Depot started, listening on IP address {ip_address}")
    show(f"Offering TCP port {tcp_port}, press Ctrl+C to stop")


def closed():
    show("Depot closed")


def petition_received(name, ip_address):
    show(f"Petition from {name} at {ip_address}")


def terminal_left(name):
    show(f"{name} left before getting a rival")


def verdict_sent(name):
    show(f"Verdict sent to {name}")


def fake_rival(name, rival_name):
    show(f"No rival for {name}, {rival_name} steps in")


def asking_overseer(first_name, second_name):
    show(f"Asking the Overseer: {first_name} against {second_name}")


def overseer_problem(message):
    show(message)


def terminal_error(ip_address, error):
    show(f"Terminal at {ip_address}: {error}")


def accept_failed(error):
    show(f"Accept failed: {error}")


def offer_failed(error):
    show(f"Cannot send offers: {error}")


def petition_file_error(error):
    show(f"Cannot read the worst petition ({error}), using a short one")
