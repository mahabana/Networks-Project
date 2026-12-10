# benchmarks/bench.py
"""Latency and scalability measurements against a running server.
Speaks the real protocol from the README (login / msg / ack).

Use run_benchmarks.py instead of calling this file directly.

LATENCY (one sender, one receiver, messages one after another)
    delivery_ms  sender starts sending -> receiver has the (decrypted) message
    ack_ms       sender starts sending -> sender gets the server's ACK
  Sender and receiver run in the SAME process, so they share one clock and
  no clock synchronisation is needed.

SCALABILITY (N clients, each sends M messages to random other clients,
              all as fast as possible)
    throughput   messages delivered per second
    delivery latency avg / p95 / max under that load
    lost         messages that never arrived within 10 s (must be 0)

VARIANTS (Codec)
    proto    "json" (the team contract) or "compact" (Raghad's pipe format,
             taken from server/protocols.py; the connection asks for it with
             ws://.../ws?proto=compact)
    encrypt  True = the text is encrypted before sending and decrypted after
             receiving, with the same cipher as the browser code
             (XSalsa20-Poly1305 secretbox, nonce + ciphertext, base64).
             Needs PyNaCl: pip install pynacl
  The cost of the one-time key derivation from the passphrase (done once per
  login in the browser) is not part of the per-message numbers.
"""
import asyncio
import base64
import json
import os
import random
import statistics
import sys
import time
import uuid
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent


class Codec:
    """How this benchmark client writes and reads messages."""

    def __init__(self, proto="json", encrypt=False):
        if proto not in ("json", "compact"):
            raise ValueError("proto must be json or compact")
        self.proto, self.encrypt = proto, encrypt
        self._compact = None
        if proto == "compact":
            sys.path.insert(0, str(ROOT / "server"))
            try:
                from protocols import PROTOCOLS
            except ImportError:
                raise SystemExit(
                    "server/protocols.py not found. The compact protocol is on Raghad's "
                    "branch (protocol-encryption); merge it before using --proto compact.")
            self._compact = PROTOCOLS["compact"]
        self._box = None
        if encrypt:
            try:
                import nacl.secret
            except ImportError:
                raise SystemExit("Encryption needs PyNaCl. Run: pip install pynacl")
            self._box = nacl.secret.SecretBox(os.urandom(32))   # one shared key

    @property
    def label(self):
        return f"{self.proto}_{'encrypted' if self.encrypt else 'plain'}"

    def url(self, base):
        if self.proto == "compact":
            return base + ("&" if "?" in base else "?") + "proto=compact"
        return base

    def encode(self, msg):
        if self._compact:
            return self._compact.encode(msg)
        return json.dumps(msg, separators=(",", ":"))

    def decode(self, raw):
        if self._compact:
            return self._compact.decode(raw)
        return json.loads(raw)

    def seal(self, text):
        if not self._box:
            return text
        return base64.b64encode(self._box.encrypt(text.encode())).decode()

    def unseal(self, text):
        if not self._box:
            return text
        return self._box.decrypt(base64.b64decode(text)).decode()


