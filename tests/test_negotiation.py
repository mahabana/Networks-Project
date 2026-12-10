# tests/test_negotiation.py
"""A JSON client and a compact client chat with each other, and the server
survives bad input. Start the server first: python server/server.py"""
import asyncio
import sys
import uuid
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from protocols import PROTOCOLS

BASE = "ws://localhost:8080/ws"


async def read_until(ws, proto, kind, seconds=3):
    """Read frames until one decodes to the wanted type."""
    while True:
        text = await asyncio.wait_for(ws.receive_str(), seconds)
        try:
            m = PROTOCOLS[proto].decode(text)
        except Exception:
            continue
        if m.get("type") == kind:
            return m


async def main():
    tag = uuid.uuid4().hex[:6]
    name_j, name_c = "json_" + tag, "comp_" + tag
    async with aiohttp.ClientSession() as s:
        j = await s.ws_connect(BASE + "?proto=json")
        c = await s.ws_connect(BASE + "?proto=compact")
        await j.send_str(PROTOCOLS["json"].encode({"type": "login", "user": name_j}))
        await c.send_str(PROTOCOLS["compact"].encode({"type": "login", "user": name_c}))
        await asyncio.sleep(0.5)

        # json client -> compact client, text with a special character
        text = "hello | pipe"
        msg = {"type": "msg", "msg_id": str(uuid.uuid4()), "to": name_c, "text": text}
        await j.send_str(PROTOCOLS["json"].encode(msg))
        got = await read_until(c, "compact", "msg")
        print("compact client got :", got["text"])
        print("TEST 1", "PASSED" if got["text"] == text else "FAILED")
        await c.send_str(PROTOCOLS["compact"].encode({"type": "ack", "msg_id": got["msg_id"]}))

        # compact client -> json client
        msg = {"type": "msg", "msg_id": str(uuid.uuid4()), "to": name_j, "text": "back"}
        await c.send_str(PROTOCOLS["compact"].encode(msg))
        got = await read_until(j, "json", "msg")
        print("json client got    :", got["text"])
        print("TEST 2", "PASSED" if got["text"] == "back" else "FAILED")

        # unknown type and garbage must give an error, not a crash
        await j.send_str('{"type":"hack"}')
        err = await read_until(j, "json", "error")
        print("unknown type       :", err["reason"])
        await c.send_str("garbage|||")
        await asyncio.sleep(0.5)
        await j.send_str(PROTOCOLS["json"].encode(
            {"type": "msg", "msg_id": str(uuid.uuid4()), "to": name_c, "text": "alive"}))
        ack = await read_until(j, "json", "ack")
        print("TEST 3", "PASSED" if ack else "FAILED", "(server survived bad input)")


asyncio.run(main())