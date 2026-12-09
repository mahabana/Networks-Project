"""Benchmark: JSON vs compact protocol, and plain vs encrypted text.
Run from the repo folder:  python tests/benchmark.py
The encryption part needs PyNaCl (pip install pynacl); it is skipped if missing.
PyNaCl uses the same cipher as the browser code (XSalsa20-Poly1305 secretbox)."""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from protocols import PROTOCOLS  # noqa: E402

N = 20000  # repetitions per measurement
TEXTS = {
    "short (2 chars)": "hi",
    "medium (46 chars)": "hello, are we meeting at the lab at 3pm today?",
    "long (500 chars)": "x" * 500,
}


def make_msg(text):
    return {"type": "msg", "msg_id": "123e4567-e89b-12d3-a456-426614174000",
            "from": "alice", "to": "bob", "text": text, "ts": 1760000000.0}


def measure(proto, msg):
    """Returns (bytes on the wire, microseconds per encode+decode)."""
    wire = proto.encode(msg)
    start = time.perf_counter()
    for _ in range(N):
        proto.decode(proto.encode(msg))
    micros = (time.perf_counter() - start) / N * 1e6
    return len(wire.encode("utf-8")), micros


def protocol_comparison():
    print("=== JSON vs compact protocol ===")
    print(f"{'text':<20}{'protocol':<10}{'bytes':>7}{'us/msg':>10}")
    for label, text in TEXTS.items():
        msg = make_msg(text)
        sizes = {}
        for name, proto in PROTOCOLS.items():
            size, micros = measure(proto, msg)
            sizes[name] = size
            print(f"{label:<20}{name:<10}{size:>7}{micros:>10.2f}")
        saving = 100 * (1 - sizes["compact"] / sizes["json"])
        print(f"{'':<20}compact is {saving:.0f}% smaller\n")


def encryption_comparison():
    try:
        import nacl.secret
    except ImportError:
        print("=== Encryption: skipped (run: pip install pynacl) ===")
        return
    print("=== Plain vs encrypted text (JSON protocol) ===")
    box = nacl.secret.SecretBox(os.urandom(32))
    proto = PROTOCOLS["json"]
    print(f"{'text':<20}{'mode':<11}{'bytes':>7}{'us/msg':>10}")
    for label, text in TEXTS.items():
        plain_size, plain_us = measure(proto, make_msg(text))
        start = time.perf_counter()
        for _ in range(N):
            cipher = base64.b64encode(box.encrypt(text.encode())).decode()
            box.decrypt(base64.b64decode(cipher))
        crypto_us = (time.perf_counter() - start) / N * 1e6
        enc_size, enc_us = measure(proto, make_msg(cipher))
        print(f"{label:<20}{'plain':<11}{plain_size:>7}{plain_us:>10.2f}")
        print(f"{'':<20}{'encrypted':<11}{enc_size:>7}{enc_us + crypto_us:>10.2f}\n")


if __name__ == "__main__":
    protocol_comparison()
    encryption_comparison()