class Book:
    """Remembers when each message was sent and records how long it took."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.waiting_ack = {}
        self.waiting_delivery = {}
        self.futures = {}
        self.ack_ms = []
        self.delivery_ms = []
        self.frame_bytes = []          # size of every msg frame we sent

    def sent(self, msg_id):
        t = time.perf_counter()
        self.waiting_ack[msg_id] = t
        self.waiting_delivery[msg_id] = t
        fut = asyncio.get_running_loop().create_future()
        self.futures[msg_id] = fut
        return fut

    def got_ack(self, msg_id):
        t = self.waiting_ack.pop(msg_id, None)
        if t is not None:
            self.ack_ms.append((time.perf_counter() - t) * 1000)

    def got_msg(self, msg_id):
        t = self.waiting_delivery.pop(msg_id, None)
        if t is not None:
            self.delivery_ms.append((time.perf_counter() - t) * 1000)
        fut = self.futures.pop(msg_id, None)
        if fut is not None and not fut.done():
            fut.set_result(True)


class Client:
    def __init__(self, ws, name, book, codec):
        self.ws, self.name, self.book, self.codec = ws, name, book, codec
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        """Display (count) every incoming message and confirm it, like the
        client rules in the README."""
        async for m in self.ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            d = self.codec.decode(m.data)
            if d.get("type") == "msg":
                self.codec.unseal(d["text"])           # decrypt (cost counts)
                self.book.got_msg(d["msg_id"])
                await self.ws.send_str(self.codec.encode(
                    {"type": "ack", "msg_id": d["msg_id"]}))
            elif d.get("type") == "ack":
                self.book.got_ack(d["msg_id"])

    async def send(self, to, text):
        mid = str(uuid.uuid4())
        fut = self.book.sent(mid)                      # timer starts before encrypting
        frame = self.codec.encode({"type": "msg", "msg_id": mid, "to": to,
                                   "text": self.codec.seal(text)})
        self.book.frame_bytes.append(len(frame.encode("utf-8")))
        await self.ws.send_str(frame)
        return fut

    async def close(self):
        self.reader.cancel()
        await self.ws.close()


async def open_client(session, url, name, book, codec):
    ws = await session.ws_connect(codec.url(url))
    await ws.send_str(codec.encode({"type": "login", "user": name}))
    c = Client(ws, name, book, codec)
    # The server sends no reply to a login, so prove that the login is done
    # by sending a message to ourselves and waiting until it comes back.
    await asyncio.wait_for(await c.send(name, "ready"), 10)
    return c


def summary(values):
    v = sorted(values)
    if not v:
        return {}
    return {"avg_ms": round(statistics.mean(v), 3),
            "median_ms": round(statistics.median(v), 3),
            "p95_ms": round(v[int(0.95 * (len(v) - 1))], 3),
            "max_ms": round(v[-1], 3)}


def avg_bytes(book):
    return round(statistics.mean(book.frame_bytes), 1) if book.frame_bytes else None


async def run_latency(url, n, payload, codec=None):
    codec = codec or Codec()
    book, run = Book(), uuid.uuid4().hex[:6]
    text = "x" * payload
    async with aiohttp.ClientSession() as s:
        a = await open_client(s, url, f"lat_a_{run}", book, codec)
        b = await open_client(s, url, f"lat_b_{run}", book, codec)
        for _ in range(20):                       # warm-up, not counted
            await asyncio.wait_for(await a.send(b.name, text), 10)
        book.clear()
        for _ in range(n):
            await asyncio.wait_for(await a.send(b.name, text), 10)
        await asyncio.sleep(0.2)                  # let the last ACK arrive
        d, k = summary(book.delivery_ms), summary(book.ack_ms)
        row = {"messages": n, "payload_bytes": payload, **d,
               "ack_avg_ms": k.get("avg_ms"), "frame_bytes": avg_bytes(book)}
        await a.close(); await b.close()
    return row


async def run_scalability(url, clients, per_client, payload, codec=None):
    codec = codec or Codec()
    book, run = Book(), uuid.uuid4().hex[:6]
    text = "x" * payload
    async with aiohttp.ClientSession() as s:
        cs = await asyncio.gather(*(open_client(s, url, f"sc_{run}_{i}", book, codec)
                                    for i in range(clients)))
        book.clear()
        names = [c.name for c in cs]

        async def sender(c):
            others = [x for x in names if x != c.name]
            for _ in range(per_client):
                await c.send(random.choice(others), text)

        t0 = time.perf_counter()
        await asyncio.gather(*(sender(c) for c in cs))
        deadline = time.perf_counter() + 10
        while book.waiting_delivery and time.perf_counter() < deadline:
            await asyncio.sleep(0.02)
        elapsed = time.perf_counter() - t0
        total = clients * per_client
        row = {"clients": clients, "messages": total,
               "lost": len(book.waiting_delivery),
               "throughput_msg_s": round((total - len(book.waiting_delivery)) / elapsed, 1),
               **summary(book.delivery_ms), "frame_bytes": avg_bytes(book)}
        for c in cs:
            await c.close()
    return row
