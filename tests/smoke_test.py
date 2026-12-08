# tests/smoke_test.py
"""Stage 1 test: two clients exchange messages; one then disconnects."""
import asyncio
import uuid

import aiohttp

URL = "ws://localhost:8080/ws"


def chat(to, text):
    return {"type": "msg", "msg_id": str(uuid.uuid4()), "to": to, "text": text}


async def main():
    async with aiohttp.ClientSession() as s:
        a = await s.ws_connect(URL)
        b = await s.ws_connect(URL)
        await a.send_json({"type": "login", "user": "alice"})
        await b.send_json({"type": "login", "user": "bob"})
        await asyncio.sleep(0.5)            # let both logins finish

        await a.send_json(chat("bob", "hello bob"))
        print("bob received  :", await asyncio.wait_for(b.receive_json(), 3))

        await b.send_json(chat("alice", "hello alice"))
        print("alice received:", await asyncio.wait_for(a.receive_json(), 3))

        await b.close()                     # bob disconnects
        await asyncio.sleep(0.5)
        await a.send_json(chat("bob", "are you there?"))
        print("alice got     :", await asyncio.wait_for(a.receive_json(), 3))

        await a.send_json(chat("alice", "still working"))
        print("server alive  :", await asyncio.wait_for(a.receive_json(), 3))


asyncio.run(main())
