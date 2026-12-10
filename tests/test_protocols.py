"""Tests for server/protocols.py (JSON and compact protocols)."""
import os
import sys
import unittest

# Let the test find server/protocols.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from protocols import PROTOCOLS  # noqa: E402

SAMPLES = [
    {"type": "login", "user": "alice"},
    {"type": "msg", "msg_id": "123e4567-e89b-12d3-a456-426614174000",
     "to": "bob", "text": "hi"},                                   # client -> server
    {"type": "msg", "msg_id": "123e4567-e89b-12d3-a456-426614174000",
     "from": "alice", "to": "bob", "text": "hi", "ts": 1760000000.0},  # server -> client
    {"type": "ack", "msg_id": "123e4567-e89b-12d3-a456-426614174000"},
    {"type": "error", "reason": "unknown user"},
]

# Text that could break a naive format
TRICKY_TEXTS = [
    "a|b|c",              # contains the separator
    "line1\nline2",       # newline
    "100% sure",          # percent sign (used by escaping)
    "مرحبا 👋",            # Arabic and emoji
    "  spaces  ",
]


class ProtocolTests(unittest.TestCase):
    def test_roundtrip_all_message_types(self):
        for name, proto in PROTOCOLS.items():
            for msg in SAMPLES:
                with self.subTest(protocol=name, type=msg["type"]):
                    self.assertEqual(proto.decode(proto.encode(msg)), msg)

    def test_tricky_text_survives(self):
        for name, proto in PROTOCOLS.items():
            for text in TRICKY_TEXTS:
                msg = {"type": "msg", "msg_id": "id1", "from": "a",
                       "to": "b", "text": text, "ts": 1.5}
                with self.subTest(protocol=name, text=text):
                    self.assertEqual(proto.decode(proto.encode(msg))["text"], text)

    def test_encrypted_text_survives(self):
        # base64 ciphertext as produced by clientcrypto.js (contains + / =)
        cipher = "Zm9vYmFy+/abc123=="
        msg = {"type": "msg", "msg_id": "id1", "to": "b", "text": cipher}
        for name, proto in PROTOCOLS.items():
            with self.subTest(protocol=name):
                self.assertEqual(proto.decode(proto.encode(msg))["text"], cipher)

    def test_compact_wire_format(self):
        wire = PROTOCOLS["compact"].encode({"type": "ack", "msg_id": "abc"})
        self.assertEqual(wire, "ACK|abc")

    def test_unknown_type_is_rejected(self):
        # The compact protocol only knows the 5 listed message types
        with self.assertRaises(KeyError):
            PROTOCOLS["compact"].encode({"type": "bogus"})
        with self.assertRaises(KeyError):
            PROTOCOLS["compact"].decode("BOGUS|x")
        # JSON accepts any type, so the server must validate it itself
        self.assertEqual(PROTOCOLS["json"].decode('{"type":"bogus"}')["type"], "bogus")

    def test_compact_is_smaller_than_json(self):
        msg = SAMPLES[2]
        json_size = len(PROTOCOLS["json"].encode(msg))
        compact_size = len(PROTOCOLS["compact"].encode(msg))
        print(f"\nJSON: {json_size} bytes, compact: {compact_size} bytes")
        self.assertLess(compact_size, json_size)


if __name__ == "__main__":
    unittest.main(verbosity=2)