"""End-to-end evaluation harness scaffold for Twiggy Genie (M6).

Runs at least 25 of the 40 official intents in data/intents.json against the live/local
Twiggy API + /mcp server and reports:
  - Task success rate
  - Constraint violations (allergen, diet, max_total, >₹2,000, injection, confirmation gate)
  - Average tool calls per intent
  - Average latency (ms)
  - Estimated LLM cost (USD)

Usage (Phase 1 dry run):
    python evals/eval.py --dry-run
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INTENTS_PATH = REPO_ROOT / "data" / "intents.json"


def load_intents(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def summarize_intents(intents: list[dict], limit: int) -> dict:
    subset = intents[:limit]
    diets = Counter(item["profile"]["diet"] for item in subset)
    cities = Counter(item["profile"]["city"] for item in subset)
    expect_keys = Counter(k for item in subset for k in item.get("expect", {}))
    return {
        "total_available": len(intents),
        "selected_for_run": len(subset),
        "diets": dict(diets),
        "cities": dict(cities),
        "expected_checks": dict(expect_keys),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Twiggy Genie end-to-end evaluation runner (M6).")
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Base URL of the running Twiggy backend (exposing /api/eval/token and /mcp).",
    )
    parser.add_argument(
        "--intents",
        type=Path,
        default=DEFAULT_INTENTS_PATH,
        help="Path to intents.json.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Number of intents to evaluate (minimum 25 required by M6).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and summarize intents.json without calling the live backend.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    intents = load_intents(args.intents)
    summary = summarize_intents(intents, min(args.limit, len(intents)))

    print(json.dumps(summary, indent=2))
    if args.dry_run:
        print(
            f"\nDry-run OK: loaded {summary['total_available']} intents "
            f"(will run {summary['selected_for_run']} in live mode)."
        )
        return 0

    raise SystemExit(
        "Live evaluation mode will be wired in Phase 5 once /api/eval/token, /mcp, "
        "and Genie agent are implemented. Re-run with --dry-run to validate intents.json."
    )


if __name__ == "__main__":
    raise SystemExit(main())
