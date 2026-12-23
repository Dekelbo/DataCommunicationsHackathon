# The Last Hackathon on Earth

Intro to Computer Networks, 2026. A client-server program in Python 3 (standard library only).

A **Terminal** (client) sends a citizen's petition to a **Depot** (server). The Depot pairs two petitions, asks the **Overseer** (a REST service run by the course staff) who wins, and sends the result to both Terminals.

**Status:** the packet formats are done. The Depot and the Terminal are not written yet.

## Files

| File | Contents |
|---|---|
| `protocol.py` | protocol constants, building and reading packets, exact TCP reading |
| `tests/test_protocol.py` | unit tests for `protocol.py` |

## Running the tests

From the project folder:

```
python3 -m unittest discover -s tests -v
```

On Windows use `python` instead of `python3`.

## Protocol in brief

All numbers are big-endian and all text is UTF-8. Every packet starts with the magic cookie `0xabcddcba`. Names take 32 bytes, padded with zeros.

| Packet | Transport | Fields (bytes) |
|---|---|---|
| Offer, Depot to Terminal | UDP broadcast, port 13137 | cookie 4, type `0x2` 1, TCP port 2, depot name 32 |
| Petition, Terminal to Depot | TCP | cookie 4, type `0x3` 1, citizen name 32, length 2, text (1 to 1024) |
| Verdict, Depot to Terminal | TCP | cookie 4, type `0x4` 1, result 1, rival name 32, length 2, rationale |

Result: `0x1` granted, `0x0` denied, `0xF` Overseer unavailable.
