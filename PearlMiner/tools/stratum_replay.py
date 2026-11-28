#!/usr/bin/env python3
"""Summarize redacted Stratum relay logs and correlate request acknowledgements."""
import argparse
import json
from collections import Counter
from pathlib import Path


def analyze(path: Path) -> dict:
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at line {line_no}: {exc}") from exc
            if not isinstance(event, dict):
                raise ValueError(f"line {line_no} must be a JSON object")
            events.append(event)

    method_counts = Counter()
    direction_counts = Counter()
    request_ids = {}
    responses = {}
    errors = Counter()
    job_shapes = []
    share_requests = 0
    share_accepted = 0
    share_rejected = 0
    authorize_requests = 0
    authorize_accepted = 0
    authorize_rejected = 0

    for event in events:
        direction = event.get("direction", "unknown")
        method = event.get("method")
        direction_counts[direction] += 1
        if isinstance(method, str):
            method_counts[(direction, method)] += 1
        connection = event.get("connection")
        request_id = event.get("id")
        key = (connection, str(request_id)) if request_id is not None else None

        if direction == "client_to_pool" and key:
            request_ids[key] = method
            if method == "mining.submit":
                share_requests += 1
            if method == "mining.authorize":
                authorize_requests += 1

        if direction == "pool_to_client" and key and key in request_ids:
            original_method = request_ids[key]
            accepted = event.get("result") is True and "error" not in event
            rejected = "error" in event and event.get("error") is not None
            responses[key] = {"method": original_method, "accepted": accepted, "rejected": rejected}
            if original_method == "mining.submit":
                if accepted:
                    share_accepted += 1
                elif rejected:
                    share_rejected += 1
            elif original_method == "mining.authorize":
                if accepted:
                    authorize_accepted += 1
                elif rejected:
                    authorize_rejected += 1

        if isinstance(event.get("error"), dict):
            errors[str(event["error"].get("code", "unknown"))] += 1

        if method == "mining.notify":
            params = event.get("params", {})
            job_shapes.append({
                "connection": connection,
                "params_type": params.get("type") if isinstance(params, dict) else None,
                "fields": sorted(params.get("fields", {}).keys())
                    if isinstance(params, dict) and isinstance(params.get("fields"), dict) else [],
                "array_length": params.get("length") if isinstance(params, dict) else None,
            })

    return {
        "events": len(events),
        "direction_counts": dict(direction_counts),
        "method_counts": {f"{direction}:{method}": count
                          for (direction, method), count in sorted(method_counts.items())},
        "authorize": {
            "requests": authorize_requests,
            "accepted_acks": authorize_accepted,
            "rejected_acks": authorize_rejected,
        },
        "shares": {
            "submit_requests": share_requests,
            "accepted_acks": share_accepted,
            "rejected_acks": share_rejected,
        },
        "notify_shapes": job_shapes,
        "pool_error_codes": dict(errors),
        "unanswered_requests": [
            {"connection": connection, "id": request_id, "method": method}
            for (connection, request_id), method in request_ids.items()
            if (connection, request_id) not in responses
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.capture), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
