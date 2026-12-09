# server/storage.py
"""SQLite storage for the chat server (owner of this part: Jana Mohammed).

The server uses exactly three functions, and their names and arguments are
unchanged from the first version:

    save_pending(msg)             store a message dict
                                  (keys: type, msg_id, from, to, text, ts)
    get_pending(user)             messages for this recipient that the
                                  recipient has not confirmed yet
    mark_delivered(msg_id, user)  called when the recipient sends its ACK

What is different inside:

  * Messages are kept in SQLite (file server/chat.db), so they survive a
    server restart.
  * A message is NOT deleted after the ACK. The column `delivered` changes
    from 0 to 1, so the full history stays in the table and can be read
    from any device (additional feature: persistent database).
  * `msg_id` is the PRIMARY KEY. A repeated message cannot be stored twice,
    even after a restart (no duplication).

Extra functions (optional for the server, see docs/protocol_proposal.md):

    all_msg_ids()                 set of every stored msg_id (load at startup)
    get_history(user, other, ...) conversation between two users
    login(user, password=None)    registration and password check
"""

import hashlib
import hmac
import os
import sqlite3
import threading
import time
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / "chat.db"

# Results of Storage.login() that mean "do not log this connection in".
LOGIN_FAILED = {"invalid_username", "password_required", "bad_password",
                "invalid_registration"}


class StorageError(Exception):
    """A normal, expected problem (bad username, short password, ...)."""


class UserExistsError(StorageError):
    pass


