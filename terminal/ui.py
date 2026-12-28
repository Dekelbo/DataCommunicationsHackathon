"""Screen and keyboard code of the Terminal, kept apart from the network code."""
from common import protocol
from common.screen import clean, show

RESULT_TITLES = {
    protocol.RESULT_GRANTED: "GRANTED: the ration is yours",
    protocol.RESULT_DENIED: "DENIED: you go hungry tonight",
    protocol.RESULT_UNAVAILABLE: "NO VERDICT: the Overseer is unavailable",
}


def ask_name():
    """Ask until the user types a name."""
    while True:
        name = input("Citizen name: ").strip()
        if name:
            if len(name.encode(protocol.TEXT_ENCODING, errors="replace")) > protocol.NAME_SIZE:
                show(f"Long name: only the first {protocol.NAME_SIZE} bytes are sent")
            return name
        show("The name cannot be empty")


def ask_petition():
    """Ask until the petition has a legal size."""
    while True:
        text = input("Petition: ").strip()
        size = len(text.encode(protocol.TEXT_ENCODING, errors="replace"))
        if 1 <= size <= protocol.MAX_PETITION_BYTES:
            return text
        show(f"The petition has {size} bytes, it must be 1 to {protocol.MAX_PETITION_BYTES}")


def show_verdict(result, rival_name, rationale):
    """Print the result, the rival's name and the explanation."""
    show("")
    show(f"=== {RESULT_TITLES[result]} ===")
    show(f"Your rival: {clean(rival_name)}")
    show(rationale, keep_newlines=True)


class Statistics:
    """Counts the verdicts since the Terminal started."""

    def __init__(self):
        """Start all the counters at zero."""
        self.won = 0
        self.lost = 0
        self.no_verdict = 0

    def add(self, result):
        """Count one verdict."""
        if result == protocol.RESULT_GRANTED:
            self.won += 1
        elif result == protocol.RESULT_DENIED:
            self.lost += 1
        else:
            self.no_verdict += 1

    def summary(self):
        """Return the score line."""
        text = f"Rations won: {self.won} of {self.won + self.lost}"
        if self.no_verdict:
            text += f" ({self.no_verdict} without a verdict)"
        return text
