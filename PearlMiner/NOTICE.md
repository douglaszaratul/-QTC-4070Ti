# PearlMiner notices

## PearlHash engine

The project integrates the upstream source at build time; it does not vendor upstream files in this repository.

- Project: https://github.com/MoneroOcean/mo-miner
- Audited commit: `d6d4d7de10ac7cc80455d928e66bccdc807bd048`
- Audited package version: `0.9.7`
- License: GNU GPL version 3 or later
- License text: `LICENSE`

The build script checks out the exact commit into `third_party/mo-miner`. Any binary distribution must include the corresponding source, required notices, license text, and modifications/build instructions required by GPL-3.0-or-later.

## Pearl protocol reference

- https://github.com/pearl-research-labs/pearl

The Pearl reference repository has its own license notices; inspect the exact subdirectory before copying any source.

## Third-party code not copied

- https://github.com/6block/pearl-miner — its README documents a dedicated F2Pool protocol selector, but no auditable source or license file was found in the public repository snapshot. No code or binary is copied.

- https://github.com/PrimeAI-Foundation/Pearl-Miner — not copied due to its custom license and distribution restrictions.
- https://github.com/BigShoots/IAminer — inspected for provenance and implementation notes; no source copied.

## Fee policy

The configured miner donation pool is disabled. This does not eliminate the independent mining-pool fee charged by F2Pool. This notice is a technical provenance record, not legal advice.
