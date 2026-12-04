# F2Pool PRL wire-protocol observations

Status: **protocol adapter prototype implemented; real F2Pool authorization and job relay verified; GPU proof submission and account-side share acceptance are not yet verified.**

This document separates direct observations from protocol inferences. It is not a complete F2Pool specification.

## Captured ForgeMiner session

- Endpoint: pearl.f2pool.com:5500 (TCP)
- Capture duration: 2026-11-28 15:41:07.677980Z through 16:22:59.122171Z (about 41m 51s)
- Records: 347
- mining.authorize: 1 request; 1 successful response (result: true)
- mining.notify: 57 job notifications
- mining.submit: 144 requests; 144 successful responses (result: true); no rejected response observed
- Height range: 149744–149755
- Job cert_version: 3 in the captured notifications

The 144/144 figure means the pool returned a positive JSON-RPC acknowledgement for every submit in this capture. It is not an independent check of account credit, payout accounting, or stale-share treatment.

## Observed message shapes

| Message | Direction | Observed structure |
|---|---|---|
| mining.authorize | miner → pool | params is an object; keys include agent, devices, encoding, type, wallet/account and worker identity |
| mining.notify | pool → miner | params is an object; fields include cert_version, header, height, job_id, target |
| mining.submit | miner → pool | params is an object; keys are job_id and plain_proof |
| submit response | pool → miner | response correlated by JSON-RPC id; result: true, no non-null error |

The header was a 152-character string in the capture. The plain_proof field was roughly 15.5–16 KB, but its contents were deliberately redacted. The original capture therefore cannot establish the proof byte encoding or internal layout.

## 2026-11-29 live authorization probe

A separate temporary worker was used so the active ForgeMiner worker was not disconnected. No GPU was used and no share was submitted.

The following authorize metadata was accepted by F2Pool:
- agent: PearlMiner/0.1.0
- devices: [0]
- encoding: ["plain", "gzip"]
- type: "gpu"
- wallet and worker supplied as separate fields

F2Pool returned an authorize acknowledgement with result=true and type="v2", then supplied a job containing:
- job_id: opaque short string
- height: integer
- cert_version: 3
- header: 152 hex characters (76 bytes)
- target: 64 hex characters (256-bit target)

A separate local end-to-end test then connected a dummy Mo-Miner-style client to the adapter, routed through an independent Mihomo SOCKS5 listener, and verified:
- local subscribe acknowledgement
- F2Pool authorization translated and accepted
- F2Pool job relayed to the local client
- adapter injected proof_encodings=["gzip"] for the v2 session

No proof was submitted during this test.

## Codec and target interpretation

The live F2Pool authorize acknowledgement type="v2" is consistent with the active ForgeMiner log line reporting compressed proofs using gzip. The adapter therefore advertises gzip support to Mo-Miner, verifies the outgoing proof is gzip-compressed, and forwards the base64 proof as plain_proof. This mapping is a strong working hypothesis, but must be confirmed by a real accepted GPU share.

The adapter removes Mo-Miner-specific jackpot, adjustment_factor and proof_encoding fields from submit. F2Pool's observed submit shape contains only job_id and plain_proof.

The adapter config uses pearlhash_target_format="jackpot". The public Pearl Stratum protocol description defines the 64-hex target as the final share-acceptance threshold. F2Pool's job shape matches that protocol family, but F2Pool-specific target semantics are not independently proven until a real share is accepted. If the first GPU share is rejected as low difficulty, test the alternate base-target interpretation before changing the CUDA engine.

## Adapter behavior

The local Mo-Miner dialect and F2Pool dialect are intentionally separated:

1. Mo-Miner sends mining.subscribe; the adapter acknowledges it locally and does not forward it.
2. Mo-Miner authorize is translated to F2Pool mining.authorize with wallet, worker, pass, agent, devices, encoding and type.
3. F2Pool authorize id 1 is mapped to Mo-Miner authorize id 2.
4. F2Pool type="v2" selects gzip; the adapter injects proof_encodings=["gzip"] into each job.
5. F2Pool mining.notify object parameters are relayed without changing job_id, target, header, height or cert_version.
6. Mo-Miner submit is reduced to {job_id, plain_proof}; submit IDs are mapped back to the local miner.
7. Adapter logs never include wallet, password or proof contents.

All upstream connections are routed through a dedicated local SOCKS5 proxy. The adapter listens only on loopback.

## Candidate compute engine

The pinned Mo-Miner 0.9.7 native CUDA engine is used as the initial compute backend. Its PearlHash job parser accepts object-parameter mining.notify messages and cert_version 3. The adapter handles the F2Pool-specific handshake and submit shape without modifying the upstream binary.

The current local prototype uses a 4070 Ti native CUDA profile reported by mom.exe algos. No claim of accepted GPU shares or superior performance is made yet.

## Remaining blockers

- Run the Mo-Miner CUDA engine on the RTX 4070 Ti after safely stopping the existing ForgeMiner process.
- Verify the first real gzip-compressed PlainProof is accepted by F2Pool.
- Confirm the target format and actual account-side Accepted share accounting.
- Compare local hashrate, accepted-share work, pool-side hashrate, power and temperature over the same time window.
- Tune power limit only after establishing a stable default-power baseline.
