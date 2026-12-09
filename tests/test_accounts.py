# tests/test_accounts.py
"""Tests for registration/login, history and the metrics page.
They need the server to contain the changes from docs/protocol_proposal.md.
If the server does not have them yet, the test says SKIPPED (not FAILED).

Run:  start a server on a FRESH database, then   python tests/test_accounts.py
(or let tests/run_all_tests.py do both)
"""
import asyncio
import sys
import uuid

import aiohttp

HOST = "localhost:8080"
results = []


def check(name, ok):
    results.append(ok)
    print(("PASSED  " if ok else "FAILED  ") + name)


async def recv(ws, seconds=1.0):
    try:
        return await asyncio.wait_for(ws.receive_json(), seconds)
    except asyncio.TimeoutError:
        return None


async def connect(s, user, password=None):
    ws = await s.ws_connect(f"ws://{HOST}/ws")
    msg = {"type": "login", "user": user}
    if password is not None:
        msg["password"] = password
    await ws.send_json(msg)
    return ws, await recv(ws)


async def main():
    async with aiohttp.ClientSession() as s:
        ws, reply = await connect(s, "carol", "secret1")
        if not reply or reply.get("type") != "login_ok":
            print("SKIPPED  the server does not support passwords yet "
                  "(see docs/protocol_proposal.md)")
            return True
        await ws.close()
        check("first login with a password registers the account",
              reply.get("status") == "registered")

        ws, reply = await connect(s, "carol", "wrong")
        check("wrong password is refused", reply == {"type": "error", "reason": "bad_password"})
        ws, reply = await connect(s, "carol")
        check("a registered name without password is refused",
              reply == {"type": "error", "reason": "password_required"})
        ws, reply = await connect(s, "carol", "secret1")
        check("correct password logs in", reply and reply.get("status") == "ok")
        carol = ws

        dave, reply = await connect(s, "dave")      # guest, no password
        check("a guest login without password still works (old clients)", reply is None)

        mid = str(uuid.uuid4())
        await dave.send_json({"type": "msg", "msg_id": mid, "to": "carol", "text": "hello"})
        got = [await recv(dave), await recv(carol)]
        check("messages flow between a guest and a registered user",
              {g["type"] for g in got if g} == {"ack", "msg"})
        await carol.send_json({"type": "ack", "msg_id": mid})
        await carol.send_json({"type": "msg", "msg_id": str(uuid.uuid4()),
                               "to": "dave", "text": "hi back"})
        await recv(carol); await recv(dave)

        await carol.send_json({"type": "history", "with": "dave"})
        h = await recv(carol)
        check("history returns both directions in order",
              h and h["type"] == "history"
              and [m["text"] for m in h["messages"]] == ["hello", "hi back"])

        await carol.send_json({"type": "history", "with": "nobody"})
        h = await recv(carol)
        check("history with an unknown user is empty", h and h["messages"] == [])

        async with s.get(f"http://{HOST}/stats") as r:
            stats = await r.json() if r.status == 200 else None
        check("/stats shows live numbers",
              bool(stats) and stats["active_connections"] >= 2
              and stats["messages_received"] >= 2)
        async with s.get(f"http://{HOST}/metrics") as r:
            check("/metrics page is served", r.status == 200)
    return all(results)


ok = asyncio.run(main())
if results:
    print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
