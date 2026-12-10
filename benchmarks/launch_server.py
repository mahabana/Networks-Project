# benchmarks/launch_server.py
"""Start the REAL server/server.py for a benchmark, without editing it.

    python benchmarks/launch_server.py sqlite 18080
    python benchmarks/launch_server.py memory 18080

  sqlite  the real server with the real server/storage.py (database file is
          taken from the CHAT_DB environment variable)
  memory  the same server, but with the old in-memory storage (baseline)

The port is replaced so the benchmark never collides with a server you
started yourself on 8080.
"""
import runpy
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    mode, port = sys.argv[1], int(sys.argv[2])
    sys.path.insert(0, str(ROOT / "server"))
    if mode == "memory":
        sys.path.insert(0, str(ROOT / "benchmarks"))
        from memory_storage import MemoryStorage
        import storage as real_storage          # only for its constants
        fake = types.ModuleType("storage")      # server does `from storage import Storage, LOGIN_FAILED`
        fake.Storage = MemoryStorage
        fake.LOGIN_FAILED = real_storage.LOGIN_FAILED
        sys.modules["storage"] = fake

    from aiohttp import web
    real_run_app = web.run_app
    web.run_app = lambda app, **kw: real_run_app(app, **{**kw, "port": port})
    runpy.run_path(str(ROOT / "server" / "server.py"), run_name="__main__")


if __name__ == "__main__":
    main()
