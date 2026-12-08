# Networks Project: Real-Time Messaging System

CSEN 503, Winter 2026. One laptop runs the server. Phones connect as clients.

## Quick Start

Install Python 3.10 or newer, then create the environment and install the packages.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS or Linux:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Start the server:

```
python server/server.py
```

On each phone, open `http://<laptop-ip>:8080` in the browser.

## Team and Responsibilities

| Member | Responsibility |
|---|---|
| Maha Tamer | Server core and transport layer |
| Raghad Ayman | Application-layer protocols and encryption |
| Jana Reda | Client and UI |
| Jana Mohammed | Database, registration, metrics and benchmarking |

## Protocol Contract (client and server)

Transport: WebSocket at `ws://<laptop-ip>:8080/ws`. Every message is one JSON text.

| Direction | Message | Meaning |
|---|---|---|
| Client to server | `{"type":"login","user":"alice"}` | Register this connection as alice |
| Client to server | `{"type":"msg","msg_id":"<uuid>","to":"bob","text":"hi"}` | Send a message |
| Server to client | `{"type":"ack","msg_id":"<uuid>"}` | Server received your message |
| Server to client | `{"type":"msg","msg_id":"<uuid>","from":"alice","to":"bob","text":"hi","ts":1760000000.0}` | A message for you |
| Client to server | `{"type":"ack","msg_id":"<uuid>"}` | Client received and displayed this message |
| Server to client | `{"type":"error","reason":"..."}` | The server could not process a message |

## Client Rules (needed for no loss and no duplication)

1. Generate a new UUID as `msg_id` for each new message.
2. If no ACK for a `msg_id` arrives within 3 seconds, resend the same message with the same `msg_id`.
3. After displaying a received message, send an ACK with its `msg_id`.
4. Remember the `msg_id` values already displayed, and ignore a repeated one (but still send the ACK).
5. After the connection drops, reconnect and send `login` again.