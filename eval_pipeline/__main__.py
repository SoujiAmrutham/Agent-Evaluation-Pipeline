from __future__ import annotations

import argparse
import json

from .runner import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the agent evaluation pipeline.")
    parser.add_argument("--judge", choices=("auto", "local", "llm"), default="auto")
    args = parser.parse_args()
    results = run_evaluation(args.judge)
    print(json.dumps(results["summary"], indent=2))
    if results["summary"]["release_gate"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
