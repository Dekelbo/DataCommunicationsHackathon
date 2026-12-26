"""Talking to the Overseer, the REST service that judges two petitions.

The Overseer is slow, limits how often we may ask, and can fail or restart.
judge() deals with all of that: it returns a verdict or raises OverseerError.
"""
import http.client
import json
import time
import urllib.error
import urllib.request

OVERSEER_HOST = "172.30.0.1"
OVERSEER_PORT = 8000
OVERSEER_URL = f"http://{OVERSEER_HOST}:{OVERSEER_PORT}/adjudicate"

REQUEST_TIMEOUT_SECONDS = 30    # longest wait for one answer
TOTAL_DEADLINE_SECONDS = 90     # longest time for all the attempts together
MAX_ATTEMPTS = 4
RETRY_DELAY_SECONDS = 2         # first wait between attempts, doubled each time

# Errors that may pass if we try again: rate limit and temporary server errors
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)

# The Overseer expects a citizen name, so an empty one is replaced
DEFAULT_NAME = "Anonymous"


class OverseerError(Exception):
    """Raised when we could not get a verdict from the Overseer."""


def build_request(url, name0, text0, name1, text1):
    """Build the POST request with the two petitions as JSON."""
    body = {"petitions": [{"citizen": name0 or DEFAULT_NAME, "text": text0},
                          {"citizen": name1 or DEFAULT_NAME, "text": text1}]}
    return urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                  headers={"Content-Type": "application/json"},
                                  method="POST")


def parse_answer(data):
    """Check the Overseer's JSON answer and return (winner, rationale)."""
    answer = json.loads(data.decode("utf-8"))
    if not isinstance(answer, dict):
        raise ValueError("the answer is not a JSON object")
    winner = answer.get("winner")
    rationale = answer.get("rationale")
    # type() and not isinstance(), because True would pass as the number 1
    if type(winner) is not int or winner not in (0, 1):
        raise ValueError(f"bad winner: {winner!r}")
    if not isinstance(rationale, str):
        raise ValueError("the rationale is missing")
    return winner, rationale


def read_retry_after(headers):
    """Return the seconds in the Retry-After header, or None if there are none."""
    try:
        return max(0.0, float(headers.get("Retry-After")))
    except (TypeError, ValueError):
        return None


def judge(name0, text0, name1, text1, url=OVERSEER_URL,
          request_timeout=REQUEST_TIMEOUT_SECONDS,
          total_deadline=TOTAL_DEADLINE_SECONDS,
          retry_delay=RETRY_DELAY_SECONDS, on_retry=None):
    """Ask the Overseer who wins. Returns (winner, rationale), winner is 0 or 1.

    This call blocks for several seconds, so run it in its own thread.
    on_retry, if given, is called with a short text each time we try again.
    """
    request = build_request(url, name0, text0, name1, text1)
    end_time = time.monotonic() + total_deadline
    delay = retry_delay
    problem = "no time left to ask"

    for attempt in range(1, MAX_ATTEMPTS + 1):
        time_left = end_time - time.monotonic()
        if time_left <= 0:
            break

        retry_after = None
        try:
            timeout = min(request_timeout, time_left)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return parse_answer(response.read())
        except urllib.error.HTTPError as error:
            # The Overseer answered, but with an error status
            problem = f"HTTP status {error.code}"
            if error.code not in RETRY_STATUS_CODES:
                break    # our request is wrong, asking again will not help
            retry_after = read_retry_after(error.headers)
        except (OSError, http.client.HTTPException) as error:
            # Down, restarting, too slow, or the connection was cut
            problem = f"cannot reach it ({error})"
        except ValueError as error:
            problem = f"bad answer ({error})"

        if attempt == MAX_ATTEMPTS:
            break

        # If the Overseer said how long to wait, do what it says
        wait = delay if retry_after is None else retry_after
        delay *= 2
        if time.monotonic() + wait >= end_time:
            break
        if on_retry is not None:
            on_retry(f"Overseer problem: {problem}. Trying again in {wait:g} s")
        time.sleep(wait)    # sleeping uses no CPU

    raise OverseerError(f"The Overseer is unavailable: {problem}")
