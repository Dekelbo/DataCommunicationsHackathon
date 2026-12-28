# The Last Hackathon on Earth

Our project for Intro to Computer Networks, 2026.

Citizens ask for food, and only one of each two gets it. A **Terminal** (client) sends a citizen's petition to a **Depot** (server). The Depot pairs two petitions, asks the **Overseer** (the course staff's server) who wins, and sends the answer back to both Terminals.

Both the Depot and the Terminal work. In the lab the Terminal has worked with other teams' Depots. We still have to test it there with our own Depot.

You only need Python 3. We don't use any extra packages.

## Folders

| Folder or file | What's in it |
|---|---|
| `common/` | `protocol.py`: the packet formats, and reading a full packet from TCP |
| | `screen.py`: printing text safely |
| `terminal/` | `main.py`: the Terminal itself |
| | `network.py`: finding a Depot and sending the petition |
| | `ui.py`: questions, results and score |
| `depot/` | `server.py`: the Depot itself |
| | `overseer_client.py`: asking the Overseer, including retries |
| | `ui.py`: what the Depot prints |
| `tests/` | the tests, and `mock_overseer.py`, a fake Overseer for working at home |
| `best-petition.txt` | our best petition |
| `worst-petition.txt` | the petition of our fake rival |

## How to run

Run all commands from the project folder. On Windows, type `python` instead of `python3`.

### In the lab

```
python3 -m depot.server
```

The Depot prints its IP address and starts sending offers. Press Ctrl+C to stop it.

Our Depot is called **DeliciousRouter**. You can give it another name with `--name "My Depot"`.

Then, in another terminal, start a Terminal:

```
python3 -m terminal.main
```

Type your name and your petition. The Terminal finds a Depot, waits for the answer and asks again. To play against each other, run two Terminals.

After each verdict the Terminal shows the score since it started, for example:

```
Rations won: 2 of 3 (1 without a verdict)
```

That means 2 wins and 1 loss. A round where the Overseer didn't answer (`0xF`) is not a win or a loss, so it is counted separately. The part in brackets appears only if there was such a round.

The Terminal takes the first offer it hears, and in the lab that can be another team's Depot. To use only one Depot, give its exact name:

```
python3 -m depot.server --name "My Depot"
python3 -m terminal.main --depot "My Depot"
```

Run the two commands in different terminals. Use this to test our own Depot or for the demo. If no Depot has that name, the Terminal keeps waiting (Ctrl+C stops it).

### At home

The real Overseer only works in the lab, so start the fake one in one terminal:

```
python3 tests/mock_overseer.py
```

the Depot in another:

```
python3 -m depot.server --overseer http://127.0.0.1:8000/adjudicate
```

and one or two Terminals:

```
python3 -m terminal.main
```

### Tests

```
python3 -m unittest discover -s tests -v
```

## How it works

1. Once a second, the Depot broadcasts an offer over UDP (port 13137) with its name and TCP port.
2. A Terminal connects to that port over TCP and sends a petition.
3. The Depot waits for a second petition. If none arrives within 30 seconds, it uses a fake rival.
4. The Depot sends both petitions to the Overseer (HTTP). If it fails, the Depot tries again a few times.
5. Each Terminal gets a verdict, and the connection is closed.

## Packets

Every packet starts with `0xabcddcba`. Numbers are big-endian and text is UTF-8. Names are always 32 bytes, filled with zeros at the end.

| Packet | Sent over | Fields (size in bytes) |
|---|---|---|
| Offer (Depot to Terminal) | UDP | magic 4, type `0x2` 1, TCP port 2, Depot name 32 |
| Petition (Terminal to Depot) | TCP | magic 4, type `0x3` 1, citizen name 32, text length 2, text (1 to 1024) |
| Verdict (Depot to Terminal) | TCP | magic 4, type `0x4` 1, result 1, rival name 32, rationale length 2, rationale |

The result is `0x1` (you won), `0x0` (you lost) or `0xF` (the Overseer didn't answer).
