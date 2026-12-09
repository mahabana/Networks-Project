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
| Client to server | `{"type":"login","user":"alice","password":"..."}` | Same login, with an optional password. The first login with a password registers the account. A registered name always needs its password. A free name without a password is a guest (old behaviour) |
| Server to client | `{"type":"login_ok","status":"registered"}` or `"ok"` | Sent only if the login contained a password |
| Server to client | `{"type":"error","reason":"bad_password"}` | Login refused. Other reasons: `password_required`, `invalid_username`, `invalid_registration` |
| Client to server | `{"type":"history","with":"bob","limit":50,"before":1760000000.0}` | Ask for the conversation with bob. `limit` and `before` are optional |
| Server to client | `{"type":"history","with":"bob","messages":[...]}` | Both directions, oldest first. Each entry has the same fields as a `msg` |

## Client Rules (needed for no loss and no duplication)

1. Generate a new UUID as `msg_id` for each new message.
2. If no ACK for a `msg_id` arrives within 3 seconds, resend the same message with the same `msg_id`.
3. After displaying a received message, send an ACK with its `msg_id`.
4. Remember the `msg_id` values already displayed, and ignore a repeated one (but still send the ACK).
5. After the connection drops, reconnect and send `login` again.

## Network and Transport Layer Design (Member 1)

### Network layer

- Topology: star. One laptop is the server and each phone is a client. All devices join the same Wi-Fi network (or a phone hotspot), so each has a private IPv4 address.
- The server binds to `0.0.0.0:8080`, which means it accepts connections on every network interface. Phones reach it through the laptop's local IP address.
- A Windows Firewall inbound rule allows TCP port 8080 on Private networks.
- Known limits: the laptop's address comes from DHCP and can change, so it is checked before each demo. Some university Wi-Fi networks isolate clients from each other, so a phone hotspot is the fallback.

### Transport layer

- Protocol: TCP, used through WebSocket. A browser page cannot open a raw TCP socket, and a WebSocket is a long-lived two-way connection built on TCP.
- Concurrency: Python `asyncio` with one task per connected client. While one client is idle, the same thread serves the others. The shared registry needs no locks.
- Registry: a dictionary `username -> WebSocket` records who is online and is used for routing.
- Heartbeat: the server pings every 20 seconds. A phone that loses Wi-Fi without closing is detected and removed in about 30 seconds.
- Closed sockets: every client runs in its own `try/except/finally`. On a clean or abrupt close, only that client is removed, and the others are not affected. A failed send is caught inside `deliver`, so it never breaks the sender.

### Reliability (no loss, no duplication)

- Every message carries a unique `msg_id` created by the sender.
- The server stores the message first, then sends an ACK to the sender.
- If the sender gets no ACK within 3 seconds, it sends the same message again with the same `msg_id`.
- The server keeps a set of processed `msg_id` values. A repeated ID is acknowledged again but not forwarded again.
- The recipient sends its own ACK. The server deletes the stored message only after this ACK.
- The recipient ignores a `msg_id` it has already shown. Retries plus de-duplication give "at least once" delivery that behaves as "exactly once".

### Offline queue

- A message for an offline user stays in pending storage.
- At login, the server sends all pending messages of that user, oldest first, without any manual refresh.
- Storage sits behind three functions (`save_pending`, `get_pending`, `mark_delivered`), so the in-memory version can be replaced by the database.

### Design decisions

| Decision | Alternative | Reason |
|---|---|---|
| WebSocket over TCP | Raw TCP, UDP | Browsers cannot open raw sockets. TCP gives ordered, retransmitted delivery. UDP would need our own reliability |
| `asyncio` | One thread per client | No locks for shared data and a low cost per client |
| `msg_id` created by the client | Created by the server | A retry must carry the same ID even when the first ACK was lost |
| Store, then ACK | ACK, then store | A crash between the two steps would lose a message the sender believes was delivered |
| Delete after the recipient's ACK | Delete after the push | A push can fail without the server noticing |
| Keep `msg_id` after deletion | Forget it | A late retry would otherwise be delivered a second time |

