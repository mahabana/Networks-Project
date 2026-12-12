# Database, registration, metrics and benchmarks (Jana Mohammed)

Files: `server/storage.py`, `server/metrics.py`, `benchmarks/`, `tests/test_storage.py`,
`tests/test_persistence.py`, `tests/test_accounts.py`, `tests/run_all_tests.py`.

## Storage (additional feature: persistent database)

- **SQLite**, one file `server/chat.db`. No installation, survives restarts, transactional.
- Same interface as before, so `server.py` did not have to change:
  `save_pending(msg)`, `get_pending(user)`, `mark_delivered(msg_id, user)`.
- Table `messages(msg_id PRIMARY KEY, sender, receiver, text, ts, delivered, delivered_at)`.
  A message is **never deleted**: the ACK sets `delivered = 1`. The table is therefore the
  full history, readable from any device after login.
- Table `users(username PRIMARY KEY, salt, password_hash, created_at)`.
- The `text` column is stored exactly as received and never read or changed. Encrypted messages (base64, about 1.33 x the text length + 54 characters) are therefore stored as they come; SQLite `TEXT` has no length limit that matters here (tested with 133 KB).
- Indexes on `(receiver, delivered)` for the offline queue and on `(sender, receiver, ts)` for history.
- Settings: WAL mode (reads do not block writes) and `synchronous=NORMAL` (safe with WAL, avoids
  a disk flush on every message). One connection per thread, one lock for writers.

## Reliability

- **No duplication:** `msg_id` is the primary key and `INSERT OR IGNORE` is used, so a repeated
  message is not stored twice. This also holds after a restart (the server reloads the ids).
- **No loss / sync on reconnect:** a message is stored before the server forwards it. It stays
  `delivered = 0` until the recipient's ACK, so `get_pending` returns it again at every login
  until it is confirmed. Messages come back oldest first.
- Only the recipient can confirm a message (`mark_delivered` checks the receiver).

## Registration and login

- `login(user, password)`: a first login with a password creates the account; a registered name
  always needs the password; without a password a free name is a guest (old clients keep working).
- Passwords are never stored. Each user has a random 16-byte **salt** and the stored value is
  `scrypt(password, salt)` (a deliberately slow, memory-hard function). Comparison is constant-time,
  and an unknown user costs the same time as a wrong password.
- Message formats for the server and client: `docs/protocol_proposal.md`.

## Real-time metrics

- Counters: active and peak connections, connects/disconnects, messages received and delivered,
  duplicates dropped, errors, bytes in and out, messages per second (5-second sliding window),
  server processing time (average and p95).
- Messages and bytes are also counted **per protocol** (`json`, `compact`): `metrics.message_received(nbytes, proto.name)` and `metrics.message_delivered(nbytes, proto.name)`. A call without a protocol counts as `json`.
- Served by the server at `/stats` (JSON, with `by_protocol`) and `/metrics` (live page for a phone, with a per-protocol table).
- Thread-safe, constant time per event, so measuring does not slow the server.

## Benchmarks

- `benchmarks/run_benchmarks.py` measures **latency** (sender to receiver and to ACK) and
  **scalability** (5, 25, 50, 100 clients: throughput, latency, lost messages).
- **Additional-feature comparison:** the same real server with in-memory storage and with SQLite.
- **Network conditions:** the same latency test over Wi-Fi, near and far from the router.
- **Protocol and encryption comparison:** `--protocols` measures JSON plain and JSON encrypted; `--protocols --with-compact` also measures Raghad's compact format (needs the server to accept `?proto=compact`). Encryption uses the same cipher as the browser code (XSalsa20-Poly1305 via PyNaCl); the benchmark reports latency, bytes per frame and throughput.
- Results are written to `benchmarks/results/*.csv` and to `docs/performance_results.md`
  (tables and conditions of every run).

## Tests

- 23 unit tests (storage, login, history, metrics), a restart test with the real server code,
  an accounts/history/metrics test, and the team's own tests run against a fresh database.
  One command: `python tests/run_all_tests.py`.

## Limits

- SQLite has one writer at a time: write throughput has an upper limit (visible in the benchmark).
- Passwords are checked, but traffic is not encrypted by the database layer (encryption is a separate feature).
