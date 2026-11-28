# PearlMiner notices

## Planned PearlHash CUDA engine reuse

The project is evaluating integration of the PearlHash GPU engine from:

- Project: https://github.com/MoneroOcean/mo-miner
- Audited upstream commit: `a2f85d6183c06fcd09158bb22232cfebf5c8266a`
- Relevant source directory: `sycl/pearlhash/`
- Copyright: © 2023–2026 MoneroOcean
- License: GNU GPL version 3 or later

The upstream engine is not yet vendored in this repository. This notice records provenance and the intended license path only. Before any binary release, the exact imported files, upstream commit, modifications, build scripts, and corresponding source must be recorded here.

## Pearl protocol reference

- https://github.com/pearl-research-labs/pearl
- The Pearl reference implementation is ISC-licensed, subject to each subdirectory's own notices.

## Third-party code not copied

- https://github.com/PrimeAI-Foundation/Pearl-Miner — not copied due to its custom license and distribution restrictions.
- https://github.com/BigShoots/IAminer — inspected for provenance and implementation notes; not copied. Its PearlHash engine is itself identified as GPL-3.0 code from MoneroOcean mo-miner.

## License policy

PearlMiner is licensed under GPL-3.0-or-later to permit a compliant integration path with the selected upstream CUDA engine. The miner will not charge a developer fee. This does not waive any pool fee imposed by the selected pool.

This file is a technical provenance record, not legal advice.
