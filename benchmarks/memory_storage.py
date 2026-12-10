# benchmarks/memory_storage.py
"""The ORIGINAL in-memory storage of the server (copied from the first
version of server/storage.py). It is used only as the baseline in the
benchmark "in-memory vs SQLite", so we can measure what the persistent
database costs.

The server now also calls all_msg_ids(), login() and get_history(); they are
implemented here in the simplest in-memory way (guest login only, no history),
so the real server.py can start with this storage."""


class MemoryStorage:
    def __init__(self):
        self.pending = {}   # msg_id -> message dict
        self.seen = set()   # every msg_id ever stored

    def save_pending(self, msg):
        self.pending[msg["msg_id"]] = msg
        self.seen.add(msg["msg_id"])

    def all_msg_ids(self):
        return set(self.seen)

    def login(self, username, password=None):
        return "guest" if password is None else "ok"

    def get_history(self, user, other, limit=50, before=None):
        return []

    def get_pending(self, user):
        return [m for m in self.pending.values() if m["to"] == user]

    def mark_delivered(self, msg_id, user):
        msg = self.pending.get(msg_id)
        if msg is not None and msg["to"] == user:   # only the recipient can confirm
            del self.pending[msg_id]
