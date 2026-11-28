# F2Pool PRL wire-protocol observations

Status: **captured from the user's ForgeMiner 2.1.2 session; adapter not yet implemented**.

This document records only what is visible in the redacted relay capture. It is not a complete Stratum specification and does not claim that the current Mo-Miner generic adapter is F2Pool-compatible.

## Captured session

- Endpoint: `pearl.f2pool.com:5500` (TCP)
- Capture duration: 2026-11-28 15:41:07.677980Z through 16:22:59.122171Z (about 41m 51s)
- Records: 347
- `mining.authorize`: 1 request; 1 successful response (`result: true`)
- `mining.notify`: 57 job notifications
- `mining.submit`: 144 requests; 144 successful responses (`result: true`); no rejected response observed
- Height range: 149744–149755
- Job `cert_version`: 3 in the captured notifications

The 144/144 figure means the pool returned a positive JSON-RPC acknowledgement for every submit in this capture. It is not an independent check of account credit, payout accounting, or stale-share treatment.

## Observed message shapes

| Message | Direction | Observed structure |
|---|---|---|
| `mining.authorize` | miner → pool | `params` is an object; keys include `agent`, `devices`, `encoding`, `type`, wallet/account and worker identity |
| `mining.notify` | pool → miner | `params` is an object; fields include `cert_version`, `header`, `height`, `job_id`, `target` |
| `mining.submit` | miner → pool | `params` is an object; keys are `job_id` and `plain_proof` |
| submit response | pool → miner | response correlated by JSON-RPC id; `result: true`, no non-null error |

The header was a 152-character string in the capture. The `plain_proof` field was roughly 15.5–16 KB, but its contents were deliberately redacted. The capture therefore cannot establish its byte encoding, compression, proof layout, or generation algorithm.

## External protocol evidence

The public 6block/six-pearl-miner README documents F2Pool as a distinct protocol mode:

```bash
six-pearl-miner \
  --protocol f2pool \
  --pool stratum+tcp://pearl.f2pool.com:5500 \
  --wallet <f2pool-account> \
  --worker rig01
```

Its README also documents separate `wallet` and `worker` arguments. This supports the conclusion that a pool-specific adapter is required; it does **not** reveal the private implementation details of that adapter. This project does not copy six-pearl-miner source or binaries.

## Candidate-engine incompatibility found by source audit

The pinned Mo-Miner source is not a drop-in F2Pool adapter:
- Its default PearlHash handshake sends `mining.subscribe`, then `mining.authorize` with `{wallet, worker, pass}`.
- Disabling subscribe switches to a `login` request with a different parameter object; it does not reproduce the captured F2Pool authorization object.
- Its `pearlhashSubmitParams()` rejects worker results unless `plain_proof`, `jackpot`, and `adjustment_factor` are all present, and appends `jackpot` plus `adjustment_factor` to the pool submit.
- The captured ForgeMiner submit shape contains only `job_id` and `plain_proof`.

This means the pinned GPU engine may still be useful, but its pool layer must be replaced or extended for F2Pool. The project must not solve this by blindly toggling `use_subscribe`.

## Adapter requirements derived from evidence

1. Do not assume a generic `mining.subscribe` handshake. The captured successful session establishes `authorize`, `notify`, and `submit`; it does not establish that subscribe is required.
2. Parse job notifications as object parameters and retain `job_id`, `target`, `height`, `header`, and `cert_version` as job-scoped data.
3. Pass the exact job-scoped certificate version into proof construction; never hardcode it globally.
4. Submit the proof using the observed object shape `{job_id, plain_proof}`.
5. Correlate responses by JSON-RPC request id and distinguish positive acknowledgements, explicit errors, and timeouts.
6. Keep proof serialization isolated behind a codec interface. The redacted capture is insufficient to implement or validate that codec.
7. Keep the existing GPU compute path unchanged until a correctness fixture and GPU benchmark prove a replacement is bit-exact and no slower.

## Remaining blockers

- Re-capture the authorization request with safe metadata values preserved (`agent`, `devices`, `encoding`, `type`); the relay has now been updated to retain these while continuing to redact credentials and proof.
- Obtain a source-auditable implementation or a protocol test vector for the F2Pool proof codec.
- Implement a dedicated F2Pool session/codec without guessing undocumented wire details.
- Run a Windows build and RTX 4070 Ti correctness test.
- Verify accepted shares on F2Pool, then compare equal-duration pool-side work and board power against ForgeMiner.
