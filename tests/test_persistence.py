# tests/test_persistence.py
"""Integration test with the REAL server code: messages survive a server
restart, are not deleted after the ACK, and a repeated message is not stored
twice. The server is started inside this script on a free port with a
temporary database, so nothing needs to be running and server/chat.db is not
touched.

Run from the project folder:   python tests/test_persistence.py
"""
import asyncio
import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

TMP = tempfile.mkdtemp()
DB = os.path.join(TMP, "test.db")
os.environ["CHAT_DB"] = DB            # must be set BEFORE importing server

import aiohttp                                   # noqa: E402
from aiohttp import web                          # noqa: E402
from aiohttp.test_utils import TestServer        # noqa: E402
import server                                    # noqa: E402  (server/server.py)
from storage import Storage                      # noqa: E402

results = []


def check(name, ok):
    results.append(ok)
    print(("PASSED  " if ok else "FAILED  ") + name)


async def recv(ws, seconds=1.0):
    try:
        return await asyncio.wait_for(ws.receive_json(), seconds)
    except asyncio.TimeoutError:
        return None


async def start():
    app = web.Application()
    app.router.add_get("/ws", server.ws_handler)
    srv = TestServer(app)
    await srv.start_server()
    return srv


def restart_state():
    """What a server restart does: all memory is lost, the file stays."""
    server.clients.clear()
    server.seen_ids.clear()
    server.store.close()
    server.store = Storage(DB)


async def login(session, srv, name):
    ws = await session.ws_connect(srv.make_url("/ws"))
    await ws.send_json({"type": "login", "user": name})
    await asyncio.sleep(0.3)
    return ws


async def main():
    ids = [str(uuid.uuid4()) for _ in range(3)]
    async with aiohttp.ClientSession() as s:
        srv = await start()
        a = await login(s, srv, "alice")
        for i, mid in enumerate(ids):                 # bob is offline
            await a.send_json({"type": "msg", "msg_id": mid, "to": "bob",
                               "text": f"m{i}"})
        acks = [await recv(a) for _ in ids]
        check("server ACKs all 3 messages", all(x and x["type"] == "ack" for x in acks))
        await a.close()
        await srv.close()

        restart_state()                                # ---- server restarted
        srv = await start()
        b = await login(s, srv, "bob")
        got = [await recv(b) for _ in ids]
        check("after restart, offline messages are delivered in order",
              [m and m["text"] for m in got] == ["m0", "m1", "m2"])
        check("no extra message follows", await recv(b) is None)

        for m in got:
            await b.send_json({"type": "ack", "msg_id": m["msg_id"]})
        await asyncio.sleep(0.3)
        check("after the ACK nothing is pending", server.store.get_pending("bob") == [])
        check("after the ACK the history is kept (3 rows)",
              len(server.store.get_history("alice", "bob")) == 3)

        # a retry of an old message after a restart must not create a second row
        restart_state()
        server.seen_ids.update(server.store.all_msg_ids())   # what Maha loads at startup
        await b.close()
        await srv.close()
        srv = await start()
        a = await login(s, srv, "alice")
        await a.send_json({"type": "msg", "msg_id": ids[0], "to": "bob", "text": "m0"})
        ack = await recv(a)
        check("retry of an old msg_id is ACKed", bool(ack and ack["type"] == "ack"))
        check("retry is not stored twice", server.store.count_messages() == 3)
        await a.close()
        await srv.close()

    server.store.close()
    print("\nALL PASSED" if all(results) else "\nSOME TESTS FAILED")
    sys.exit(0 if all(results) else 1)


asyncio.run(main())
