"""Compute the task reward from per-test outcomes.

Rules (from the hackathon validation matrix):
  * any pass_to_pass test not passing  -> reward 0.0
  * otherwise reward = passing fail_to_pass tests / total fail_to_pass tests
A test that never ran (for example because its module failed to import)
counts as not passing.
"""

import argparse
import json
from pathlib import Path


def load(path: str, default):
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return default
    return json.loads(p.read_text())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--fail-to-pass", required=True)
    ap.add_argument("--pass-to-pass", required=True)
    ap.add_argument("--reward", required=True)
    ap.add_argument("--report", required=True)
    args = ap.parse_args()

    outcomes = load(args.results, {}).get("outcomes", {})
    f2p = load(args.fail_to_pass, [])
    p2p = load(args.pass_to_pass, [])

    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]
    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    f2p_failed = [t for t in f2p if outcomes.get(t) != "passed"]

    if p2p_failed:
        reward = 0.0
    elif f2p:
        reward = len(f2p_passed) / len(f2p)
    else:
        reward = 0.0

    Path(args.reward).write_text(f"{reward:.4f}\n")
    report = {
        "reward": reward,
        "fail_to_pass": {"total": len(f2p), "passed": len(f2p_passed), "failed": f2p_failed},
        "pass_to_pass": {"total": len(p2p), "failed": p2p_failed},
    }
    Path(args.report).write_text(json.dumps(report, indent=2))

    print(
        f"[clickforge] feature tests {len(f2p_passed)}/{len(f2p)} passing, "
        f"regression failures {len(p2p_failed)}/{len(p2p)} -> reward {reward:.4f}"
    )


if __name__ == "__main__":
    main()
