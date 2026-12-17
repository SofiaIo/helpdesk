"""Сопоставление двух серий замеров: python -m bench.compare small work"""

import argparse
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "results"


def load(label: str) -> dict:
    data = json.loads((RESULTS / f"{label}.json").read_text(encoding="utf-8"))
    return {row["operation"]: row for row in data["rows"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?", default="small")
    parser.add_argument("target", nargs="?", default="work")
    args = parser.parse_args()
    base, target = load(args.base), load(args.target)

    print("Время ответа, мс")
    header = f"{'Операция':<34}{'p50 мал.':>10}{'p95 мал.':>10}{'p50 раб.':>10}{'p95 раб.':>10}{'max раб.':>10}{'рост p50':>10}"
    print(header)
    print("-" * len(header))
    for name, b in base.items():
        t = target[name]
        growth = t["p50"] / b["p50"] if b["p50"] else float("nan")
        print(f"{name:<34}{b['p50']:>10.1f}{b['p95']:>10.1f}{t['p50']:>10.1f}{t['p95']:>10.1f}{t['max']:>10.1f}{growth:>9.1f}x")

    print()
    print(f"Разложение времени на рабочем объёме ({args.target}), медианы, мс")
    header = f"{'Операция':<34}{'ответ':>10}{'в БД':>10}{'в коде':>10}{'доля БД':>10}{'запросов':>10}"
    print(header)
    print("-" * len(header))
    for name, t in target.items():
        code = t["p50"] - t["db_p50"]
        share = t["db_p50"] / t["p50"] * 100 if t["p50"] else 0
        print(f"{name:<34}{t['p50']:>10.1f}{t['db_p50']:>10.1f}{code:>10.1f}{share:>9.0f}%{t['queries']:>10g}")


if __name__ == "__main__":
    main()
