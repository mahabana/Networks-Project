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
