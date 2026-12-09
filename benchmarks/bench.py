# benchmarks/bench.py
"""Latency and scalability measurements against a running server.
Speaks the real protocol from the README (login / msg / ack).

Use run_benchmarks.py instead of calling this file directly.

LATENCY (one sender, one receiver, messages one after another)
    delivery_ms  sender calls send() -> receiver gets the message
    ack_ms       sender calls send() -> sender gets the server's ACK
  Sender and receiver run in the SAME process, so they share one clock and
  no clock synchronisation is needed.

SCALABILITY (N clients, each sends M messages to random other clients,
              all as fast as possible)
    throughput   messages delivered per second
    delivery latency avg / p95 / max under that load
    lost         messages that never arrived within 10 s (must be 0)
"""
import asyncio
import json
import random
import statistics
import time
import uuid

import aiohttp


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
    def __init__(self, ws, name, book):
        self.ws, self.name, self.book = ws, name, book
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        """Display (count) every incoming message and confirm it, like the
        client rules in the README."""
        async for m in self.ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            d = json.loads(m.data)
            if d.get("type") == "msg":
                self.book.got_msg(d["msg_id"])
                await self.ws.send_json({"type": "ack", "msg_id": d["msg_id"]})
            elif d.get("type") == "ack":
                self.book.got_ack(d["msg_id"])

    async def send(self, to, text):
        mid = str(uuid.uuid4())
        fut = self.book.sent(mid)
        await self.ws.send_json({"type": "msg", "msg_id": mid, "to": to, "text": text})
        return fut

    async def close(self):
        self.reader.cancel()
        await self.ws.close()


async def open_client(session, url, name, book):
    ws = await session.ws_connect(url)
    await ws.send_json({"type": "login", "user": name})
    c = Client(ws, name, book)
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


async def run_latency(url, n, payload):
    book, run = Book(), uuid.uuid4().hex[:6]
    text = "x" * payload
    async with aiohttp.ClientSession() as s:
        a = await open_client(s, url, f"lat_a_{run}", book)
        b = await open_client(s, url, f"lat_b_{run}", book)
        for _ in range(20):                       # warm-up, not counted
            await asyncio.wait_for(await a.send(b.name, text), 10)
        book.clear()
        for _ in range(n):
            await asyncio.wait_for(await a.send(b.name, text), 10)
        await asyncio.sleep(0.2)                  # let the last ACK arrive
        d, k = summary(book.delivery_ms), summary(book.ack_ms)
        row = {"messages": n, "payload_bytes": payload, **d,
               "ack_avg_ms": k.get("avg_ms")}
        await a.close(); await b.close()
    return row


async def run_scalability(url, clients, per_client, payload):
    book, run = Book(), uuid.uuid4().hex[:6]
    text = "x" * payload
    async with aiohttp.ClientSession() as s:
        cs = await asyncio.gather(*(open_client(s, url, f"sc_{run}_{i}", book)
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
               **summary(book.delivery_ms)}
        for c in cs:
            await c.close()
    return row
