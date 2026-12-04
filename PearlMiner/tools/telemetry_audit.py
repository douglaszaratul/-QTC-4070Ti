#!/usr/bin/env python3
"""Audit PearlMiner JSONL telemetry without inventing pool difficulty conversions."""
import argparse
import json
from collections import Counter
from pathlib import Path


def audit(path: Path) -> dict:
    events = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at line {line_no}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"line {line_no} must be a JSON object")
            events.append(item)

    share_results = Counter()
    diff_by_result = Counter()
    for item in events:
        if item.get("event") == "share_result":
            result = str(item.get("result", "unknown")).lower()
            share_results[result] += 1
            difficulty = item.get("share_difficulty")
            if isinstance(difficulty, (int, float)) and difficulty >= 0:
                diff_by_result[result] += difficulty

    samples = [x for x in events if x.get("event") == "sample"]
    last = samples[-1] if samples else {}
    return {
        "events": len(events),
        "samples": len(samples),
        "share_results": dict(share_results),
        "share_difficulty_sum_raw": dict(diff_by_result),
        "latest_sample": {
            key: last.get(key)
            for key in (
                "ts", "device", "cert_version", "local_rate_th_s",
                "pool_rate_th_s", "pool_window_s", "gpu_power_w", "gpu_temp_c"
            )
            if key in last
        },
        "warning": (
            "Difficulty sums are raw pool-reported units. No TH/s conversion is made "
            "without the pool's exact difficulty convention."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.jsonl), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
