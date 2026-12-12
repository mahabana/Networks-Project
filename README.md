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
Find the laptop's address with `ipconfig` (the IPv4 address of the Wi-Fi adapter). Windows Firewall must allow TCP port 8080 on a Private network:

```powershell
New-NetFirewallRule -DisplayName "Chat Server 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private
```

Server metrics: `http://<laptop-ip>:8080/metrics`. Tests: `python tests/run_all_tests.py`. To start with an empty history, stop the server and delete `server/chat.db*`.

## Team and Responsibilities

| Member | Responsibility |
|---|---|
| Maha Tamer | Server core and transport layer |
| Raghad Ayman | Application-layer protocols and encryption |
| Jana Reda | Client and UI |
| Jana Mohammed | Database, registration, metrics and benchmarking |

## Protocol A: JSON (client and server contract) 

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
| Server to client | `{"type":"login_ok","status":"registered"} or {"type":"login_ok","status":"ok"}` | Sent only if the login contained a password |
| Server to client | `{"type":"error","reason":"bad_password"}` | Login refused. Other reasons: `password_required`, `invalid_username`, `invalid_registration` |
| Client to server | `{"type":"history","with":"bob","limit":50,"before":1760000000.0}` | Ask for the conversation with bob. `limit` and `before` are optional |
| Server to client | `{"type":"history","with":"bob","messages":[...]}` | Both directions, oldest first. Each entry has the same fields as a `msg` |

The client chooses the protocol in the connection address: `ws://<laptop-ip>:8080/ws?proto=compact` for the compact format, and no parameter (or proto=json) for JSON. Each connection keeps its own protocol, so clients of both kinds can chat with each other. The second protocol is described in Raghad's section.

## Client Rules (needed for no loss and no duplication)

1. Generate a new UUID as `msg_id` for each new message.
2. If no ACK for a `msg_id` arrives within 3 seconds, resend the same message with the same `msg_id`.
3. After displaying a received message, send an ACK with its `msg_id`.
4. Remember the `msg_id` values already displayed, and ignore a repeated one (but still send the ACK).
5. After the connection drops, reconnect and send `login` again.

## Network and Transport Layer Design (Maha Tamer)

### Network layer

- Topology: star. One laptop is the server and each phone is a client. All devices join the same Wi-Fi network (or a phone hotspot), so each has a private IPv4 address.
- The server binds to `0.0.0.0:8080`, which means it accepts connections on every network interface. Phones reach it through the laptop's local IP address.
- A Windows Firewall inbound rule allows TCP port 8080 on Private networks.
- Known limits: the laptop's address comes from DHCP and can change, so it is checked before each demo. Some university Wi-Fi networks isolate clients from each other, so a phone hotspot is the fallback.

### Transport layer

- Protocol: TCP, used through WebSocket. A browser page cannot open a raw TCP socket, and a WebSocket is a long-lived two-way connection built on TCP.
- Concurrency: Python `asyncio` with one task per connected client. While one client is idle, the same thread serves the others. The shared registry needs no locks.
- Registry: a dictionary `username -> WebSocket` records who is online and is used for routing.
- Heartbeat: the server pings every 5 seconds. A phone that loses Wi-Fi without closing is detected and removed in about 8 seconds.
- Closed sockets: every client runs in its own `try/except/finally`. On a clean or abrupt close, only that client is removed, and the others are not affected. A failed send is caught inside `deliver`, so it never breaks the sender.

### Reliability (no loss, no duplication)

- Every message carries a unique `msg_id` created by the sender.
- The server stores the message first, then sends an ACK to the sender.
- If the sender gets no ACK within 3 seconds, it sends the same message again with the same `msg_id`.
- The server keeps a set of processed `msg_id` values. A repeated ID is acknowledged again but not forwarded again.
- The recipient sends its own ACK. The server marks the stored message as delivered only after this ACK, and the message stays in the database as chat history.
- The recipient ignores a `msg_id` it has already shown. Retries plus de-duplication give "at least once" delivery that behaves as "exactly once".

### Offline queue

- A message for an offline user stays in pending storage.
- At login, the server sends all pending messages of that user, oldest first, without any manual refresh.
- Storage sits behind three functions (`save_pending`, `get_pending`, `mark_delivered`) and is implemented with SQLite, so pending messages survive a server restart.

### Design decisions

| Decision | Alternative | Reason |
|---|---|---|
| WebSocket over TCP | Raw TCP, UDP | Browsers cannot open raw sockets. TCP gives ordered, retransmitted delivery. UDP would need our own reliability |
| `asyncio` | One thread per client | No locks for shared data and a low cost per client |
| `msg_id` created by the client | Created by the server | A retry must carry the same ID even when the first ACK was lost |
| Store, then ACK | ACK, then store | A crash between the two steps would lose a message the sender believes was delivered |
| Mark as delivered after the recipient's ACK | Mark as delivered after the push | A push can fail without the server noticing |
| `msg_id` is the primary key of the stored messages | Keep processed IDs only in memory | Processed IDs survive a restart, so a late retry is still recognized as a duplicate |

### Known limitations

