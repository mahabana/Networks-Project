# benchmarks/run_benchmarks.py
"""One command for all measurements. It also writes the report
docs/performance_results.md, so no numbers are typed by hand.

1) In-memory vs SQLite (the cost of the persistent database).
   The script starts the real server twice by itself, once per storage:
       python benchmarks/run_benchmarks.py

2) Network conditions: run against the REAL server over Wi-Fi.
   Start the server on the laptop (python server/server.py), then on ANOTHER
   computer on the same Wi-Fi (with this project folder):
       python benchmarks/run_benchmarks.py --url ws://192.168.1.20:8080/ws \
           --label wifi_near --note "laptop 2 m from the router, 4 phones idle"
       python benchmarks/run_benchmarks.py --url ws://192.168.1.20:8080/ws \
           --label wifi_far --note "laptop 10 m from the router, 1 wall"
   (replace the address with the server laptop's IP address)

3) Protocol and encryption comparison (needs: pip install pynacl).
   Starts the real server by itself with SQLite storage and measures the
   variants json_plain and json_encrypted:
       python benchmarks/run_benchmarks.py --protocols
   After Raghad's compact protocol is merged AND Maha has added it to the
   server (ws://.../ws?proto=compact), also measure compact_plain and
   compact_encrypted:
       python benchmarks/run_benchmarks.py --protocols --with-compact
   One variant over Wi-Fi (against a running server):
       python benchmarks/run_benchmarks.py --url ws://IP:8080/ws --label wifi_encrypted \
           --note "..." --encrypt        (add --proto compact for the compact format)

4) Rebuild only the reports from the saved CSV files:
       python benchmarks/run_benchmarks.py --report-only

Every run also writes docs/readme_section.md: your README section (half a page,
bullets and the real tables) built from the saved CSV files. Paste it into
README.md in place of the old section.

Results are saved as CSV files in benchmarks/results/ (one per label and
measurement) and can be used directly for charts.
"""
import argparse
import asyncio
import csv
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
REPORT = ROOT / "docs" / "performance_results.md"
sys.path.insert(0, str(HERE))
import bench                                            # noqa: E402

LAT_COLS = ["label", "date", "machine", "note", "messages", "payload_bytes",
            "avg_ms", "median_ms", "p95_ms", "max_ms", "ack_avg_ms", "frame_bytes"]
SCA_COLS = ["label", "date", "machine", "note", "clients", "messages", "lost",
            "throughput_msg_s", "avg_ms", "median_ms", "p95_ms", "max_ms", "frame_bytes"]


# ---------------------------------------------------------------- running
def machine():
    return f"{platform.system()} {platform.release()}, Python {platform.python_version()}"


def save_csv(path, cols, rows):
    RESULTS.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def run_suite(url, label, note, a, codec=None):
    base = {"label": label, "date": time.strftime("%Y-%m-%d %H:%M"),
            "machine": machine(), "note": note}
    print(f"\n[{label}] latency ({a.n} messages, {a.payload} bytes) ...", flush=True)
    lat = {**base, **asyncio.run(bench.run_latency(url, a.n, a.payload, codec))}
    print("  ", {k: lat.get(k) for k in ("avg_ms", "median_ms", "p95_ms", "max_ms")})
    save_csv(RESULTS / f"{label}_latency.csv", LAT_COLS, [lat])
    if a.skip_scalability:
        return
    rows = []
    for n in a.clients:
        print(f"[{label}] scalability with {n} clients ...", flush=True)
        r = {**base, **asyncio.run(bench.run_scalability(url, n, a.per_client, a.payload, codec))}
        print("  ", {k: r.get(k) for k in ("throughput_msg_s", "avg_ms", "p95_ms", "lost")})
        rows.append(r)
    save_csv(RESULTS / f"{label}_scalability.csv", SCA_COLS, rows)


