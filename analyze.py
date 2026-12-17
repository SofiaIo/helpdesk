import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    i = (len(values) - 1) * p
    j = int(i)
    return round(values[j] + (values[min(j + 1, len(values) - 1)] - values[j]) * (i - j), 3)

def med(values):
    return percentile(values, 0.5)

def summarize(folder):
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    points = defaultdict(list)
    per_op = defaultdict(lambda: defaultdict(list))
    statuses = defaultdict(Counter)
    for line in (folder / "raw.jsonl").open(encoding="utf-8"):
        item = json.loads(line)
        if item.get("type") != "Point":
            continue
        name = item["metric"]
        d = item["data"]
        if not name.startswith("load_") and name != "dropped_iterations":
            continue
        val = d["value"]
        stamp = ts(d["time"])
        tags = d.get("tags") or {}
        op = tags.get("op", "")
        points[name].append((stamp, val))
        if op:
            per_op[op][name].append(val)
            if name == "load_completed":
                statuses[op][tags.get("http_status", "")] += int(val)
    def values(name):
        return [v for _, v in points[name]]
    starts = points["load_started"]
    completions = points["load_completed"]
    began = min((t for t, _ in starts), default=None)
    until = began + timedelta(seconds=meta["seconds"]) if began else None
    active = sum(v for t, v in completions if began and began <= t < until)
    started = int(sum(v for _, v in starts))
    completed = int(sum(v for _, v in completions))
    dropped = int(sum(values("dropped_iterations")))
    error_count = int(sum(values("load_failed")))
    lat = values("load_duration")
    p95 = percentile(lat, .95)
    error_rate = error_count / completed if completed else None
    passed = p95 is not None and p95 < 500 and error_rate is not None and error_rate < .01
    operations = []
    for op, m in sorted(per_op.items()):
        t = m["load_duration"]
        db = med(m["load_db_ms"])
        server = med(m["load_server_ms"])
        operations.append({
            "op": op, "started": int(sum(m["load_started"])), "completed": int(sum(m["load_completed"])),
            "p50_ms": med(t), "p95_ms": percentile(t, .95), "max_ms": round(max(t), 3) if t else None,
            "errors": int(sum(m["load_failed"])), "expected_409": int(sum(m["load_rejected"])),
            "statuses": dict(statuses[op]), "server_p50_ms": server, "db_p50_ms": db,
            "outside_db_p50_estimate_ms": round(server - db, 3) if server is not None and db is not None else None,
            "db_queries_p50": med(m["load_db_queries"]), "timed_responses": len(m["load_db_ms"]),
        })
    result = {
        **meta,
        "first_request_utc": began.isoformat() if began else None,
        "active_window_end_utc": until.isoformat() if until else None,
        "started": started, "completed": completed, "dropped_iterations": dropped,
        "unfinished": started - completed, "completed_in_active_window": int(active),
        "actual_rps": round(active / meta["seconds"], 3),
        "p50_ms": med(lat), "p95_ms": p95, "max_ms": round(max(lat), 3) if lat else None,
        "error_count": error_count, "error_pct": round(error_rate * 100, 4) if error_rate is not None else None,
        "expected_rejections": int(sum(values("load_rejected"))),
        "threshold_pass": bool(passed),
        "complete_measurement": started > 0 and started == completed and len(lat) == completed and len(values("load_failed")) == completed,
        "operations": operations,
    }
    (folder / "step.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f'{meta["mode"]}: {meta["rate"]} req/s, p50={result["p50_ms"]} ms, p95={p95} ms, '
          f'max={result["max_ms"]} ms, errors={result["error_pct"]}%, dropped={dropped}, '
          f'actual={result["actual_rps"]} req/s, unfinished={result["unfinished"]}, '
          f'threshold={"PASS" if passed else "FAIL"}')
    print("Results:", folder / "step.json")
    return result

def compare(root):
    rows = []
    for p in root.glob("*/step.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        rows.append(r)
    rows.sort(key=lambda r: (r["mode"], r["rate"], r["label"]))
    cols = ["mode", "rate", "label", "p50_ms", "p95_ms", "max_ms", "error_pct", "dropped_iterations",
            "actual_rps", "started", "completed", "unfinished", "threshold_pass", "complete_measurement", "commit"]
    with (root / "steps.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(" | ".join(str(r[k]) for k in cols))

if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "compare":
        compare(folder)
    else:
        summarize(folder)
        compare(folder.parent)