-  One server process, so the server is a single point of failure. Pending messages and processed IDs are stored in the database and survive a restart.
- Registered users log in with a password. A guest can still log in with a free name and no password, so a guest name is not protected.
- Passwords and messages travel unencrypted on the local network (ws://, not TLS). Only the stored passwords are hashed. Message text can be encrypted end to end by the clients (see the encryption section).

## Database, registration, metrics and benchmarks (Jana Mohammed)

- **Storage:** SQLite file `server/chat.db` behind `save_pending`, `get_pending` and `mark_delivered`. A message is never deleted: the recipient's ACK sets `delivered = 1`, so the table is the full history, readable from any device. The `text` field is stored exactly as received (encrypted text stays opaque to the server).
- **Reliability:** `msg_id` is the primary key (no duplication, also after a restart). A message is stored before it is forwarded and stays pending until the recipient's ACK (no loss).
- **Registration:** the first login with a password creates the account. Passwords are stored as salted scrypt hashes. A registered name always needs its password; a guest can still use a free name.
- **Metrics:** `/metrics` (live page) and `/stats` (JSON): connections, messages, duplicates, errors, bytes, messages per second and processing time.
- **Tests:** `python tests/run_all_tests.py` (fresh database for each test).

**Performance.** Conditions: Windows 11, Python 3.15.3; server and load generator on the same laptop (loopback, no Wi-Fi); 1 sender and 1 receiver for latency; N clients sending as fast as possible for throughput. No message was lost in any run.

| Persistent database vs in-memory | In-memory | SQLite |
|---|---|---|
| Latency, avg / p95 (ms) | 0.255 / 0.313 | 0.467 / 0.607 |
| Throughput, 25 clients (msg/s) | 19,995 | 5,553 |
| Throughput, 100 clients (msg/s) | 27,948 | 6,010 |
| p95 latency, 100 clients (ms) | 61.447 | 324.356 |

| Protocol / text | Latency avg (ms) | p95 (ms) | Frame (bytes) | Throughput, 25 clients (msg/s) |
|---|---|---|---|---|
| json_plain | 0.474 | 0.497 | 156 | 4,929 |
| json_encrypted | 0.443 | 0.516 | 232 | 4,093 |
| compact_plain | 0.456 | 0.514 | 120 | 3,834 |
| compact_encrypted | 0.556 | 0.668 | 206.4 | 3,781 |

Reading the results:
- The database adds about 0.21 ms per message. SQLite throughput levels off near 6,010 msg/s because it accepts one writer at a time, far above what a few phones send. In return, messages survive a restart and the history is kept.
- Encryption (JSON): frames are 49% larger (156 to 232 bytes). The latency difference (0.474 vs 0.443 ms) is within normal run-to-run variation, so encryption adds no measurable delay at this message size.
- Compact vs JSON (plain text): frames are 23% smaller (156 vs 120 bytes), but average latency is about the same (0.474 vs 0.456 ms).
- Compact vs JSON (encrypted text): frames are only 11% smaller (232 vs 206.4 bytes), because encrypted base64 contains `+`, `/` and `=`, which compact has to percent-escape. Average latency is higher (0.556 vs 0.443 ms) and throughput is lower, because the compact encoder runs in Python on the server. Compact saves bandwidth, not time, in this test.
- Full tables, conditions and CSV files: `docs/performance_results.md`, `benchmarks/results/`. Details of the design: `docs/database_design.md`.

## Client and UI Design (Jana Reda)

- **Structure:** plain HTML, CSS and JavaScript (ES modules), no framework. `store.js` holds the data, `ui.js` only draws, `connection.js` handles login, ACK, resend, reconnect, history and encryption, `transports/ws.js` is the WebSocket, and `app.js` connects them. The WebSocket address is built from `location.host`, so no IP address is written in the code.
- **Chat logs:** one conversation per user. An incoming message goes to its sender's conversation, an outgoing one to its recipient's. Only the open chat is drawn; the others show an unread badge.
- **Display:** text is inserted with `textContent` (`pre-wrap`, `dir="auto"`), so Arabic, quotes, braces and line breaks appear exactly as typed. `…` waits for the server's ACK and `✓` means the server has the message; the protocol has no delivery receipt.
- **No loss:** each message has a unique `msg_id` and stays in a pending list. It is resent with the same ID (and the same ciphertext) every 3 s until its ACK arrives, and again after every reconnect.
- **No duplication:** every received message is ACKed, even a repeat, and its `msg_id` is remembered, so it is shown once. Chats and IDs are saved in `localStorage`.
- **Reconnect:** retry every 1.5 s, and at once when the browser reports `online` or the tab becomes visible. `login` is sent after every connection, and the server replays missed messages.
- **Login and history:** optional password. With a password the client waits for `login_ok`; a refused login shows a message and stops the reconnecting. A `history` request is sent when a chat opens, and messages already shown are skipped. An empty password joins as a guest.
- **Encryption:** an optional shared passphrase, typed on every phone, makes a key in the browser (`clientcrypto.js`, tweetnacl secretbox). Text is encrypted before sending and decrypted for display, so the server only relays ciphertext. A wrong passphrase shows "[could not decrypt]".
- **Secrets stay in memory:** the passphrase is never sent or saved; the password is sent only in the login message and never saved. A reload asks for them again.
- **Protocol selector:** the login screen picks `json` or `compact` (`protocols.js`, `?proto=` in the WebSocket address). Compact has no password, `login_ok` or history messages, so it is guest-only without history.
- **Limits:** no user list or online status (not in the protocol); no list of conversations, so on a new device type the other user's name to load that history; the same username on two devices disconnects the first; saved chats on the device are plain text.

## Repository Layout

| Folder or file | Content |
|---|---|
| `server/` | `server.py` (connections, routing, reliability), `storage.py` (SQLite), `metrics.py`, `protocols.py` |
| `client/` | The web client (HTML, CSS, JavaScript) and the encryption files |
| `tests/` | Automated tests (`run_all_tests.py` runs all) |
| `benchmarks/` | Performance measurements |
| `docs/` | Design notes, results and the PDF report |