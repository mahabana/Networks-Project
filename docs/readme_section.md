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
| json_plain | 0.507 | 0.577 | 156 | 4,994 |
| json_encrypted | 0.408 | 0.454 | 232 | 4,519 |

Reading the results:
- The database adds about 0.21 ms per message. SQLite throughput levels off near 6,010 msg/s because it accepts one writer at a time, far above what a few phones send. In return, messages survive a restart and the history is kept.
- Encryption (JSON): +-0.099 ms average latency per message (-20%) and 49% larger frames (156 to 232 bytes).
- Full tables, conditions and CSV files: `docs/performance_results.md`, `benchmarks/results/`. Details of the design: `docs/database_design.md`.
