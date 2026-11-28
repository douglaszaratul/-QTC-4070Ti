#!/usr/bin/env python3
"""Local TCP relay that records Stratum JSON-line shapes while redacting credentials/proofs."""
from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SECRET_KEYS = {
    "wallet", "account", "username", "user", "login", "worker", "password", "pass",
    "plain_proof", "plain_proof_zst", "proof", "proof_data", "proof_blob", "proof_bytes", "payload", "signature",
}
SAFE_SCALARS = {
    "job_id", "algo", "algorithm", "difficulty", "share_difficulty", "target",
    "cert_version", "certificate_version", "height", "nonce", "version",
    "proof_encoding", "proof_compression", "encoding", "submit_mode", "method", "jsonrpc",
}


def describe_value(key: str, value: Any, depth: int = 0) -> Any:
    normalized = key.lower()
    if normalized in SECRET_KEYS or "proof" in normalized:
        if isinstance(value, (str, bytes, bytearray)):
            return {"redacted": True, "type": type(value).__name__, "length": len(value)}
        return {"redacted": True, "type": type(value).__name__}
    if isinstance(value, dict):
        if depth >= 4:
            return {"type": "object", "keys": sorted(str(k) for k in value.keys())}
        return {"type": "object", "fields": {
            str(k): describe_value(str(k), v, depth + 1)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }}
    if isinstance(value, list):
        return {"type": "array", "length": len(value),
                "items": [describe_value(str(i), item, depth + 1) for i, item in enumerate(value[:8])],
                "truncated": len(value) > 8}
    if value is None or isinstance(value, (bool, int, float)):
        return value if normalized in SAFE_SCALARS or normalized in {"id", "result", "code"} else {
            "type": type(value).__name__
        }
    if isinstance(value, str):
        if normalized in SAFE_SCALARS and len(value) <= 160:
            return value
        return {"type": "string", "length": len(value)}
    return {"type": type(value).__name__}


def summarize_message(raw: bytes) -> dict[str, Any]:
    try:
        message = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"kind": "non_json", "bytes": len(raw)}
    if not isinstance(message, dict):
        return {"kind": "json_non_object", "json_type": type(message).__name__, "bytes": len(raw)}

    summary: dict[str, Any] = {"kind": "json_rpc", "bytes": len(raw)}
    for key in ("id", "method", "jsonrpc"):
        if key in message:
            summary[key] = describe_value(key, message[key])

    if "params" in message:
        params = message["params"]
        if isinstance(params, dict):
            summary["params"] = {
                "type": "object",
                "fields": {str(k): describe_value(str(k), v) for k, v in sorted(params.items())},
            }
        elif isinstance(params, list):
            summary["params"] = {
                "type": "array",
                "length": len(params),
                "item_types": [type(v).__name__ for v in params],
            }
        else:
            summary["params"] = describe_value("params", params)

    if "result" in message:
        result = message["result"]
        summary["result"] = describe_value("result", result)
        if isinstance(result, dict):
            summary["result_fields"] = sorted(str(k) for k in result.keys())
    if "error" in message:
        error = message["error"]
        if isinstance(error, dict):
            summary["error"] = {
                "code": error.get("code"),
                "message_length": len(str(error.get("message", error.get("msg", "")))),
            }
        else:
            summary["error"] = describe_value("error", error)
    return summary


class CaptureRelay:
    def __init__(self, host: str, port: int, log_path: Path):
        self.host = host
        self.port = port
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.sequence = 0
        self.log_file = self.log_path.open("a", encoding="utf-8")

    def record(self, connection_id: int, direction: str, raw: bytes) -> None:
        self.sequence += 1
        event = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "connection": connection_id,
            "seq": self.sequence,
            "direction": direction,
            **summarize_message(raw.rstrip(b"\r\n")),
        }
        self.log_file.write(json.dumps(event, ensure_ascii=False) + "\n")
        self.log_file.flush()
        method = event.get("method", event.get("kind", "message"))
        print(f"[{connection_id}:{self.sequence}] {direction} {method} ({event['bytes']} bytes)")

    async def handle(self, client_reader: asyncio.StreamReader,
                     client_writer: asyncio.StreamWriter, connection_id: int) -> None:
        peer = client_writer.get_extra_info("peername")
        print(f"[{connection_id}] client connected: {peer}")
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(self.host, self.port)

            async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                           direction: str) -> None:
                while True:
                    line = await reader.readline()
                    if not line:
                        break
                    self.record(connection_id, direction, line)
                    writer.write(line)
                    await writer.drain()
                try:
                    writer.write_eof()
                except (AttributeError, OSError, RuntimeError):
                    pass

            tasks = [
                asyncio.create_task(pump(client_reader, upstream_writer, "client_to_pool")),
                asyncio.create_task(pump(upstream_reader, client_writer, "pool_to_client")),
            ]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*done, *pending, return_exceptions=True)
            upstream_writer.close()
            await upstream_writer.wait_closed()
        except (OSError, asyncio.TimeoutError) as exc:
            print(f"[{connection_id}] relay error: {exc}")
        finally:
            client_writer.close()
            try:
                await client_writer.wait_closed()
            except OSError:
                pass
            print(f"[{connection_id}] connection closed")

    async def serve(self, listen_host: str, listen_port: int) -> None:
        next_id = 0

        async def accepted(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            nonlocal next_id
            next_id += 1
            await self.handle(reader, writer, next_id)

        server = await asyncio.start_server(accepted, listen_host, listen_port, limit=1 << 20)
        sockets = ", ".join(str(sock.getsockname()) for sock in (server.sockets or []))
        print(f"Capture relay listening on {sockets}")
        print(f"Forwarding to {self.host}:{self.port}")
        print(f"Redacted log: {self.log_path}")
        print("Point the miner at stratum+tcp://127.0.0.1:15500. Ctrl+C to stop.")
        async with server:
            await server.serve_forever()

    def close(self) -> None:
        self.log_file.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream-host", default="pearl.f2pool.com")
    parser.add_argument("--upstream-port", type=int, default=5500)
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=15500)
    parser.add_argument("--log", type=Path, default=Path("f2pool-stratum-redacted.jsonl"))
    args = parser.parse_args()
    if not (1 <= args.upstream_port <= 65535 and 1 <= args.listen_port <= 65535):
        parser.error("ports must be between 1 and 65535")
    if args.listen_host not in {"127.0.0.1", "::1", "localhost"}:
        parser.error("for safety, the capture relay may listen only on loopback")
    relay = CaptureRelay(args.upstream_host, args.upstream_port, args.log)
    try:
        asyncio.run(relay.serve(args.listen_host, args.listen_port))
    except KeyboardInterrupt:
        print("\nCapture stopped.")
    finally:
        relay.close()


if __name__ == "__main__":
    main()
