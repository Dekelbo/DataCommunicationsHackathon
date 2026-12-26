"""Screen output of the Depot, kept apart from the network code."""


def clean(text):
    """Replace control characters.

    Names come from other people, and could contain codes that damage the screen.
    """
    return "".join(char if char.isprintable() else "?" for char in text)


def show(message):
    """Print one line. flush=True makes it appear immediately."""
    print(clean(message), flush=True)
