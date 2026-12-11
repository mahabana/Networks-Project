# tests/run_all_tests.py
"""Run every test with ONE command:   python tests/run_all_tests.py

Why this file exists: the server tests (smoke_test, test_reliability,
test_offline) all use the users "alice" and "bob" and expect an EMPTY server.
Since the messages are now saved in a database file, each test needs a fresh
database. This script starts a new server with a new temporary database for
each test, runs the test, and stops the server again. The real
server/chat.db is never touched.

Stop your own running server first (it uses the same port 8080).
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
PORT = 8080

# (file, needs a running server on port 8080)
TESTS = [
    ("tests/test_storage.py", False),
    ("tests/test_persistence.py", False),
    ("tests/test_protocols.py", False),   # Raghad: JSON and compact codecs
    ("tests/smoke_test.py", True),
    ("tests/test_reliability.py", True),
    ("tests/test_offline.py", True),
    ("tests/test_negotiation.py", True),  # Maha: ?proto=compact, JSON and compact clients together
    ("tests/test_accounts.py", True),   # says SKIPPED until the server supports passwords
]


def port_open():
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=0.3).close()
        return True
    except OSError:
        return False


def run_with_server(test):
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, CHAT_DB=os.path.join(tmp, "fresh.db"))
    srv = subprocess.Popen([PY, str(ROOT / "server" / "server.py")], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):                 # wait up to 5 s for the port
            if port_open():
                break
            time.sleep(0.1)
        else:
            print("  server did not start"); return False
        r = subprocess.run([PY, str(ROOT / test)], capture_output=True,
                           text=True, timeout=120)
        out = r.stdout
        print("\n".join("  " + line for line in out.strip().splitlines()))
        if r.returncode != 0:
            print(r.stderr[-800:])
        # these scripts print PASSED / FAILED lines instead of exit codes
        return r.returncode == 0 and "FAILED" not in out
    finally:
        srv.terminate()
        srv.wait(timeout=10)


def main():
    if port_open():
        sys.exit(f"Port {PORT} is in use. Stop the running server and try again.")
    good = True
    for test, needs_server in TESTS:
        print(f"\n=== {test}")
        if needs_server:
            ok = run_with_server(test)
        else:
            r = subprocess.run([PY, str(ROOT / test)], capture_output=True,
                               text=True, timeout=300)
            tail = (r.stdout + r.stderr).strip().splitlines()[-4:]
            print("\n".join("  " + line for line in tail))
            ok = r.returncode == 0
        print("  ->", "OK" if ok else "PROBLEM")
        good &= ok
    print("\nALL TESTS OK" if good else "\nSOME TESTS HAD PROBLEMS")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