### Known limitations

- Until the database is connected, pending messages and processed IDs are in memory and are lost on a server restart.
- One server process. There is no authentication in the core, so any client can claim any name.

## Client and UI Design (Member 3)

### Structure

- Plain HTML, CSS and JavaScript (ES modules), no framework. The WebSocket address is built from `location.host`, so no IP address is written in the code.
- `store.js` keeps the data, `ui.js` only draws, `connection.js` handles login, ACK, resend, reconnect and history, `transports/ws.js` is the real WebSocket, `transports/mock.js` is a fake server for tests, and `app.js` connects them.
- Test tools: `?mock=1` uses the fake server, `?debug=1` adds a button that sends messages 1 to 20.

### Chat logs and display

- One conversation per user. An incoming message goes to its sender's conversation and an outgoing one to its recipient's. Only the open conversation is drawn; the others show an unread badge.
- Text is inserted with `textContent`, with `pre-wrap` and `dir="auto"`, so Arabic, quotes, braces and line breaks appear exactly as typed.
- Message states: `…` waits for the server's ACK, `✓` means the server has the message (stored if the recipient is offline). The protocol has no delivery receipt.

### Reliability on the client

- No loss: each message gets a unique `msg_id` and stays in a pending list. It is resent with the same ID every 3 s until its ACK arrives, and again after every reconnect.
- No duplication: every received message is ACKed, even a repeat, and its `msg_id` is remembered, so it is never shown twice. Chats and remembered IDs are kept in `localStorage` and survive a page reload.
- Reconnect: the client retries every 1.5 s, and at once when the browser reports `online` or the tab becomes visible again. It sends `login` after every connection, and the server then replays missed messages.
- `crypto.randomUUID` does not exist on plain `http://` pages, so IDs fall back to user + timestamp + random text.

### Login and history

- The login screen has an optional password. With a password the client waits for `login_ok` (`registered` or `ok`); with an empty password it joins as a guest at once.
- A refused login (`bad_password`, `password_required`, `invalid_username`, `invalid_registration`) shows a message on the login screen and stops the automatic reconnect, so a wrong password is not retried in a loop.
- The password is kept in memory only (it is needed for the automatic re-login after a dropped connection) and is never saved, so after a page reload a password user logs in again. A guest logs back in by itself.
- When a chat is opened the client sends a `history` request. Messages already shown (same `msg_id`) are skipped, and new ones are inserted in time order without an unread badge.

### Known limitations

- No user list or online status, because the protocol has none.
- No message lists a user's conversations, so on a new device the chat list starts empty; typing the other user's name loads that history.
- The same username on two devices disconnects the first one (server behaviour).

## Database, registration, metrics and benchmarks (Jana Mohammed)

- **Storage:** SQLite file `server/chat.db` behind the same three functions (`save_pending`, `get_pending`, `mark_delivered`). Messages survive a server restart.
- **History:** a message is never deleted; the ACK sets `delivered = 1`. The table is the full history, readable from any device.
- **No duplication:** `msg_id` is the primary key; a repeated message is ignored, even after a restart.
- **No loss:** a message is stored before it is forwarded and stays pending until the recipient's ACK; it is sent again at every login until confirmed.
- **Registration:** salted scrypt password hashes (never plain text). Format proposal: `docs/protocol_proposal.md`.
- **Metrics:** `server/metrics.py` counts connections, messages, duplicates, errors, bytes, messages per second and processing time; shown at `/metrics` and `/stats`.
- **Benchmarks:** `python benchmarks/run_benchmarks.py` measures latency and scalability and compares in-memory vs SQLite; results in `docs/performance_results.md`.
- **Tests:** `python tests/run_all_tests.py` (uses a fresh temporary database for each test).
- Details: `docs/database_design.md`.