def wait_for_port(port, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit(f"The server did not start on port {port}.")


def compare_local(a):
    note = ("server and load generator on the same laptop (loopback, no Wi-Fi); "
            "the real server/server.py with the storage named in the label")
    for label, mode in (("in_memory", "memory"), ("sqlite", "sqlite")):
        env = dict(os.environ, CHAT_DB=os.path.join(tempfile.mkdtemp(), "bench.db"))
        proc = subprocess.Popen(
            [sys.executable, str(HERE / "launch_server.py"), mode, str(a.port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_for_port(a.port)
            run_suite(f"ws://127.0.0.1:{a.port}/ws", label, note, a)
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def protocols_local(a):
    """json/compact x plain/encrypted on the real server with SQLite storage."""
    variants = [("json", False), ("json", True)]
    if a.with_compact:
        variants += [("compact", False), ("compact", True)]
    codecs = [bench.Codec(pr, enc) for pr, enc in variants]   # fail early if a module is missing
    note = ("server and load generator on the same laptop (loopback, no Wi-Fi); real server "
            "with SQLite storage; text is encrypted/decrypted by the benchmark client "
            "(XSalsa20-Poly1305, as in the browser code) when the label says encrypted")
    env = dict(os.environ, CHAT_DB=os.path.join(tempfile.mkdtemp(), "bench.db"))
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "launch_server.py"), "sqlite", str(a.port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_port(a.port)
        for codec in codecs:
            run_suite(f"ws://127.0.0.1:{a.port}/ws", codec.label, note, a, codec)
    finally:
        proc.terminate()
        proc.wait(timeout=10)


# ---------------------------------------------------------------- report
def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pick_clients(sca, labels):
    """Client count shown in the protocol table: 25 if measured, else the largest."""
    counts = sorted({int(r["clients"]) for l in labels for r in sca.get(l, [])})
    return 25 if 25 in counts else (counts[-1] if counts else None)


def scal_row(sca, label, n):
    for r in sca.get(label, []):
        if int(r["clients"]) == n:
            return r
    return None


def proto_row(l, lat, sca, n):
    r = scal_row(sca, l, n)
    return [l, lat[l]["avg_ms"], lat[l]["p95_ms"], lat[l].get("frame_bytes") or "-",
            r["throughput_msg_s"] if r else "-", r["p95_ms"] if r else "-"]


def pct(a, b):
    """How much bigger b is than a, in percent."""
    return round(100 * (b / a - 1)) if a else 0


def proto_sentences(lat):
    out = []
    jp, je = lat.get("json_plain"), lat.get("json_encrypted")
    cp, ce = lat.get("compact_plain"), lat.get("compact_encrypted")
    if jp and je:
        d = f(je["avg_ms"]) - f(jp["avg_ms"])
        out.append(f"Encryption (JSON): +{round(d, 3)} ms average latency per message "
                   f"({pct(f(jp['avg_ms']), f(je['avg_ms']))}%) and "
                   f"{pct(f(jp['frame_bytes']), f(je['frame_bytes']))}% larger frames "
                   f"({jp['frame_bytes']} to {je['frame_bytes']} bytes).")
    if jp and cp:
        out.append(f"Compact vs JSON (plain text): frames {jp['frame_bytes']} vs {cp['frame_bytes']} bytes "
                   f"({-pct(f(jp['frame_bytes']), f(cp['frame_bytes']))}% smaller), average latency "
                   f"{jp['avg_ms']} vs {cp['avg_ms']} ms.")
    if je and ce:
        out.append(f"Compact vs JSON (encrypted text): frames {je['frame_bytes']} vs {ce['frame_bytes']} bytes, "
                   f"average latency {je['avg_ms']} vs {ce['avg_ms']} ms.")
    return out


def build_report():
    lat = {r["label"]: r for p in sorted(RESULTS.glob("*_latency.csv")) for r in read(p)}
    sca = {}
    for p in sorted(RESULTS.glob("*_scalability.csv")):
        rows = read(p)
        if rows:
            sca[rows[0]["label"]] = rows
    if not lat and not sca:
        raise SystemExit("No results yet. Run: python benchmarks/run_benchmarks.py")

    storage = ["in_memory", "sqlite"]
    proto = ["json_plain", "json_encrypted", "compact_plain", "compact_encrypted"]
    order = [l for l in storage + proto if l in lat] + \
            sorted(l for l in lat if l not in storage + proto)
    md = ["# Performance results (Member 4)", "",
          "Generated automatically by `benchmarks/run_benchmarks.py` from the "
          "CSV files in `benchmarks/results/`. Every number comes from a real "
          "run; the conditions of each run are listed in section 1.", ""]

    md += ["## 1. Conditions of each run", "",
           table(["Run", "Date", "Machine", "Conditions"],
                 [[l, lat[l]["date"], lat[l]["machine"], lat[l]["note"]] for l in order]),
           "", "Latency test: 1 sender and 1 receiver, messages one after another "
           "(first 20 are a warm-up and not counted). Scalability test: N clients "
           "all send as fast as they can to random other clients. Message "
           "size and counts are in the CSV files.", ""]

    md += ["## 2. Latency", "",
           "Delivery = time from send until the receiver gets the message. "
           "ACK = time until the sender gets the server's ACK.", "",
           table(["Run", "Messages", "Avg (ms)", "Median (ms)", "p95 (ms)", "Max (ms)", "ACK avg (ms)"],
                 [[l, lat[l]["messages"], lat[l]["avg_ms"], lat[l]["median_ms"],
                   lat[l]["p95_ms"], lat[l]["max_ms"], lat[l]["ack_avg_ms"]] for l in order]), ""]

    if sca:
        md += ["## 3. Scalability (number of simultaneous clients)", ""]
        for l in order:
            if l in sca:
                md += [f"**{l}**", "",
                       table(["Clients", "Messages", "Lost", "Throughput (msg/s)",
                              "Avg (ms)", "p95 (ms)", "Max (ms)"],
                             [[r["clients"], r["messages"], r["lost"], r["throughput_msg_s"],
                               r["avg_ms"], r["p95_ms"], r["max_ms"]] for r in sca[l]]), ""]
        lost = sum(int(float(r["lost"] or 0)) for rows in sca.values() for r in rows)
        md += [f"- Messages lost in all scalability runs: **{lost}**.", ""]

    if "in_memory" in lat and "sqlite" in lat:
        m, s = lat["in_memory"], lat["sqlite"]
        md += ["## 4. Additional feature: persistent database (SQLite) vs in-memory", "",
               f"- Average delivery latency: {m['avg_ms']} ms in memory vs {s['avg_ms']} ms "
               f"with SQLite (p95: {m['p95_ms']} vs {s['p95_ms']} ms)."]
        if f(m["avg_ms"]) and f(s["avg_ms"]):
            md.append(f"- SQLite adds about {round(f(s['avg_ms']) - f(m['avg_ms']), 3)} ms "
                      f"per message ({round(100 * (f(s['avg_ms']) / f(m['avg_ms']) - 1))}% "
                      "of the in-memory latency).")
        if "in_memory" in sca and "sqlite" in sca:
            big_m, big_s = sca["in_memory"][-1], sca["sqlite"][-1]
            md.append(f"- At {big_s['clients']} clients: throughput {big_m['throughput_msg_s']} "
                      f"msg/s in memory vs {big_s['throughput_msg_s']} msg/s with SQLite; "
                      f"p95 latency {big_m['p95_ms']} vs {big_s['p95_ms']} ms.")
        md += ["- What it buys: messages survive a server restart and the full history "
               "stays available (in memory, a restart loses every unconfirmed message).", ""]

    protos = [l for l in proto if l in lat]
    if protos:
        n_ref = pick_clients(sca, protos)
        md += ["## 5. Application protocol and encryption", "",
               "Same server (SQLite storage), same test, different message format and text "
               "encryption. Frame = size in bytes of one msg frame sent by a client; the encrypted "
               "text is base64 (nonce 24 B + tag 16 B + text, x 4/3).", "",
               table(["Variant", "Avg (ms)", "p95 (ms)", "Frame (bytes)",
                      f"Throughput, {n_ref} clients (msg/s)", f"p95, {n_ref} clients (ms)"],
                     [proto_row(l, lat, sca, n_ref) for l in protos]), ""]
        md += [f"- {t}" for t in proto_sentences(lat)] + [""]

    others = [l for l in order if l not in storage + proto]
    if others:
        md += ["## 6. Network conditions", "",
               "Same latency test over Wi-Fi from another computer to the server laptop.", "",
               table(["Run", "Avg (ms)", "p95 (ms)", "Max (ms)", "Conditions"],
                     [[l, lat[l]["avg_ms"], lat[l]["p95_ms"], lat[l]["max_ms"], lat[l]["note"]]
                      for l in others])]
        if len(others) >= 2:
            lo = min(others, key=lambda l: f(lat[l]["avg_ms"]) or 1e9)
            hi = max(others, key=lambda l: f(lat[l]["avg_ms"]) or 0)
            md.append(f"\n- Lowest average latency: **{lo}** ({lat[lo]['avg_ms']} ms); "
                      f"highest: **{hi}** ({lat[hi]['avg_ms']} ms).")
        md.append("")

    md += ["## Limits of these measurements", "",
           "- Loopback runs (section 2-4) exclude the network, so they show the cost of the "
           "server and the database only.",
           "- The load generator is one Python process; at high client counts part of the "
           "measured delay can come from the generator itself.",
           "- SQLite accepts one writer at a time, so write throughput has an upper limit.", ""]

    if protos:
        md.insert(len(md) - 1, "- Encryption is done by the benchmark client in Python (same cipher as the "
                               "browser code); a phone browser has a different speed. The key derivation "
                               "from the passphrase (once per login) is not included.")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(md), encoding="utf-8")
    print("\nReport written to", REPORT)



SERVER_PY = ROOT / "server" / "server.py"


def server_counts_protocols():
    """True if server.py already passes a protocol name to the metrics, e.g.
    metrics.message_received(len(raw.data), proto.name)"""
    try:
        text = SERVER_PY.read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(r"metrics\.message_(received|delivered)\([^\n]*(proto|\.name)", text) is not None


def build_readme_section():
    """Write docs/readme_section.md: the README section with real numbers."""
    lat = {r["label"]: r for p in sorted(RESULTS.glob("*_latency.csv")) for r in read(p)}
    sca = {}
    for p in sorted(RESULTS.glob("*_scalability.csv")):
        rows = read(p)
        if rows:
            sca[rows[0]["label"]] = rows
    md = ["## Database, registration, metrics and benchmarks (Jana Mohammed)", "",
          "- **Storage:** SQLite file `server/chat.db` behind `save_pending`, `get_pending` and "
          "`mark_delivered`. A message is never deleted: the recipient's ACK sets `delivered = 1`, "
          "so the table is the full history, readable from any device. The `text` field is stored "
          "exactly as received (encrypted text stays opaque to the server).",
          "- **Reliability:** `msg_id` is the primary key (no duplication, also after a restart). "
          "A message is stored before it is forwarded and stays pending until the recipient's ACK "
          "(no loss).",
          "- **Registration:** the first login with a password creates the account. Passwords are "
          "stored as salted scrypt hashes. A registered name always needs its password; a guest "
          "can still use a free name.",
          "- **Metrics:** `/metrics` (live page) and `/stats` (JSON): connections, messages, "
          "duplicates, errors, bytes, messages per second and processing time"
          + (", and messages and bytes per protocol." if server_counts_protocols() else "."),
          "- **Tests:** `python tests/run_all_tests.py` (fresh database for each test).", ""]

    ref = lat.get("sqlite") or lat.get("in_memory")
    if ref:
        md += [f"**Performance.** Conditions: {ref['machine']}; server and load generator on the "
               "same laptop (loopback, no Wi-Fi); 1 sender and 1 receiver for latency; N clients "
               "sending as fast as possible for throughput. No message was lost in any run." if
               all(int(float(r["lost"] or 0)) == 0 for rows in sca.values() for r in rows)
               else f"**Performance.** Conditions: {ref['machine']}; loopback, no Wi-Fi.", ""]

    if "in_memory" in lat and "sqlite" in lat:
        big = None
        if "in_memory" in sca and "sqlite" in sca:
            both = {int(r["clients"]) for r in sca["in_memory"]} & {int(r["clients"]) for r in sca["sqlite"]}
            big = max(both) if both else None
        m_, s_ = lat["in_memory"], lat["sqlite"]
        rows = [["Latency, avg / p95 (ms)", f"{m_['avg_ms']} / {m_['p95_ms']}",
                 f"{s_['avg_ms']} / {s_['p95_ms']}"]]
        for n in sorted({25, big} - {None}):
            a_, b_ = scal_row(sca, "in_memory", n), scal_row(sca, "sqlite", n)
            if a_ and b_:
                rows.append([f"Throughput, {n} clients (msg/s)", f"{f(a_['throughput_msg_s']):,.0f}",
                             f"{f(b_['throughput_msg_s']):,.0f}"])
        a_, b_ = scal_row(sca, "in_memory", big), scal_row(sca, "sqlite", big)
        if a_ and b_:
            rows.append([f"p95 latency, {big} clients (ms)", a_["p95_ms"], b_["p95_ms"]])
        md += [table(["Persistent database vs in-memory", "In-memory", "SQLite"], rows), ""]

    protos = [l for l in ("json_plain", "json_encrypted", "compact_plain", "compact_encrypted") if l in lat]
    if protos:
        n_ref = pick_clients(sca, protos)
        md += [table(["Protocol / text", "Latency avg (ms)", "p95 (ms)", "Frame (bytes)",
                      f"Throughput, {n_ref} clients (msg/s)"],
                     [[l, lat[l]["avg_ms"], lat[l]["p95_ms"], lat[l].get("frame_bytes") or "-",
                       (lambda r: f"{f(r['throughput_msg_s']):,.0f}" if r else "-")(scal_row(sca, l, n_ref))]
                      for l in protos]), ""]

    others = sorted(l for l in lat if l not in ("in_memory", "sqlite", "json_plain", "json_encrypted",
                                                "compact_plain", "compact_encrypted"))
    if others:
        md += [table(["Wi-Fi run", "Latency avg (ms)", "p95 (ms)", "Conditions"],
                     [[l, lat[l]["avg_ms"], lat[l]["p95_ms"], lat[l]["note"]] for l in others]), ""]

    md += ["Reading the results:"]
    if "in_memory" in lat and "sqlite" in lat:
        d = f(lat["sqlite"]["avg_ms"]) - f(lat["in_memory"]["avg_ms"])
        line = f"- The database adds about {round(d, 2)} ms per message"
        if "sqlite" in sca:
            top = sca["sqlite"][-1]
            line += (f". SQLite throughput levels off near {f(top['throughput_msg_s']):,.0f} msg/s "
                     "because it accepts one writer at a time, far above what a few phones send")
        md.append(line + ". In return, messages survive a restart and the history is kept.")
    md += [f"- {t}" for t in proto_sentences(lat)]
    md += ["- Full tables, conditions and CSV files: `docs/performance_results.md`, "
           "`benchmarks/results/`. Details of the design: `docs/database_design.md`.", ""]
    out = ROOT / "docs" / "readme_section.md"
    out.write_text("\n".join(md), encoding="utf-8")
    print("README section written to", out)


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", help="ws://<server-ip>:8080/ws of an already running server")
    p.add_argument("--label", help="name of this run, e.g. wifi_near (needed with --url)")
    p.add_argument("--note", help="the conditions: network, distance, devices (needed with --url)")
    p.add_argument("--clients", type=int, nargs="+", default=[5, 25, 50, 100])
    p.add_argument("--per-client", type=int, default=20, help="messages per client")
    p.add_argument("--n", type=int, default=200, help="messages in the latency test")
    p.add_argument("--payload", type=int, default=64, help="message text size in bytes")
    p.add_argument("--port", type=int, default=18080, help="port for the automatic local servers")
    p.add_argument("--skip-scalability", action="store_true")
    p.add_argument("--report-only", action="store_true")
    p.add_argument("--protocols", action="store_true",
                   help="measure json/compact x plain/encrypted on a local server")
    p.add_argument("--with-compact", action="store_true",
                   help="with --protocols: also the compact protocol (needs Maha's server support)")
    p.add_argument("--proto", choices=["json", "compact"], default="json",
                   help="with --url: message format of this run")
    p.add_argument("--encrypt", action="store_true",
                   help="with --url: encrypt the text (needs PyNaCl)")
    a = p.parse_args()

    if a.report_only:
        pass
    elif a.protocols:
        protocols_local(a)
    elif a.url:
        if not a.label or not a.note:
            p.error("--url needs --label and --note (write down the conditions)")
        run_suite(a.url, a.label, a.note, a, bench.Codec(a.proto, a.encrypt))
    else:
        compare_local(a)
    build_report()
    build_readme_section()


if __name__ == "__main__":
    main()
