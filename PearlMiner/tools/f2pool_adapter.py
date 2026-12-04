#!/usr/bin/env python3
"""Loopback-only F2Pool PearlHash v2 adapter for the Mo-Miner PearlHash engine.

The adapter translates Mo-Miner's PearlHash subscribe/authorize/submit dialect to
F2Pool's named-parameter authorize/notify/submit dialect. It never logs credentials
or proof contents. All upstream traffic is routed through the configured SOCKS5 proxy.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_LINE_BYTES = 8 * 1024 * 1024
GZIP_MAGIC = b"\x1f\x8b"


@dataclass(frozen=True)
class AdapterConfig:
    listen_host: str = "127.0.0.1"
    listen_port: int = 15501
    upstream_host: str = "pearl.f2pool.com"
    upstream_port: int = 5500
    socks5_host: str = "127.0.0.1"
    socks5_port: int = 17906
    agent: str = "PearlMiner/0.1.0"
    devices: tuple[int, ...] = (0,)
    encodings: tuple[str, ...] = ("plain", "gzip")
    device_type: str = "gpu"
    proof_encoding: str = "auto"
    target_format: str = "jackpot"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AdapterConfig":
        defaults = cls()
        values = {
            "listen_host": raw.get("listen_host", defaults.listen_host),
            "listen_port": raw.get("listen_port", defaults.listen_port),
            "upstream_host": raw.get("upstream_host", defaults.upstream_host),
            "upstream_port": raw.get("upstream_port", defaults.upstream_port),
            "socks5_host": raw.get("socks5_host", defaults.socks5_host),
            "socks5_port": raw.get("socks5_port", defaults.socks5_port),
            "agent": raw.get("agent", defaults.agent),
            "devices": tuple(raw.get("devices", defaults.devices)),
            "encodings": tuple(raw.get("encodings", defaults.encodings)),
            "device_type": raw.get("device_type", defaults.device_type),
            "proof_encoding": raw.get("proof_encoding", defaults.proof_encoding),
            "target_format": raw.get("target_format", defaults.target_format),
        }
        config = cls(**values)
        config.validate()
        return config

    def validate(self) -> None:
        if self.listen_host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("The adapter may listen only on loopback.")
        for name, value in (
            ("listen_port", self.listen_port),
            ("upstream_port", self.upstream_port),
            ("socks5_port", self.socks5_port),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65535:
                raise ValueError(f"{name} must be an integer from 1 to 65535.")
        if not self.upstream_host or not self.socks5_host:
            raise ValueError("Upstream and SOCKS5 hosts are required.")
        if not isinstance(self.agent, str) or not self.agent or len(self.agent) > 128:
            raise ValueError("agent must be a non-empty string of at most 128 characters.")
        if not self.devices or any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in self.devices):
            raise ValueError("devices must be a non-empty list of non-negative integer device IDs.")
        if not self.encodings or any(x not in {"plain", "gzip"} for x in self.encodings):
            raise ValueError("encodings may contain only plain and gzip.")
        if self.device_type != "gpu":
            raise ValueError("The current PearlMiner adapter supports GPU devices only.")
        if self.proof_encoding not in {"auto", "gzip", "plain"}:
            raise ValueError("proof_encoding must be auto, gzip, or plain.")
        if self.target_format not in {"base", "jackpot"}:
            raise ValueError("target_format must be base or jackpot.")


@dataclass
class ConnectionState:
    local_authorize_id: int | str | None = None
    authorize_sent: bool = False
    authorize_acked: bool = False
    proof_encoding: str = "plain"
    pending_jobs: list[dict[str, Any]] = field(default_factory=list)
    pending_submits: dict[int, tuple[int | str | None, float]] = field(default_factory=dict)
    next_submit_id: int = 100
    accepted: int = 0
    rejected: int = 0


def build_f2pool_authorize(
    local_params: dict[str, Any], config: AdapterConfig, request_id: int = 1
) -> dict[str, Any]:
    wallet = local_params.get("wallet")
    worker = local_params.get("worker", "default")
    password = local_params.get("pass", "x")
    if not isinstance(wallet, str) or not wallet or len(wallet) > 128:
        raise ValueError("PearlHash authorize requires a wallet/account string.")
    if not isinstance(worker, str) or not worker or len(worker) > 128:
        raise ValueError("PearlHash authorize requires a worker string.")
    if not isinstance(password, str) or len(password) > 128:
        raise ValueError("PearlHash pass must be a string of at most 128 characters.")
    return {
        "id": request_id,
        "method": "mining.authorize",
        "params": {
            "wallet": wallet,
            "worker": worker,
            "pass": password,
            "agent": config.agent,
            "devices": list(config.devices),
            "encoding": list(config.encodings),
            "type": config.device_type,
        },
    }


def negotiated_proof_encoding(auth_ack: dict[str, Any], config: AdapterConfig) -> str:
    if config.proof_encoding != "auto":
        return config.proof_encoding
    # F2Pool's current PearlHash authorize acknowledgement identifies the v2
    # dialect as type="v2". ForgeMiner's corresponding status is "gzip".
    return "gzip" if auth_ack.get("type") == "v2" else "plain"


def decorate_notify(
    message: dict[str, Any], proof_encoding: str
) -> dict[str, Any]:
    result = dict(message)
    params = result.get("params")
    if not isinstance(params, dict):
        raise ValueError("PearlHash mining.notify params must be an object.")
    params = dict(params)
    if "proof_encodings" not in params:
        params["proof_encodings"] = ["gzip"] if proof_encoding == "gzip" else ["none"]
    result["params"] = params
    return result


def build_f2pool_submit(
    local_params: dict[str, Any], proof_encoding: str
) -> dict[str, Any]:
    job_id = local_params.get("job_id")
    proof = local_params.get("plain_proof")
    if not isinstance(job_id, (str, int)) or isinstance(job_id, bool):
        raise ValueError("PearlHash submit requires a job_id.")
    if not isinstance(proof, str) or not proof or len(proof) > 7_000_000:
        raise ValueError("PearlHash submit requires a bounded base64 plain_proof.")
    try:
        decoded = base64.b64decode(proof, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("PearlHash plain_proof is not valid base64.") from exc
    if proof_encoding == "gzip" and not decoded.startswith(GZIP_MAGIC):
        raise ValueError("F2Pool v2 requires a gzip-compressed PlainProof.")
    if proof_encoding == "plain" and decoded.startswith(GZIP_MAGIC):
        raise ValueError("F2Pool plain encoding cannot carry a gzip-compressed PlainProof.")
    # F2Pool accepts only job_id + plain_proof. Mo-Miner's jackpot,
    # adjustment_factor and proof_encoding are internal/other-pool metadata.
    return {"job_id": str(job_id), "plain_proof": proof}


def response_for_local(request_id: int | str | None, result: Any = True,
                       error: Any = None) -> dict[str, Any]:
    return {"id": request_id, "result": result, "error": error}


async def socks5_connect(
    host: str, port: int, proxy_host: str, proxy_port: int
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(proxy_host, proxy_port, limit=MAX_LINE_BYTES), timeout=10
    )
    try:
        writer.write(b"\x05\x01\x00")
        await writer.drain()
        version, method = await asyncio.wait_for(reader.readexactly(2), timeout=10)
        if version != 5 or method != 0:
            raise OSError(f"SOCKS5 no-auth negotiation failed: version={version}, method={method}")
        host_bytes = host.encode("idna")
        if len(host_bytes) > 255:
            raise ValueError("Upstream hostname is too long for SOCKS5.")
        writer.write(b"\x05\x01\x00\x03" + bytes([len(host_bytes)]) +
                     host_bytes + port.to_bytes(2, "big"))
        await writer.drain()
        version, reply, _reserved, atyp = await asyncio.wait_for(
            reader.readexactly(4), timeout=20
        )
        if version != 5 or reply != 0:
            raise OSError(f"SOCKS5 CONNECT failed: version={version}, reply={reply}")
        if atyp == 1:
            await reader.readexactly(4)
        elif atyp == 3:
            length = (await reader.readexactly(1))[0]
            await reader.readexactly(length)
        elif atyp == 4:
            await reader.readexactly(16)
        else:
            raise OSError(f"SOCKS5 returned unknown address type {atyp}.")
        await reader.readexactly(2)
        return reader, writer
    except Exception:
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        raise


class F2PoolAdapter:
    def __init__(self, config: AdapterConfig, log_path: Path):
        self.config = config
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log = logging.getLogger("pearlminer.f2pool")
        self.log.setLevel(logging.INFO)
        self.log.handlers.clear()
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.log.addHandler(file_handler)
        self.log.addHandler(console_handler)
        self.active = False

    @staticmethod
    async def send_json(writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
        writer.write(json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")
        await writer.drain()

    async def handle_client(
        self, local_reader: asyncio.StreamReader, local_writer: asyncio.StreamWriter
    ) -> None:
        if self.active:
            self.log.warning("Rejected an extra local miner connection; only one GPU worker is supported.")
            local_writer.close()
            await local_writer.wait_closed()
            return
        self.active = True
        peer = local_writer.get_extra_info("peername")
        state = ConnectionState()
        upstream_writer: asyncio.StreamWriter | None = None
        self.log.info("Local miner connected from %s", peer)
        try:
            upstream_reader, upstream_writer = await socks5_connect(
                self.config.upstream_host, self.config.upstream_port,
                self.config.socks5_host, self.config.socks5_port,
            )
            self.log.info(
                "Connected to F2Pool through SOCKS5 %s:%d",
                self.config.socks5_host, self.config.socks5_port,
            )
            client_task = asyncio.create_task(
                self.client_to_pool(local_reader, local_writer, upstream_writer, state)
            )
            pool_task = asyncio.create_task(
                self.pool_to_client(upstream_reader, local_writer, state)
            )
            done, pending = await asyncio.wait(
                {client_task, pool_task}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            results = await asyncio.gather(*done, *pending, return_exceptions=True)
            for result in results:
                if isinstance(result, Exception) and not isinstance(result, asyncio.CancelledError):
                    raise result
        except (OSError, asyncio.TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.log.error("Connection ended: %s", exc)
        finally:
            if upstream_writer is not None:
                upstream_writer.close()
                try:
                    await upstream_writer.wait_closed()
                except OSError:
                    pass
            local_writer.close()
            try:
                await local_writer.wait_closed()
            except OSError:
                pass
            self.log.info(
                "Worker disconnected; accepted=%d rejected=%d",
                state.accepted, state.rejected,
            )
            self.active = False

    async def client_to_pool(
        self, reader: asyncio.StreamReader, local_writer: asyncio.StreamWriter,
        upstream_writer: asyncio.StreamWriter, state: ConnectionState,
    ) -> None:
        while True:
            line = await reader.readline()
            if not line:
                return
            if len(line) > MAX_LINE_BYTES:
                raise ValueError("Local Stratum line exceeds the configured safety limit.")
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("Local Stratum message must be a JSON object.")
            method = message.get("method")
            request_id = message.get("id")
            params = message.get("params", {})
            if method == "mining.subscribe":
                # Mo-Miner sends subscribe + authorize back-to-back. F2Pool does not
                # implement subscribe, so acknowledge this locally and do not forward it.
                await self.send_json(local_writer, response_for_local(request_id))
                continue
            if method == "mining.authorize":
                if state.authorize_sent:
                    raise ValueError("Duplicate local authorize request.")
                if not isinstance(params, dict):
                    raise ValueError("Local authorize params must be an object.")
                upstream_message = build_f2pool_authorize(params, self.config, request_id=1)
                state.local_authorize_id = request_id
                state.authorize_sent = True
                await self.send_json(upstream_writer, upstream_message)
                self.log.info(
                    "Sent F2Pool authorize for PearlMiner; advertised encodings=%s",
                    ",".join(self.config.encodings),
                )
                continue
            if method == "mining.submit":
                if not state.authorize_acked:
                    await self.send_json(
                        local_writer,
                        response_for_local(
                            request_id, None, {"code": 27, "msg": "not authorized"}
                        ),
                    )
                    continue
                if not isinstance(params, dict):
                    raise ValueError("Local submit params must be an object.")
                pool_params = build_f2pool_submit(params, state.proof_encoding)
                upstream_id = state.next_submit_id
                state.next_submit_id += 1
                state.pending_submits[upstream_id] = (request_id, time.monotonic())
                await self.send_json(
                    upstream_writer,
                    {"id": upstream_id, "method": "mining.submit", "params": pool_params},
                )
                continue
            if method in {"mining.ping", "mining.keepalive"}:
                await self.send_json(local_writer, response_for_local(request_id))
                continue
            await self.send_json(
                local_writer,
                response_for_local(
                    request_id, None, {"code": 20, "msg": "method not supported by F2Pool adapter"}
                ),
            )

    async def pool_to_client(
        self, reader: asyncio.StreamReader, local_writer: asyncio.StreamWriter,
        state: ConnectionState,
    ) -> None:
        while True:
            line = await reader.readline()
            if not line:
                return
            if len(line) > MAX_LINE_BYTES:
                raise ValueError("F2Pool Stratum line exceeds the configured safety limit.")
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("F2Pool Stratum message must be a JSON object.")
            method = message.get("method")
            message_id = message.get("id")

            if method == "mining.notify":
                if not state.authorize_acked:
                    state.pending_jobs.append(message)
                    continue
                await self.send_json(
                    local_writer, decorate_notify(message, state.proof_encoding)
                )
                params = message.get("params", {})
                if isinstance(params, dict):
                    self.log.info(
                        "Job received: height=%s job_id=%s target_chars=%s cert_version=%s",
                        params.get("height", "?"), params.get("job_id", "?"),
                        len(params.get("target", "")) if isinstance(params.get("target"), str) else "?",
                        params.get("cert_version", "?"),
                    )
                continue

            if message_id == 1 and state.authorize_sent and not state.authorize_acked:
                error = message.get("error")
                accepted = error is None and message.get("result") is True
                if not accepted:
                    await self.send_json(
                        local_writer,
                        response_for_local(state.local_authorize_id, None, error or {
                            "code": 27, "msg": "F2Pool authorization failed"
                        }),
                    )
                    self.log.error("F2Pool rejected authorization.")
                    raise OSError("F2Pool authorization failed.")
                state.proof_encoding = negotiated_proof_encoding(message, self.config)
                state.authorize_acked = True
                self.log.info(
                    "F2Pool authorization accepted; ack_type=%s proof_encoding=%s",
                    message.get("type", "unspecified"), state.proof_encoding,
                )
                # Some Pearl pools push the first job before the authorize ack.
                # Flush those jobs before acknowledging Mo-Miner, preserving the
                # original server order while adding the negotiated proof codec.
                for job in state.pending_jobs:
                    await self.send_json(
                        local_writer, decorate_notify(job, state.proof_encoding)
                    )
                state.pending_jobs.clear()
                await self.send_json(
                    local_writer, response_for_local(state.local_authorize_id)
                )
                continue

            if isinstance(message_id, int) and message_id in state.pending_submits:
                local_id, started = state.pending_submits.pop(message_id)
                elapsed_ms = (time.monotonic() - started) * 1000
                accepted = message.get("error") is None and message.get("result") is True
                if accepted:
                    state.accepted += 1
                    self.log.info("Share accepted; ack=%.1f ms accepted=%d", elapsed_ms, state.accepted)
                else:
                    state.rejected += 1
                    error = message.get("error")
                    code = error.get("code") if isinstance(error, dict) else "unknown"
                    self.log.warning(
                        "Share rejected; code=%s ack=%.1f ms rejected=%d",
                        code, elapsed_ms, state.rejected,
                    )
                response = dict(message)
                response["id"] = local_id
                await self.send_json(local_writer, response)
                continue

            # Forward any other pool notifications without exposing raw proof data.
            await self.send_json(local_writer, message)

    async def serve(self) -> None:
        server = await asyncio.start_server(
            self.handle_client, self.config.listen_host, self.config.listen_port,
            limit=MAX_LINE_BYTES,
        )
        self.log.info(
            "PearlMiner F2Pool adapter listening on %s:%d; upstream=%s:%d; target_format=%s",
            self.config.listen_host, self.config.listen_port,
            self.config.upstream_host, self.config.upstream_port,
            self.config.target_format,
        )
        async with server:
            await server.serve_forever()


def load_config(path: Path) -> AdapterConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Adapter config must be a JSON object.")
    return AdapterConfig.from_dict(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    config = load_config(args.config)
    adapter = F2PoolAdapter(config, args.log)
    try:
        asyncio.run(adapter.serve())
    except KeyboardInterrupt:
        adapter.log.info("Adapter stopped by user.")


if __name__ == "__main__":
    main()
