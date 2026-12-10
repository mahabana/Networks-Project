# server/metrics.py
"""Real-time server statistics (owner of this part: Jana Mohammed).

This file only COUNTS. server.py (owner: Maha) calls the small functions
below and serves the result. The exact lines to add are in
docs/protocol_proposal.md, section "Metrics".

Counters: active and peak connections, total connects/disconnects, messages
received, messages delivered, duplicates dropped, errors, bytes in/out,
messages per second (sliding window) and server processing time (avg, p95).
Messages and bytes are also counted PER PROTOCOL ("json", "compact"): pass
the protocol name as the last argument, e.g.
    metrics.message_received(len(raw.data), proto.name)
    metrics.message_delivered(nbytes, proto.name)
A call without a protocol counts as "json" (the team's contract), so old
calls keep working.

Thread-safe (one lock) and O(1) per call, so it does not slow the server.
"""

import threading
import time
from collections import deque


class Metrics:
    def __init__(self, window_seconds=5, latency_samples=5000):
        self._lock = threading.Lock()
        self._window = window_seconds
        self._max_samples = latency_samples
        self._reset()

    def _reset(self):
        self._start = time.time()
        self.active_connections = 0
        self.peak_connections = 0
        self.total_connections = 0
        self.total_disconnects = 0
        self.messages_received = 0
        self.messages_delivered = 0
        self.duplicates_dropped = 0
        self.errors = 0
        self.bytes_in = 0
        self.bytes_out = 0
        # per protocol: {"json": {"messages_received": .., "messages_delivered": ..,
        #                         "bytes_in": .., "bytes_out": ..}, "compact": {...}}
        self._by_protocol = {}
        self._recent = deque()                       # timestamps, for msg/s
        self._latencies = deque(maxlen=self._max_samples)

    def reset(self):
        with self._lock:
            self._reset()

    # ---- hooks called by the server -----------------------------------
    def connection_opened(self):
        with self._lock:
            self.active_connections += 1
            self.total_connections += 1
            self.peak_connections = max(self.peak_connections,
                                        self.active_connections)

    def connection_closed(self):
        with self._lock:
            self.active_connections = max(0, self.active_connections - 1)
            self.total_disconnects += 1

    def _proto(self, protocol):
        """Counters of one protocol (caller holds the lock)."""
        return self._by_protocol.setdefault(protocol or "json", {
            "messages_received": 0, "messages_delivered": 0,
            "bytes_in": 0, "bytes_out": 0})

    def message_received(self, nbytes=0, protocol=None):
        now = time.time()
        with self._lock:
            self.messages_received += 1
            self.bytes_in += nbytes
            p = self._proto(protocol)
            p["messages_received"] += 1
            p["bytes_in"] += nbytes
            self._recent.append(now)
            self._trim(now)

    def message_delivered(self, nbytes=0, protocol=None):
        with self._lock:
            self.messages_delivered += 1
            self.bytes_out += nbytes
            p = self._proto(protocol)
            p["messages_delivered"] += 1
            p["bytes_out"] += nbytes

    def duplicate_dropped(self):
        with self._lock:
            self.duplicates_dropped += 1

    def error(self):
        with self._lock:
            self.errors += 1

    def record_latency(self, seconds):
        with self._lock:
            self._latencies.append(seconds)

    # ---- reading ---------------------------------------------------------
    def _trim(self, now):
        cutoff = now - self._window
        while self._recent and self._recent[0] < cutoff:
            self._recent.popleft()

    def snapshot(self, **extra):
        """All numbers as a dict (the server returns it as JSON).
        Keyword arguments are added, e.g. users_online=len(clients)."""
        now = time.time()
        with self._lock:
            self._trim(now)
            lat = sorted(self._latencies)
            span = min(self._window, max(now - self._start, 1e-9))
            data = {
                "uptime_seconds": round(now - self._start, 1),
                "active_connections": self.active_connections,
                "peak_connections": self.peak_connections,
                "total_connections": self.total_connections,
                "total_disconnects": self.total_disconnects,
                "messages_received": self.messages_received,
                "messages_delivered": self.messages_delivered,
                "duplicates_dropped": self.duplicates_dropped,
                "errors": self.errors,
                "bytes_in": self.bytes_in,
                "bytes_out": self.bytes_out,
                "messages_per_second": round(len(self._recent) / span, 2),
                "processing_avg_ms": round(1000 * sum(lat) / len(lat), 3) if lat else None,
                "processing_p95_ms": round(1000 * lat[int(0.95 * (len(lat) - 1))], 3) if lat else None,
            }
            data["by_protocol"] = {k: dict(v) for k, v in self._by_protocol.items()}
        data.update(extra)
        return data


metrics = Metrics()     # one shared instance: `from metrics import metrics`


# A small self-refreshing page for phones: serve it at /metrics, and let it
# read the JSON from /stats once per second.
DASHBOARD_HTML = """<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Server metrics</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#f5f6f8;color:#1b1f24}
 h1{font-size:18px;margin:0 0 12px}
 h2{font-size:15px;margin:18px 0 8px}
 table{border-collapse:collapse;width:100%;background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 2px #0002}
 th,td{padding:8px 10px;text-align:right;font-size:14px}th:first-child,td:first-child{text-align:left}
 th{font-size:12px;color:#5b6572;font-weight:600}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
 .card{background:#fff;border-radius:10px;padding:12px;box-shadow:0 1px 2px #0002}
 .k{font-size:12px;color:#5b6572}.v{font-size:24px;font-weight:600;margin-top:4px}
 @media(prefers-color-scheme:dark){body{background:#14171a;color:#e8eaed}
  .card,table{background:#1e2227}.k,th{color:#9aa4b0}}
</style></head><body>
<h1>Chat server - live metrics</h1><div class="grid" id="g"></div>
<h2>By protocol</h2>
<table id="p"><thead><tr><th>Protocol</th><th>Msgs in</th><th>Msgs out</th><th>Bytes in</th><th>Bytes out</th></tr></thead><tbody></tbody></table>
<script>
const L={users_online:"Users online",active_connections:"Active connections",
peak_connections:"Peak connections",total_connections:"Total connections",
total_disconnects:"Disconnects",messages_received:"Messages received",
messages_delivered:"Messages delivered",duplicates_dropped:"Duplicates dropped",
errors:"Errors",messages_per_second:"Messages / sec",bytes_in:"Bytes in",
bytes_out:"Bytes out",processing_avg_ms:"Avg processing (ms)",
processing_p95_ms:"p95 processing (ms)",uptime_seconds:"Uptime (s)"};
async function tick(){try{const s=await(await fetch("/stats")).json();
document.getElementById("g").innerHTML=Object.keys(L).filter(k=>k in s).map(k=>
'<div class="card"><div class="k">'+L[k]+'</div><div class="v">'+(s[k]??"-")+'</div></div>').join("");
const bp=s.by_protocol||{};
document.querySelector("#p tbody").innerHTML=Object.keys(bp).sort().map(k=>
'<tr><td>'+k+'</td><td>'+bp[k].messages_received+'</td><td>'+bp[k].messages_delivered+
'</td><td>'+bp[k].bytes_in+'</td><td>'+bp[k].bytes_out+'</td></tr>').join("")||
'<tr><td colspan="5">no messages yet</td></tr>';
}catch(e){}}
tick();setInterval(tick,1000);
</script></body></html>
"""
