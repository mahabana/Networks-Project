# Performance results (Member 4)

Generated automatically by `benchmarks/run_benchmarks.py` from the CSV files in `benchmarks/results/`. Every number comes from a real run; the conditions of each run are listed in section 1.

## 1. Conditions of each run

| Run | Date | Machine | Conditions |
|---|---|---|---|
| in_memory | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |
| sqlite | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |
| json_plain | 2026-12-12 01:20 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |
| json_encrypted | 2026-12-12 01:20 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |
| compact_plain | 2026-12-12 01:20 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |
| compact_encrypted | 2026-12-12 01:20 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |

Latency test: 1 sender and 1 receiver, messages one after another (first 20 are a warm-up and not counted). Scalability test: N clients all send as fast as they can to random other clients. Message size and counts are in the CSV files.

## 2. Latency

Delivery = time from send until the receiver gets the message. ACK = time until the sender gets the server's ACK.

| Run | Messages | Avg (ms) | Median (ms) | p95 (ms) | Max (ms) | ACK avg (ms) |
|---|---|---|---|---|---|---|
| in_memory | 200 | 0.255 | 0.245 | 0.313 | 0.522 | 0.243 |
| sqlite | 200 | 0.467 | 0.406 | 0.607 | 3.691 | 0.455 |
| json_plain | 200 | 0.474 | 0.408 | 0.497 | 12.567 | 0.462 |
| json_encrypted | 200 | 0.443 | 0.399 | 0.516 | 10.369 | 0.417 |
| compact_plain | 200 | 0.456 | 0.391 | 0.514 | 13.01 | 0.44 |
| compact_encrypted | 200 | 0.556 | 0.467 | 0.668 | 14.894 | 0.512 |

## 3. Scalability (number of simultaneous clients)

**in_memory**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 2746.7 | 2.18 | 2.669 | 2.699 |
| 25 | 500 | 0 | 19995.3 | 10.011 | 13.782 | 14.647 |
| 50 | 1000 | 0 | 28985.5 | 22.027 | 29.823 | 31.84 |
| 100 | 2000 | 0 | 27948.4 | 44.91 | 61.447 | 66.316 |

**sqlite**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 3469.1 | 9.133 | 10.401 | 10.489 |
| 25 | 500 | 0 | 5553.1 | 52.288 | 64.838 | 65.342 |
| 50 | 1000 | 0 | 6028.1 | 102.684 | 149.109 | 151.035 |
| 100 | 2000 | 0 | 6010.3 | 268.898 | 324.356 | 331.85 |

**json_plain**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 2709.9 | 9.895 | 11.389 | 11.41 |
| 25 | 500 | 0 | 4929.2 | 50.149 | 70.873 | 71.702 |
| 50 | 1000 | 0 | 5415.3 | 131.583 | 150.445 | 153.079 |
| 100 | 2000 | 0 | 5499.6 | 291.838 | 354.37 | 361.523 |

**json_encrypted**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 1620.9 | 24.099 | 27.25 | 27.529 |
| 25 | 500 | 0 | 4092.9 | 86.937 | 99.189 | 101.125 |
| 50 | 1000 | 0 | 4696.9 | 169.538 | 195.391 | 199.536 |
| 100 | 2000 | 0 | 4813.4 | 286.618 | 395.502 | 405.981 |

**compact_plain**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 4467.6 | 20.987 | 21.992 | 22.092 |
| 25 | 500 | 0 | 3833.5 | 87.54 | 106.781 | 107.992 |
| 50 | 1000 | 0 | 4385.8 | 160.478 | 207.716 | 210.243 |
| 100 | 2000 | 0 | 4955.7 | 331.727 | 397.72 | 402.503 |

**compact_encrypted**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 1616.7 | 24.09 | 27.447 | 27.618 |
| 25 | 500 | 0 | 3781.1 | 104.411 | 127.167 | 128.13 |
| 50 | 1000 | 0 | 4094.4 | 204.224 | 236.55 | 242.022 |
| 100 | 2000 | 0 | 4155.8 | 289.479 | 421.986 | 429.577 |

- Messages lost in all scalability runs: **0**.

## 4. Additional feature: persistent database (SQLite) vs in-memory

- Average delivery latency: 0.255 ms in memory vs 0.467 ms with SQLite (p95: 0.313 vs 0.607 ms).
- SQLite adds about 0.212 ms per message (83% of the in-memory latency).
- At 100 clients: throughput 27948.4 msg/s in memory vs 6010.3 msg/s with SQLite; p95 latency 61.447 vs 324.356 ms.
- What it buys: messages survive a server restart and the full history stays available (in memory, a restart loses every unconfirmed message).

## 5. Application protocol and encryption

Same server (SQLite storage), same test, different message format and text encryption. Frame = size in bytes of one msg frame sent by a client; the encrypted text is base64 (nonce 24 B + tag 16 B + text, x 4/3).

| Variant | Avg (ms) | p95 (ms) | Frame (bytes) | Throughput, 25 clients (msg/s) | p95, 25 clients (ms) |
|---|---|---|---|---|---|
| json_plain | 0.474 | 0.497 | 156 | 4929.2 | 70.873 |
| json_encrypted | 0.443 | 0.516 | 232 | 4092.9 | 99.189 |
| compact_plain | 0.456 | 0.514 | 120 | 3833.5 | 106.781 |
| compact_encrypted | 0.556 | 0.668 | 206.4 | 3781.1 | 127.167 |

- Encryption (JSON): frames are 49% larger (156 to 232 bytes). The latency difference (0.474 vs 0.443 ms) is within normal run-to-run variation, so encryption adds no measurable delay at this message size.
- Compact vs JSON (plain text): frames are 23% smaller (156 vs 120 bytes), but average latency is about the same (0.474 vs 0.456 ms).
- Compact vs JSON (encrypted text): frames are only 11% smaller (232 vs 206.4 bytes), because encrypted base64 contains `+`, `/` and `=`, which compact has to percent-escape. Average latency is higher (0.556 vs 0.443 ms) and throughput is lower, because the compact encoder runs in Python on the server. Compact saves bandwidth, not time, in this test.

## Limits of these measurements

- Loopback runs (section 2-4) exclude the network, so they show the cost of the server and the database only.
- The load generator is one Python process; at high client counts part of the measured delay can come from the generator itself.
- SQLite accepts one writer at a time, so write throughput has an upper limit.
- Encryption is done by the benchmark client in Python (same cipher as the browser code); a phone browser has a different speed. The key derivation from the passphrase (once per login) is not included.
