# benchmarks/memory_storage.py
"""The ORIGINAL in-memory storage of the server (copied from the first
version of server/storage.py). It is used only as the baseline in the
benchmark "in-memory vs SQLite", so we can measure what the persistent
database costs."""


class MemoryStorage:
    def __init__(self):
        self.pending = {}   # msg_id -> message dict

    def save_pending(self, msg):
        self.pending[msg["msg_id"]] = msg

    def get_pending(self, user):
        return [m for m in self.pending.values() if m["to"] == user]

    def mark_delivered(self, msg_id, user):
        msg = self.pending.get(msg_id)
        if msg is not None and msg["to"] == user:   # only the recipient can confirm
            del self.pending[msg_id]
