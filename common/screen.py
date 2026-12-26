"""Printing text safely. Used by both the Depot and the Terminal."""


def clean(text, keep_newlines=False):
    """Replace control characters.

    Names and rationales come from other people, and could contain codes
    that damage the screen.
    """
    return "".join(char if char.isprintable() or (keep_newlines and char == "\n") else "?"
                   for char in text)


def show(message, keep_newlines=False):
    """Print a message. flush=True makes it appear immediately."""
    print(clean(message, keep_newlines), flush=True)
