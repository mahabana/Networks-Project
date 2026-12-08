# tests/smoke_test.py
"""Basic test: two clients exchange messages in both directions, one
disconnects, and the server keeps working for the other."""
import asyncio
import uuid

import aiohttp

URL = "ws://localhost:8080/ws"


def chat(to, text):
    return {"type": "msg", "msg_id": str(uuid.uuid4()), "to": to, "text": text}


async def receive_type(ws, kind, seconds=3):
    """Read messages until one of the wanted type arrives. The server sends
    ACKs and chat messages on the same connection, so both can be queued."""
    while True:
        m = await asyncio.wait_for(ws.receive_json(), seconds)
        if m["type"] == kind:
            return m


async def main():
    async with aiohttp.ClientSession() as s:
        a = await s.ws_connect(URL)
        b = await s.ws_connect(URL)
        await a.send_json({"type": "login", "user": "alice"})
        await b.send_json({"type": "login", "user": "bob"})
        await asyncio.sleep(0.5)            # let both logins finish

        # 1. alice -> bob
        await a.send_json(chat("bob", "hello bob"))
        m = await receive_type(b, "msg")
        print("bob received   :", m["from"], "->", m["text"])
        await b.send_json({"type": "ack", "msg_id": m["msg_id"]})

        # 2. bob -> alice
        await b.send_json(chat("alice", "hello alice"))
        m = await receive_type(a, "msg")
        print("alice received :", m["from"], "->", m["text"])
        await a.send_json({"type": "ack", "msg_id": m["msg_id"]})

        # 3. bob disconnects; alice can still send and gets an ACK
        await b.close()
        await asyncio.sleep(0.5)
        await a.send_json(chat("bob", "are you there?"))
        ack = await receive_type(a, "ack")
        print("alice ack      :", ack["type"], "(stored for offline bob)")

        # 4. the server is still alive for the remaining client
        await a.send_json(chat("bob", "still working"))
        ack = await receive_type(a, "ack")
        print("server alive   :", ack["type"])


asyncio.run(main())