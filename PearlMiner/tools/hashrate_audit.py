#!/usr/bin/env python3
"""Compare local and pool hashrate readings without assuming the gap is lost work."""
import argparse
import json


def analyze(local: float, pool: float, accepted: int, stale: int, rejected: int) -> dict:
    if local <= 0 or pool < 0:
        raise ValueError("local must be > 0 and pool must be >= 0")
    total = accepted + stale + rejected
    return {
        "local_th_s": local,
        "pool_th_s": pool,
        "pool_to_local_percent": round(pool / local * 100, 2),
        "gap_th_s": round(local - pool, 2),
        "shares": {
            "accepted": accepted,
            "stale": stale,
            "rejected": rejected,
            "total": total,
            "accepted_percent": round(accepted / total * 100, 2) if total else None,
            "stale_percent": round(stale / total * 100, 2) if total else None,
            "rejected_percent": round(rejected / total * 100, 2) if total else None,
        },
        "warning": (
            "Do not classify the gap as lost GPU work until local work units, "
            "share difficulty, and pool averaging windows are matched."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=float, required=True, help="local TH/s")
    parser.add_argument("--pool", type=float, required=True, help="pool-estimated TH/s")
    parser.add_argument("--accepted", type=int, default=0)
    parser.add_argument("--stale", type=int, default=0)
    parser.add_argument("--rejected", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(
        analyze(args.local, args.pool, args.accepted, args.stale, args.rejected),
        ensure_ascii=False, indent=2
    ))


if __name__ == "__main__":
    main()
