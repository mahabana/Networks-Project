# Performance results (Member 4)

Generated automatically by `benchmarks/run_benchmarks.py` from the CSV files in `benchmarks/results/`. Every number comes from a real run; the conditions of each run are listed in section 1.

## 1. Conditions of each run

| Run | Date | Machine | Conditions |
|---|---|---|---|
| in_memory | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |
| sqlite | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |
| json_plain | 2026-12-10 13:51 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |
| json_encrypted | 2026-12-10 13:51 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); real server with SQLite storage; text is encrypted/decrypted by the benchmark client (XSalsa20-Poly1305, as in the browser code) when the label says encrypted |

Latency test: 1 sender and 1 receiver, messages one after another (first 20 are a warm-up and not counted). Scalability test: N clients all send as fast as they can to random other clients. Message size and counts are in the CSV files.

## 2. Latency

Delivery = time from send until the receiver gets the message. ACK = time until the sender gets the server's ACK.

| Run | Messages | Avg (ms) | Median (ms) | p95 (ms) | Max (ms) | ACK avg (ms) |
|---|---|---|---|---|---|---|
| in_memory | 200 | 0.255 | 0.245 | 0.313 | 0.522 | 0.243 |
| sqlite | 200 | 0.467 | 0.406 | 0.607 | 3.691 | 0.455 |
| json_plain | 200 | 0.507 | 0.413 | 0.577 | 12.372 | 0.494 |
| json_encrypted | 200 | 0.408 | 0.307 | 0.454 | 9.179 | 0.378 |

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
| 5 | 100 | 0 | 3804.1 | 9.999 | 11.363 | 11.604 |
| 25 | 500 | 0 | 4993.7 | 54.486 | 73.067 | 74.131 |
| 50 | 1000 | 0 | 5838.2 | 136.154 | 168.123 | 169.825 |
| 100 | 2000 | 0 | 5399.7 | 276.551 | 339.668 | 343.014 |

**json_encrypted**

| Clients | Messages | Lost | Throughput (msg/s) | Avg (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| 5 | 100 | 0 | 3316.0 | 15.077 | 19.05 | 19.891 |
| 25 | 500 | 0 | 4519.3 | 63.984 | 89.74 | 91.014 |
| 50 | 1000 | 0 | 5196.3 | 144.0 | 184.283 | 186.689 |
| 100 | 2000 | 0 | 4597.8 | 347.997 | 424.684 | 432.687 |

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
| json_plain | 0.507 | 0.577 | 156 | 4993.7 | 73.067 |
| json_encrypted | 0.408 | 0.454 | 232 | 4519.3 | 89.74 |

- Encryption (JSON): +-0.099 ms average latency per message (-20%) and 49% larger frames (156 to 232 bytes).

## Limits of these measurements

- Loopback runs (section 2-4) exclude the network, so they show the cost of the server and the database only.
- The load generator is one Python process; at high client counts part of the measured delay can come from the generator itself.
- SQLite accepts one writer at a time, so write throughput has an upper limit.
- Encryption is done by the benchmark client in Python (same cipher as the browser code); a phone browser has a different speed. The key derivation from the passphrase (once per login) is not included.
