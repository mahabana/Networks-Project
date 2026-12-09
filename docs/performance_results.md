# Performance results (Member 4)

Generated automatically by `benchmarks/run_benchmarks.py` from the CSV files in `benchmarks/results/`. Every number comes from a real run; the conditions of each run are listed in section 1.

## 1. Conditions of each run

| Run | Date | Machine | Conditions |
|---|---|---|---|
| in_memory | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |
| sqlite | 2026-12-09 22:43 | Windows 11, Python 3.15.3 | server and load generator on the same laptop (loopback, no Wi-Fi); the real server/server.py with the storage named in the label |

Latency test: 1 sender and 1 receiver, messages one after another (first 20 are a warm-up and not counted). Scalability test: N clients all send as fast as they can to random other clients. Message size and counts are in the CSV files.

## 2. Latency

Delivery = time from send until the receiver gets the message. ACK = time until the sender gets the server's ACK.

| Run | Messages | Avg (ms) | Median (ms) | p95 (ms) | Max (ms) | ACK avg (ms) |
|---|---|---|---|---|---|---|
| in_memory | 200 | 0.255 | 0.245 | 0.313 | 0.522 | 0.243 |
| sqlite | 200 | 0.467 | 0.406 | 0.607 | 3.691 | 0.455 |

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

- Messages lost in all scalability runs: **0**.

## 4. Additional feature: persistent database (SQLite) vs in-memory

- Average delivery latency: 0.255 ms in memory vs 0.467 ms with SQLite (p95: 0.313 vs 0.607 ms).
- SQLite adds about 0.212 ms per message (83% of the in-memory latency).
- At 100 clients: throughput 27948.4 msg/s in memory vs 6010.3 msg/s with SQLite; p95 latency 61.447 vs 324.356 ms.
- What it buys: messages survive a server restart and the full history stays available (in memory, a restart loses every unconfirmed message).

## Limits of these measurements

- Loopback runs (section 2-4) exclude the network, so they show the cost of the server and the database only.
- The load generator is one Python process; at high client counts part of the measured delay can come from the generator itself.
- SQLite accepts one writer at a time, so write throughput has an upper limit.
