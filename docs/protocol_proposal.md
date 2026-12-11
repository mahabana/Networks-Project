# Proposal: registration, history and metrics (Jana Mohammed)

Maha, the database is ready and needs **no change** in `server.py`
(`server/storage.py` keeps `save_pending`, `get_pending`, `mark_delivered`).
Registration, history and metrics need a few lines on the server side, so this
is the proposal you asked for. It is tested: `docs/server_proposal.patch` is a
ready change for `server/server.py` (`git apply docs/server_proposal.patch`),
and `tests/test_accounts.py` checks it.

## 1. Changes to the README protocol table

| Direction | Message | Meaning |
|---|---|---|
| Client to server | `{"type":"login","user":"alice","password":"..."}` | The password is **optional**. First login with a password registers the account. A registered name always needs its password. Without a password and a free name the connection is a guest (old behaviour, `debug.html` keeps working). |
| Server to client | `{"type":"login_ok","status":"registered"}` or `"ok"` | Sent only if the login message contained a password. |
| Server to client | `{"type":"error","reason":"bad_password"}` | Login refused. Other reasons: `password_required`, `invalid_username`, `invalid_registration`. The connection stays open but is not logged in. |
| Client to server | `{"type":"history","with":"bob","limit":50,"before":1760000000.0}` | Ask for the conversation with bob. `limit` (default 50, max 500) and `before` (a `ts`, to load older messages) are optional. |
| Server to client | `{"type":"history","with":"bob","messages":[ ...msg objects... ]}` | Both directions, oldest first. Same fields as a normal `msg`. Only the two users of the conversation can read it. |

Username rule for registration: 3 to 32 letters, digits, `_` or `-`. Password: at least 4 characters.

## 2. Changes to `server/server.py` (all in the patch)

- `login`: call `store.login(user, password)` **in a thread** (`asyncio.to_thread`),
  because password hashing takes about 50 ms and would otherwise stop every other client.
  Refuse the login if the result is in `LOGIN_FAILED`. Set `user` only after it succeeds.
- `history`: 3 lines, `store.get_history(...)`, answer with the `history` message.
- After `store = Storage()` add `seen_ids.update(store.all_msg_ids())`, so a restart does not
  forget processed `msg_id`s (the point you raised).
- Metrics: `from metrics import metrics, DASHBOARD_HTML`, then one call at each event:
  `connection_opened()` / `connection_closed()`, `message_received(len(raw.data))`,
  `message_delivered(nbytes)`, `duplicate_dropped()`, `error()`, `record_latency(seconds)`.
  `send()` now returns the number of bytes. Two routes: `/stats` (JSON) and `/metrics`
  (a page that refreshes every second, usable from a phone at `http://<laptop-ip>:8080/metrics`).
  `metrics.py` only counts; it does not touch your code otherwise.

## 3. What the client needs (Jana Reda)

- Add a password field. If the user typed one, send it as `password` in the login message
  and wait for `login_ok` or `error` before showing the chat.
- When a conversation is opened, send a `history` request and show the `messages`.
  Use the `msg_id` to skip messages that were already shown (client rule 4).

## 4. Other points

- The database file is `server/chat.db` (set another path with the environment variable
  `CHAT_DB`). It must be in `.gitignore` because it contains password hashes:
  `server/chat.db*` (the `-wal` and `-shm` files are part of SQLite).
- The old tests (`smoke_test`, `test_reliability`, `test_offline`) all use alice and bob and
  expect an empty server. Because messages are now saved, run them with `python tests/run_all_tests.py`
  (it starts a fresh temporary database for each test).
- Before the demo, delete `server/chat.db*` to start with an empty history.

## 5. Per-protocol metrics (for Maha)

`metrics.py` counts messages and bytes per protocol, and the `/metrics` page shows a small table (`by_protocol` in
`/stats`). Existing calls keep working: no protocol means `json`, so until the calls pass the protocol name, every
message is counted as json.

`docs/server_metrics_protocol.patch` is a tested change for the current `server/server.py` (three one-line changes,
using your `ws_proto` dictionary):

- `message_received(len(raw.data), ws_proto.get(ws, "json"))`: the protocol of the **sending** connection
- `message_delivered(..., ws_proto.get(target, "json"))` in `deliver` and `message_delivered(..., ws_proto.get(ws, "json"))`
  in `flush_pending`: the protocol of the **receiving** connection

Apply it with `git apply docs/server_metrics_protocol.patch`, then `python tests/run_all_tests.py`.

## 6. Encrypted text and the database

The database stores `text` exactly as it arrives and never reads it, so encrypted text works without any change.
It is longer than the plain text, so history entries of encrypted chats look like random characters in the
database file; each client decrypts them when it displays them. The passphrase never reaches the server
or the database.
