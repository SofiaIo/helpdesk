"""Замер времени ответа операций программного интерфейса.

Запуск: python -m bench.measure --label small
        python -m bench.measure --label work

Для каждой операции выполняется прогрев (в расчёт не входит), затем серия повторов.
По каждому повтору фиксируется время ответа на стороне клиента, а из заголовков
ответа Server-Timing и X-DB-Queries - время запросов к базе данных и их число.
"""

import argparse
import csv
import json
import platform
import statistics
import time
from datetime import datetime
from pathlib import Path

import httpx

RESULTS = Path(__file__).resolve().parent.parent / "results"
ACCOUNT = ("demo", "demo")


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    low = int(k)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (k - low)


def parse_timing(response: httpx.Response) -> tuple[float, float, int]:
    parts = dict(
        item.strip().split(";dur=") for item in response.headers.get("Server-Timing", "").split(",") if ";dur=" in item
    )
    return float(parts.get("total", 0)), float(parts.get("db", 0)), int(response.headers.get("X-DB-Queries", 0))


def timed(client: httpx.Client, method: str, url: str, expected: int, **kwargs) -> dict:
    started = time.perf_counter()
    response = client.request(method, url, **kwargs)
    elapsed = (time.perf_counter() - started) * 1000
    if response.status_code != expected:
        raise RuntimeError(f"{method} {url}: ожидался код {expected}, получен {response.status_code}: {response.text[:200]}")
    server_ms, db_ms, queries = parse_timing(response)
    return {"ms": elapsed, "server_ms": server_ms, "db_ms": db_ms, "queries": queries, "response": response}


def login(base_url: str) -> httpx.Client:
    client = httpx.Client(base_url=base_url, timeout=120)
    response = client.post("/api/login", json={"login": ACCOUNT[0], "password": ACCOUNT[1]})
    response.raise_for_status()
    return client


class Runner:
    def __init__(self, base_url: str, warmup: int, repeats: int):
        self.base_url = base_url
        self.warmup = warmup
        self.repeats = repeats
        self.samples: dict[str, list[dict]] = {}

    def run(self, name: str, action) -> list:
        """action(i) выполняет одно обращение и возвращает результат timed()."""
        outputs = []
        for i in range(self.warmup):
            outputs.append(action(i)["response"])
        series = []
        for i in range(self.warmup, self.warmup + self.repeats):
            result = action(i)
            outputs.append(result.pop("response"))
            series.append(result)
        self.samples[name] = series
        print(f"  {name}: медиана {statistics.median(s['ms'] for s in series):.1f} мс")
        return outputs


def measure(base_url: str, warmup: int, repeats: int, ticket_id: int) -> Runner:
    runner = Runner(base_url, warmup, repeats)
    client = login(base_url)

    runner.run("GET /api/me", lambda i: timed(client, "GET", "/api/me", 200))
    runner.run("GET /api/categories", lambda i: timed(client, "GET", "/api/categories", 200))
    runner.run("GET /api/tickets (стр. 1)", lambda i: timed(client, "GET", "/api/tickets?page=1&size=20", 200))
    runner.run(
        "GET /api/tickets (фильтр)",
        lambda i: timed(client, "GET", "/api/tickets?page=1&size=20&status=in_progress&category_id=2", 200),
    )
    runner.run(f"GET /api/tickets/{{id}}", lambda i: timed(client, "GET", f"/api/tickets/{ticket_id}", 200))
    runner.run("GET /api/summary", lambda i: timed(client, "GET", "/api/summary", 200))

    created = runner.run(
        "POST /api/tickets",
        lambda i: timed(
            client, "POST", "/api/tickets", 201,
            json={"title": f"Замер {i + 1}", "body": "Заявка создана при замере", "category_id": 1},
        ),
    )
    new_ids = [r.json()["id"] for r in created]
    runner.run(
        "PATCH /api/tickets/{id}/status",
        lambda i: timed(client, "PATCH", f"/api/tickets/{new_ids[i]}/status", 200, json={"status": "in_progress"}),
    )
    runner.run(
        "POST /api/tickets/{id}/comments",
        lambda i: timed(client, "POST", f"/api/tickets/{new_ids[i]}/comments", 201, json={"body": "Комментарий замера"}),
    )

    def login_once(i):
        fresh = httpx.Client(base_url=base_url, timeout=120)
        try:
            return timed(fresh, "POST", "/api/login", 200, json={"login": ACCOUNT[0], "password": ACCOUNT[1]})
        finally:
            fresh.close()

    runner.run("POST /api/login", login_once)

    def logout_once(i):
        fresh = login(base_url)
        try:
            return timed(fresh, "POST", "/api/logout", 204)
        finally:
            fresh.close()

    runner.run("POST /api/logout", logout_once)
    client.close()
    return runner


def summarize(runner: Runner) -> list[dict]:
    rows = []
    for name, series in runner.samples.items():
        ms = [s["ms"] for s in series]
        rows.append(
            {
                "operation": name,
                "p50": round(statistics.median(ms), 2),
                "p95": round(percentile(ms, 95), 2),
                "max": round(max(ms), 2),
                "mean": round(statistics.mean(ms), 2),
                "server_p50": round(statistics.median(s["server_ms"] for s in series), 2),
                "db_p50": round(statistics.median(s["db_ms"] for s in series), 2),
                "queries": statistics.median(s["queries"] for s in series),
            }
        )
    return rows


def print_table(rows: list[dict]) -> None:
    header = f"{'Операция':<34}{'p50':>10}{'p95':>10}{'max':>10}{'в БД':>10}{'в коде':>10}{'запросов':>10}"
    print(header)
    print("-" * len(header))
    for r in rows:
        code = r["p50"] - r["db_p50"]
        print(
            f"{r['operation']:<34}{r['p50']:>10.1f}{r['p95']:>10.1f}{r['max']:>10.1f}"
            f"{r['db_p50']:>10.1f}{code:>10.1f}{r['queries']:>10g}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Замер времени ответа операций")
    parser.add_argument("--label", required=True, help="метка серии, например small или work")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--ticket-id", type=int, default=150, help="заявка для замера карточки")
    args = parser.parse_args()

    print(f"Серия {args.label}: прогрев {args.warmup}, повторов {args.repeats}, учётная запись {ACCOUNT[0]}")
    runner = measure(args.base_url, args.warmup, args.repeats, args.ticket_id)
    rows = summarize(runner)

    RESULTS.mkdir(exist_ok=True)
    meta = {
        "label": args.label,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": args.base_url,
        "account": ACCOUNT[0],
        "warmup": args.warmup,
        "repeats": args.repeats,
        "ticket_id": args.ticket_id,
        "python": platform.python_version(),
        "rows_added": {
            "tickets": args.warmup + args.repeats,
            "comments": args.warmup + args.repeats,
        },
    }
    (RESULTS / f"{args.label}.json").write_text(
        json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with open(RESULTS / f"{args.label}_raw.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["operation", "repeat", "ms", "server_ms", "db_ms", "queries"])
        for name, series in runner.samples.items():
            for i, s in enumerate(series, 1):
                writer.writerow([name, i, f"{s['ms']:.3f}", f"{s['server_ms']:.3f}", f"{s['db_ms']:.3f}", s["queries"]])

    print()
    print_table(rows)
    print(f"\nРезультаты сохранены: results/{args.label}.json, results/{args.label}_raw.csv")


if __name__ == "__main__":
    main()