class Storage:
    # scrypt settings: the usual "interactive login" values. One hash takes
    # about 50 ms, which is slow enough to make password guessing expensive.
    _SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)

    def __init__(self, path=None):
        # Order: explicit argument, then env CHAT_DB, then server/chat.db
        self.path = str(path or os.environ.get("CHAT_DB") or DEFAULT_DB)
        self._local = threading.local()        # one connection per thread
        self._write_lock = threading.Lock()    # one writer at a time
        self._init_schema()

    # ------------------------------------------------------------------
    # connection and schema
    # ------------------------------------------------------------------
    def _conn(self):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")    # reads do not block writes
            conn.execute("PRAGMA synchronous=NORMAL")  # safe with WAL, much faster
            self._local.conn = conn
        return conn

    def close(self):
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    def _init_schema(self):
        with self._write_lock:
            c = self._conn()
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username      TEXT PRIMARY KEY,
                    salt          BLOB NOT NULL,   -- random, different per user
                    password_hash BLOB NOT NULL,   -- scrypt(password, salt)
                    created_at    REAL NOT NULL
                );

                -- One row per chat message. The history is this table.
                CREATE TABLE IF NOT EXISTS messages (
                    msg_id       TEXT PRIMARY KEY,        -- from the sender (uuid)
                    sender       TEXT NOT NULL,
                    receiver     TEXT NOT NULL,
                    text         TEXT NOT NULL,
                    ts           REAL NOT NULL,           -- set by the server
                    delivered    INTEGER NOT NULL DEFAULT 0,  -- 0 = not ACKed yet
                    delivered_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_pending
                    ON messages(receiver, delivered);
                CREATE INDEX IF NOT EXISTS idx_pair
                    ON messages(sender, receiver, ts);
                """
            )
            c.commit()

    # ------------------------------------------------------------------
    # the three functions used by server.py (same names and arguments)
    # ------------------------------------------------------------------
    @staticmethod
    def _to_msg(row):
        return {"type": "msg", "msg_id": row["msg_id"], "from": row["sender"],
                "to": row["receiver"], "text": row["text"], "ts": row["ts"]}

    def save_pending(self, msg):
        """Store a message with delivered = 0.
        Returns True if it was new, False if this msg_id was already stored
        (INSERT OR IGNORE does nothing for an existing primary key)."""
        with self._write_lock:
            c = self._conn()
            cur = c.execute(
                "INSERT OR IGNORE INTO messages"
                "(msg_id, sender, receiver, text, ts, delivered) "
                "VALUES (?,?,?,?,?,0)",
                (msg["msg_id"], msg["from"], msg["to"], msg["text"], msg["ts"]))
            c.commit()
            return cur.rowcount == 1

    def get_pending(self, user):
        """All messages for `user` that are not confirmed yet (oldest first)."""
        rows = self._conn().execute(
            "SELECT * FROM messages WHERE receiver=? AND delivered=0 "
            "ORDER BY ts, rowid", (user,))
        return [self._to_msg(r) for r in rows]

    def mark_delivered(self, msg_id, user):
        """Recipient confirmed the message. Only the recipient can confirm it,
        and confirming twice is harmless. The row is kept (history)."""
        with self._write_lock:
            c = self._conn()
            c.execute(
                "UPDATE messages SET delivered=1, delivered_at=? "
                "WHERE msg_id=? AND receiver=? AND delivered=0",
                (time.time(), msg_id, user))
            c.commit()

    # ------------------------------------------------------------------
    # extra: duplicates after a restart, and history
    # ------------------------------------------------------------------
    def all_msg_ids(self):
        """Every stored msg_id. The server can load this into seen_ids at
        startup, so a restart does not make it forget processed messages."""
        return {r[0] for r in self._conn().execute("SELECT msg_id FROM messages")}

    def has_message(self, msg_id):
        return self._conn().execute(
            "SELECT 1 FROM messages WHERE msg_id=?", (msg_id,)).fetchone() is not None

    def count_messages(self):
        return self._conn().execute("SELECT COUNT(*) FROM messages").fetchone()[0]

    def get_history(self, user, other, limit=50, before=None):
        """The conversation between two users (both directions), oldest first.
        Returns the newest `limit` messages; pass `before` (a ts) to load
        older ones. Only messages between `user` and `other` are returned."""
        limit = max(1, min(int(limit), 500))
        sql = ("SELECT * FROM messages WHERE "
               "((sender=? AND receiver=?) OR (sender=? AND receiver=?)) ")
        args = [user, other, other, user]
        if before is not None:
            sql += "AND ts < ? "
            args.append(before)
        sql += "ORDER BY ts DESC, rowid DESC LIMIT ?"
        args.append(limit)
        rows = self._conn().execute(sql, args).fetchall()
        return [self._to_msg(r) for r in reversed(rows)]

    # ------------------------------------------------------------------
    # extra: registration and login
    # ------------------------------------------------------------------
    def _hash(self, password, salt):
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, **self._SCRYPT)

    @staticmethod
    def _valid_username(name):
        return (isinstance(name, str) and 3 <= len(name) <= 32
                and name.replace("_", "").replace("-", "").isalnum())

    def user_exists(self, username):
        return self._conn().execute(
            "SELECT 1 FROM users WHERE username=?", (username,)).fetchone() is not None

    def create_user(self, username, password):
        if not self._valid_username(username):
            raise StorageError("username: 3-32 letters, digits, _ or -")
        if not isinstance(password, str) or len(password) < 4:
            raise StorageError("password: at least 4 characters")
        salt = os.urandom(16)
        pw_hash = self._hash(password, salt)
        with self._write_lock:
            c = self._conn()
            try:
                c.execute("INSERT INTO users VALUES (?,?,?,?)",
                          (username, salt, pw_hash, time.time()))
                c.commit()
            except sqlite3.IntegrityError:
                raise UserExistsError(username)

    def verify_login(self, username, password):
        row = self._conn().execute(
            "SELECT salt, password_hash FROM users WHERE username=?",
            (username,)).fetchone()
        if row is None or not isinstance(password, str):
            self._hash("x", b"\0" * 16)     # same work, so timing does not
            return False                    # reveal which usernames exist
        return hmac.compare_digest(self._hash(password, row["salt"]),
                                   row["password_hash"])

    def login(self, username, password=None):
        """Decide what a login message means. Returns one of:
            "guest"       no password, name not registered (old behaviour)
            "registered"  first login with a password: account created
            "ok"          registered user, correct password
          and these failures (see LOGIN_FAILED):
            "invalid_username", "password_required", "bad_password",
            "invalid_registration"
        A registered name always needs its password, so nobody can
        pretend to be a registered user.
        NOTE: this takes about 50 ms (scrypt). In an asyncio server call it
        with `await asyncio.to_thread(store.login, user, password)`."""
        if not isinstance(username, str) or not username or len(username) > 64:
            return "invalid_username"
        if self.user_exists(username):
            if password is None:
                return "password_required"
            return "ok" if self.verify_login(username, password) else "bad_password"
        if password is None:
            return "guest"
        try:
            self.create_user(username, password)
            return "registered"
        except UserExistsError:             # two logins raced; check again
            return "ok" if self.verify_login(username, password) else "bad_password"
        except StorageError:
            return "invalid_registration"
