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
    - two application-layer protocols (json, compact), chosen per connection
"""
import asyncio
import json
import logging
import time
from pathlib import Path

from aiohttp import web, WSMsgType

from metrics import metrics, DASHBOARD_HTML
from storage import Storage, LOGIN_FAILED
from protocols import PROTOCOLS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("server")

CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"

# Registry of connected clients: username -> its open WebSocket.
clients = {}

# msg_ids already processed, used for de-duplication.
seen_ids = set()

# Messages accepted by the server and not yet confirmed by the recipient.
store = Storage()
seen_ids.update(store.all_msg_ids())   # after a restart, remember old msg_ids

# Which protocol each connection uses: WebSocket -> "json" or "compact".
ws_proto = {}

# The message types a client may send. Anything else is rejected, because
# the JSON protocol accepts any "type" and the server must check it itself.
ALLOWED_TYPES = {"login", "msg", "ack", "history"}


def encode_for(ws, obj):
    """Turn a message dictionary into text, in the protocol of this client."""
    name = ws_proto.get(ws, "json")
    try:
        return PROTOCOLS[name].encode(obj)
    except Exception as e:
        # The chosen protocol cannot express this message type
        # (for example history in compact). Fall back to JSON.
        log.warning("%s cannot encode %s: %s", name, obj.get("type"), e)
        return json.dumps(obj)


async def send(ws, obj):
    """Send one message to one client, in that client's protocol.
    Returns the size in bytes."""
    data = encode_for(ws, obj)
    await ws.send_str(data)
    return len(data)


async def deliver(msg):
    """Push a message to its recipient if the recipient is online.
    A failure here concerns only the recipient, so it must never
    break the sender's connection. If it fails, the message stays
    pending and is sent again at the recipient's next login."""
    target = clients.get(msg["to"])
    if target is None or target.closed:
        return False
    try:
        metrics.message_delivered(await send(target, msg))
        return True
    except Exception as e:
        log.warning("could not deliver to %s: %s", msg["to"], e)
        return False


async def flush_pending(user):
    """Send every unconfirmed message to a user who just logged in,
    oldest first."""
    ws = clients[user]
    for msg in sorted(store.get_pending(user), key=lambda m: m["ts"]):
        metrics.message_delivered(await send(ws, msg))


async def handle_msg(sender, data):
    """Store one chat message, acknowledge it, and deliver it if possible.
    The text field is never read or changed: it is encrypted by the clients."""
    t0 = time.perf_counter()
    msg_id = data["msg_id"]
    sender_ws = clients[sender]

    if msg_id in seen_ids:
        # A retry of a message we already accepted. Confirm it again,
        # but do not store or forward it a second time.
        metrics.duplicate_dropped()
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
    log.info("relay %s -> %s id=%s text=%s", sender, data["to"], str(msg_id)[:8], data["text"])
    await send(sender_ws, {"type": "ack", "msg_id": msg_id})   # 2. confirm
    await deliver(msg)           # 3. push now if the recipient is online
    metrics.record_latency(time.perf_counter() - t0)


async def ws_handler(request):
    """One call of this function runs per connected client."""
    ws = web.WebSocketResponse(heartbeat=5)  # ping every 5 s to detect dead links
    await ws.prepare(request)

    # The client chooses its protocol in the address: /ws?proto=compact
    name = request.query.get("proto", "json")
    if name not in PROTOCOLS:
        name = "json"
    ws_proto[ws] = name
    proto = PROTOCOLS[name]

    metrics.connection_opened()
    user = None
    try:
        async for raw in ws:
            if raw.type != WSMsgType.TEXT:
                continue
            try:
                try:
                    data = proto.decode(raw.data)
                    if not isinstance(data, dict) or data.get("type") not in ALLOWED_TYPES:
                        raise ValueError("unknown type")
                except Exception:
                    metrics.error()
                    await send(ws, {"type": "error", "reason": "bad message"})
                    continue
                kind = data.get("type")
                if kind == "login":
                    # scrypt takes ~50 ms, so run it in a thread (not on the event loop)
                    status = await asyncio.to_thread(
                        store.login, data["user"], data.get("password"))
                    if status in LOGIN_FAILED:
                        await send(ws, {"type": "error", "reason": status})
                        continue
                    user = data["user"]
                    old = clients.get(user)
                    if old is not None and old is not ws and not old.closed:
                        await old.close()      # same user connected again
                    clients[user] = ws
                    log.info("%s connected (%d online)", user, len(clients))
                    if "password" in data:
                        await send(ws, {"type": "login_ok", "status": status})
                    await flush_pending(user)
                elif kind == "msg" and user:
                    metrics.message_received(len(raw.data))
                    await handle_msg(user, data)
                elif kind == "history" and user:
                    msgs = await asyncio.to_thread(
                        store.get_history, user, data["with"],
                        data.get("limit", 50), data.get("before"))
                    await send(ws, {"type": "history", "with": data["with"],
                                    "messages": msgs})
                elif kind == "ack" and user:
                    store.mark_delivered(data["msg_id"], user)
            except (KeyError, TypeError, ValueError) as e:
                metrics.error()
                await send(ws, {"type": "error", "reason": f"bad message: {e}"})
    except Exception:
        metrics.error()
        log.exception("connection error for %s", user)
    finally:
        ws_proto.pop(ws, None)
        metrics.connection_closed()
        # Runs on clean close and on abrupt loss. Removes only this client.
        if user and clients.get(user) is ws:
            del clients[user]
            log.info("%s disconnected (%d online)", user, len(clients))
    return ws


async def stats(request):
    return web.json_response(metrics.snapshot(users_online=len(clients)))


async def dashboard(request):
    return web.Response(text=DASHBOARD_HTML, content_type="text/html")


async def index(request):
    return web.FileResponse(CLIENT_DIR / "index.html")


def main():
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/stats", stats)        # metrics as JSON
    app.router.add_get("/metrics", dashboard)  # metrics page for a phone
    app.router.add_static("/static", CLIENT_DIR)
    web.run_app(app, host="0.0.0.0", port=8080)


if __name__ == "__main__":
    main()