# server/server.py
"""Real-time chat server.

Clients connect with a WebSocket at /ws. The server also serves the
client web page from the client/ folder at /.

Features:
    - many simultaneous clients, kept in a registry
    - routing of messages between any two clients
    - graceful handling of closed sockets
    - msg_id + ACK + de-duplication (no loss, no duplication)
    - offline queue: messages are stored until the recipient confirms them
"""
import json
import logging
import time
from pathlib import Path

from aiohttp import web, WSMsgType

from storage import Storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("server")

CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"

# Registry of connected clients: username -> its open WebSocket.
clients = {}

# msg_ids already processed, used for de-duplication.
seen_ids = set()

# Messages accepted by the server and not yet confirmed by the recipient.
store = Storage()


async def send(ws, obj):
    """Send one JSON message to one client."""
    await ws.send_str(json.dumps(obj))


async def deliver(msg):
    """Push a message to its recipient if the recipient is online.
    A failure here concerns only the recipient, so it must never
    break the sender's connection. If it fails, the message stays
    pending and is sent again at the recipient's next login."""
    target = clients.get(msg["to"])
    if target is None or target.closed:
        return False
    try:
        await send(target, msg)
        return True
    except Exception as e:
        log.warning("could not deliver to %s: %s", msg["to"], e)
        return False


async def flush_pending(user):
    """Send every unconfirmed message to a user who just logged in,
    oldest first."""
    ws = clients[user]
    for msg in sorted(store.get_pending(user), key=lambda m: m["ts"]):
        await send(ws, msg)


async def handle_msg(sender, data):
    """Store one chat message, acknowledge it, and deliver it if possible."""
    msg_id = data["msg_id"]
    sender_ws = clients[sender]

    if msg_id in seen_ids:
        # A retry of a message we already accepted. Confirm it again,
        # but do not store or forward it a second time.
        await send(sender_ws, {"type": "ack", "msg_id": msg_id})
        return

    msg = {
        "type": "msg",
        "msg_id": msg_id,
        "from": sender,
        "to": data["to"],
        "text": data["text"],
        "ts": time.time(),
    }
    store.save_pending(msg)      # 1. store first, so it cannot be lost
    seen_ids.add(msg_id)
    await send(sender_ws, {"type": "ack", "msg_id": msg_id})   # 2. confirm
    await deliver(msg)           # 3. push now if the recipient is online


async def ws_handler(request):
    """One call of this function runs per connected client."""
    ws = web.WebSocketResponse(heartbeat=20)  # ping every 20 s to detect dead links
    await ws.prepare(request)
    user = None
    try:
        async for raw in ws:
            if raw.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(raw.data)
                kind = data.get("type")
                if kind == "login":
                    user = data["user"]
                    old = clients.get(user)
                    if old is not None and old is not ws and not old.closed:
                        await old.close()      # same user connected again
                    clients[user] = ws
                    log.info("%s connected (%d online)", user, len(clients))
                    await flush_pending(user)
                elif kind == "msg" and user:
                    await handle_msg(user, data)
                elif kind == "ack" and user:
                    store.mark_delivered(data["msg_id"], user)
            except (json.JSONDecodeError, KeyError) as e:
                await send(ws, {"type": "error", "reason": f"bad message: {e}"})
    except Exception:
        log.exception("connection error for %s", user)
    finally:
        # Runs on clean close and on abrupt loss. Removes only this client.
        if user and clients.get(user) is ws:
            del clients[user]
            log.info("%s disconnected (%d online)", user, len(clients))
    return ws


async def index(request):
    return web.FileResponse(CLIENT_DIR / "index.html")


def main():
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_static("/static", CLIENT_DIR)
    web.run_app(app, host="0.0.0.0", port=8080)


if __name__ == "__main__":
    main()