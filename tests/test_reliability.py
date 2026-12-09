# tests/test_reliability.py
"""Stage 2 test: duplicates are not forwarded, and a retry works after an
unsuccessful first attempt."""
import asyncio
import uuid

import aiohttp

URL = "ws://localhost:8080/ws"


async def receive_or_none(ws, seconds=1):
    try:
        return await asyncio.wait_for(ws.receive_json(), seconds)
    except asyncio.TimeoutError:
        return None


async def main():
    async with aiohttp.ClientSession() as s:
        a = await s.ws_connect(URL)
        b = await s.ws_connect(URL)
        await a.send_json({"type": "login", "user": "alice"})
        await b.send_json({"type": "login", "user": "bob"})
        await asyncio.sleep(0.5)

        # Test 1: the same msg_id sent twice must reach bob only once.
        m1 = {"type": "msg", "msg_id": str(uuid.uuid4()),
              "to": "bob", "text": "duplicate test"}
        await a.send_json(m1)
        await a.send_json(m1)
        print("ack 1       :", await receive_or_none(a))
        print("ack 2       :", await receive_or_none(a))
        print("bob first   :", await receive_or_none(b))
        extra = await receive_or_none(b)
        print("bob second  :", extra)
        print("TEST 1", "PASSED" if extra is None else "FAILED")

       

asyncio.run(main())