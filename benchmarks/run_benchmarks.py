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

3) Rebuild only the report from the saved CSV files:
       python benchmarks/run_benchmarks.py --report-only

Results are saved as CSV files in benchmarks/results/ (one per label and
measurement) and can be used directly for charts.
"""
import argparse
import asyncio
import csv
import os
import platform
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
            "avg_ms", "median_ms", "p95_ms", "max_ms", "ack_avg_ms"]
SCA_COLS = ["label", "date", "machine", "note", "clients", "messages", "lost",
            "throughput_msg_s", "avg_ms", "median_ms", "p95_ms", "max_ms"]


# ---------------------------------------------------------------- running
def machine():
    return f"{platform.system()} {platform.release()}, Python {platform.python_version()}"


def save_csv(path, cols, rows):
    RESULTS.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def run_suite(url, label, note, a):
    base = {"label": label, "date": time.strftime("%Y-%m-%d %H:%M"),
            "machine": machine(), "note": note}
    print(f"\n[{label}] latency ({a.n} messages, {a.payload} bytes) ...", flush=True)
    lat = {**base, **asyncio.run(bench.run_latency(url, a.n, a.payload))}
    print("  ", {k: lat.get(k) for k in ("avg_ms", "median_ms", "p95_ms", "max_ms")})
    save_csv(RESULTS / f"{label}_latency.csv", LAT_COLS, [lat])
    if a.skip_scalability:
        return
    rows = []
    for n in a.clients:
        print(f"[{label}] scalability with {n} clients ...", flush=True)
        r = {**base, **asyncio.run(bench.run_scalability(url, n, a.per_client, a.payload))}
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


def build_report():
    lat = {r["label"]: r for p in sorted(RESULTS.glob("*_latency.csv")) for r in read(p)}
    sca = {}
    for p in sorted(RESULTS.glob("*_scalability.csv")):
        rows = read(p)
        if rows:
            sca[rows[0]["label"]] = rows
    if not lat and not sca:
        raise SystemExit("No results yet. Run: python benchmarks/run_benchmarks.py")

    order = [l for l in ("in_memory", "sqlite") if l in lat] + \
            sorted(l for l in lat if l not in ("in_memory", "sqlite"))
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

    others = [l for l in order if l not in ("in_memory", "sqlite")]
    if others:
        md += ["## 5. Network conditions", "",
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

    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(md), encoding="utf-8")
    print("\nReport written to", REPORT)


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
    a = p.parse_args()

    if a.report_only:
        pass
    elif a.url:
        if not a.label or not a.note:
            p.error("--url needs --label and --note (write down the conditions)")
        run_suite(a.url, a.label, a.note, a)
    else:
        compare_local(a)
    build_report()


if __name__ == "__main__":
    main()
