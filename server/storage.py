# server/storage.py
"""Storage of messages that the server accepted but the recipient has not
yet confirmed.

Interface (shared with the database owner, Jana Mohammed):
    save_pending(msg)            store a message dict
    get_pending(user)            all unconfirmed messages for this recipient
    mark_delivered(msg_id, user) delete a message after the recipient's ACK

A message dict has the keys: type, msg_id, from, to, text, ts.
"""


class Storage:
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