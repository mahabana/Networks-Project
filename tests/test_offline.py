# tests/test_offline.py
"""Stage 3 test: messages for an offline user are stored and delivered on
reconnect, repeated until the user confirms them."""
import asyncio
import uuid

import aiohttp

URL = "ws://localhost:8080/ws"


async def receive_or_none(ws, seconds=1):
    try:
        return await asyncio.wait_for(ws.receive_json(), seconds)
    except asyncio.TimeoutError:
        return None


async def login(session, name):
    ws = await session.ws_connect(URL)
    await ws.send_json({"type": "login", "user": name})
    await asyncio.sleep(0.5)
    return ws


async def collect(ws, count):
    """Read up to count messages, then check that no extra one follows."""
    got = [await receive_or_none(ws) for _ in range(count)]
    extra = await receive_or_none(ws)
    return got, extra


async def main():
    async with aiohttp.ClientSession() as s:
        a = await login(s, "alice")
        b = await login(s, "bob")
        await b.close()                      # bob goes offline
        await asyncio.sleep(0.5)

        texts = ["one", "two", "three"]
        for t in texts:
            await a.send_json({"type": "msg", "msg_id": str(uuid.uuid4()),
                               "to": "bob", "text": t})
        acks = [await receive_or_none(a) for _ in texts]
        print("alice acks     :", [x and x["type"] for x in acks])

        # Reconnect 1: bob receives all three, but does NOT confirm them.
        b = await login(s, "bob")
        got, extra = await collect(b, 3)
        print("reconnect 1    :", [m and m["text"] for m in got])
        ok1 = [m and m["text"] for m in got] == texts and extra is None
        print("TEST A", "PASSED" if ok1 else "FAILED", "(all three, in order)")
        await b.close()
        await asyncio.sleep(0.5)

        # Reconnect 2: nothing was confirmed, so all three come again.
        b = await login(s, "bob")
        got, extra = await collect(b, 3)
        print("reconnect 2    :", [m and m["text"] for m in got])
        ok2 = [m and m["text"] for m in got] == texts and extra is None
        print("TEST B", "PASSED" if ok2 else "FAILED", "(not lost without ACK)")
        for m in got:                        # now bob confirms every message
            await b.send_json({"type": "ack", "msg_id": m["msg_id"]})
        await asyncio.sleep(0.5)
        await b.close()
        await asyncio.sleep(0.5)

        # Reconnect 3: everything was confirmed, so nothing comes.
        b = await login(s, "bob")
        extra = await receive_or_none(b)
        print("reconnect 3    :", extra)
        print("TEST C", "PASSED" if extra is None else "FAILED",
              "(deleted after ACK)")


asyncio.run(main())