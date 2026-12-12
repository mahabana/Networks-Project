# tests/test_storage.py
"""Unit tests for server/storage.py and server/metrics.py.
No server needs to be running.

Run from the project folder:
    python -m unittest tests.test_storage -v       (or)
    python tests/test_storage.py
"""
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from storage import Storage, StorageError, LOGIN_FAILED   # noqa: E402
from metrics import Metrics                                 # noqa: E402


def msg(msg_id, sender, to, text, ts):
    """A message dict like the one server.py builds."""
    return {"type": "msg", "msg_id": msg_id, "from": sender, "to": to,
            "text": text, "ts": ts}


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Storage(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    # ---- the three functions used by server.py ----------------------
    def test_pending_roundtrip_same_dict_shape(self):
        m = msg("m1", "alice", "bob", "hi", 1.5)
        self.db.save_pending(m)
        self.assertEqual(self.db.get_pending("bob"), [m])
        self.assertEqual(self.db.get_pending("alice"), [])

    def test_pending_oldest_first(self):
        self.db.save_pending(msg("b", "alice", "bob", "two", 2.0))
        self.db.save_pending(msg("a", "alice", "bob", "one", 1.0))
        self.assertEqual([m["text"] for m in self.db.get_pending("bob")],
                         ["one", "two"])

    def test_mark_delivered_hides_but_keeps_row(self):
        self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0))
        self.db.mark_delivered("m1", "bob")
        self.db.mark_delivered("m1", "bob")              # twice is harmless
        self.assertEqual(self.db.get_pending("bob"), [])
        self.assertEqual(self.db.count_messages(), 1)    # NOT deleted
        self.assertEqual(len(self.db.get_history("alice", "bob")), 1)

    def test_only_the_recipient_can_confirm(self):
        self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0))
        self.db.mark_delivered("m1", "carol")            # wrong user
        self.db.mark_delivered("m1", "alice")            # the sender
        self.assertEqual(len(self.db.get_pending("bob")), 1)

    def test_unconfirmed_messages_come_again(self):
        self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0))
        self.assertEqual(len(self.db.get_pending("bob")), 1)
        self.assertEqual(len(self.db.get_pending("bob")), 1)   # still there

    # ---- no duplication -------------------------------------------------
    def test_same_msg_id_is_stored_once(self):
        self.assertTrue(self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0)))
        self.assertFalse(self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0)))
        self.assertEqual(self.db.count_messages(), 1)
        self.assertEqual(len(self.db.get_pending("bob")), 1)

    def test_duplicate_after_delivery_does_not_come_back(self):
        self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0))
        self.db.mark_delivered("m1", "bob")
        self.db.save_pending(msg("m1", "alice", "bob", "hi", 1.0))   # retry
        self.assertEqual(self.db.get_pending("bob"), [])

    def test_all_msg_ids(self):
        self.db.save_pending(msg("m1", "alice", "bob", "a", 1.0))
        self.db.save_pending(msg("m2", "bob", "alice", "b", 2.0))
        self.assertEqual(self.db.all_msg_ids(), {"m1", "m2"})
        self.assertTrue(self.db.has_message("m1"))
        self.assertFalse(self.db.has_message("zzz"))

    def test_threads_saving_same_message_store_it_once(self):
        results = []
        def worker():
            results.append(self.db.save_pending(msg("same", "a", "b", "x", 1.0)))
            self.db.close()
        ts = [threading.Thread(target=worker) for _ in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(results.count(True), 1)
        self.assertEqual(self.db.count_messages(), 1)

    # ---- encrypted text (Raghad's end-to-end encryption) ------------------
    def test_ciphertext_text_is_stored_exactly_as_received(self):
        """The server only relays the encrypted text; storage must never
        change, trim, decode or reinterpret it (base64, long, odd characters)."""
        import base64
        import os
        texts = [
            base64.b64encode(os.urandom(40 + 5)).decode(),      # short message
            base64.b64encode(os.urandom(40 + 5000)).decode(),   # about 6.7 KB
            base64.b64encode(os.urandom(40 + 100000)).decode(), # about 133 KB
            "a|b\nc\"d'e;--",                                  # characters that break naive code
            "\u0645\u0631\u062d\u0628\u0627 \U0001F600",   # Arabic and an emoji
        ]
        for i, t in enumerate(texts):
            self.db.save_pending(msg(f"c{i}", "alice", "bob", t, float(i)))
        self.assertEqual([m["text"] for m in self.db.get_pending("bob")], texts)
        self.assertEqual([m["text"] for m in self.db.get_history("alice", "bob")], texts)

    # ---- persistence -----------------------------------------------------
    def test_survives_restart(self):
        self.db.save_pending(msg("m1", "alice", "bob", "keep me", 1.0))
        path = self.db.path
        self.db.close()
        db2 = Storage(path)                              # "restart"
        self.assertEqual(db2.get_pending("bob")[0]["text"], "keep me")
        db2.close()

    # ---- history -----------------------------------------------------------
    def test_history_both_directions_in_order(self):
        self.db.save_pending(msg("1", "alice", "bob", "a1", 1.0))
        self.db.save_pending(msg("2", "bob", "alice", "b1", 2.0))
        self.db.save_pending(msg("3", "alice", "bob", "a2", 3.0))
        self.db.save_pending(msg("4", "alice", "carol", "other", 4.0))
        h = self.db.get_history("alice", "bob")
        self.assertEqual([m["text"] for m in h], ["a1", "b1", "a2"])
        self.assertEqual(h, self.db.get_history("bob", "alice"))

    def test_history_limit_and_paging(self):
        for i in range(10):
            self.db.save_pending(msg(f"m{i}", "alice", "bob", str(i), float(i)))
        self.assertEqual([m["text"] for m in self.db.get_history("alice", "bob", limit=3)],
                         ["7", "8", "9"])
        self.assertEqual([m["text"] for m in
                          self.db.get_history("alice", "bob", limit=3, before=7.0)],
                         ["4", "5", "6"])

    # ---- registration and login ----------------------------------------
    def test_guest_registration_and_login_flow(self):
        self.assertEqual(self.db.login("alice"), "guest")             # old behaviour
        self.assertEqual(self.db.login("alice", "secret1"), "registered")
        self.assertEqual(self.db.login("alice", "secret1"), "ok")
        self.assertEqual(self.db.login("alice", "wrong"), "bad_password")
        self.assertEqual(self.db.login("alice"), "password_required")  # no stealing
        self.assertEqual(self.db.login("bob"), "guest")                # others unaffected

    def test_failed_results_are_in_login_failed(self):
        self.db.login("alice", "secret1")
        for res in (self.db.login("alice", "x"), self.db.login("alice"),
                    self.db.login(""), self.db.login("ab", "secret1")):
            self.assertIn(res, LOGIN_FAILED)

    def test_username_and_password_rules(self):
        with self.assertRaises(StorageError):
            self.db.create_user("a", "secret1")
        with self.assertRaises(StorageError):
            self.db.create_user("dave", "abc")
        self.assertEqual(self.db.login("a", "secret1"), "invalid_registration")

    def test_password_not_stored_in_plain_text_and_salted(self):
        self.db.create_user("alice", "secret1")
        self.db.create_user("dave", "secret1")
        rows = {r["username"]: r for r in self.db._conn().execute(
            "SELECT * FROM users")}
        self.assertNotIn(b"secret1", rows["alice"]["password_hash"])
        self.assertNotEqual(rows["alice"]["password_hash"],
                            rows["dave"]["password_hash"])   # different salts


class MetricsTests(unittest.TestCase):
    def test_connections_and_peak(self):
        m = Metrics()
        m.connection_opened(); m.connection_opened(); m.connection_closed()
        s = m.snapshot()
        self.assertEqual((s["active_connections"], s["peak_connections"],
                          s["total_connections"], s["total_disconnects"]),
                         (1, 2, 2, 1))

    def test_never_negative(self):
        m = Metrics()
        m.connection_closed()
        self.assertEqual(m.snapshot()["active_connections"], 0)

    def test_counters_rate_and_processing_time(self):
        m = Metrics()
        for _ in range(10):
            m.message_received(100); m.message_delivered(100)
        m.duplicate_dropped(); m.error()
        for v in (0.001, 0.002, 0.003):
            m.record_latency(v)
        s = m.snapshot(users_online=3)
        self.assertEqual((s["messages_received"], s["bytes_in"], s["bytes_out"]),
                         (10, 1000, 1000))
        self.assertEqual((s["duplicates_dropped"], s["errors"], s["users_online"]),
                         (1, 1, 3))
        self.assertGreater(s["messages_per_second"], 0)
        self.assertAlmostEqual(s["processing_avg_ms"], 2.0, places=2)

    def test_counts_per_protocol(self):
        m = Metrics()
        m.message_received(100)                  # no protocol = json (old calls)
        m.message_received(60, "compact")
        m.message_delivered(120, "compact")
        m.message_delivered(50, "json")
        s = m.snapshot()
        self.assertEqual(s["by_protocol"]["json"],
                         {"messages_received": 1, "messages_delivered": 1,
                          "bytes_in": 100, "bytes_out": 50})
        self.assertEqual(s["by_protocol"]["compact"],
                         {"messages_received": 1, "messages_delivered": 1,
                          "bytes_in": 60, "bytes_out": 120})
        self.assertEqual((s["messages_received"], s["bytes_in"], s["bytes_out"]),
                         (2, 160, 170))          # totals still add up

    def test_reset_clears_protocol_counters(self):
        m = Metrics()
        m.message_received(10, "compact")
        m.reset()
        self.assertEqual(m.snapshot()["by_protocol"], {})

    def test_thread_safety(self):
        m = Metrics()
        def work():
            for _ in range(1000):
                m.message_received(1)
        ts = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(m.snapshot()["messages_received"], 8000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
