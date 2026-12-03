# Miner — Windows GPU mining templates

The repository formerly named `-QTC-4070Ti` is now `miner`. Existing QTC release assets, tags, and the original one-click package remain intact.

## Preserved original QTC package

The existing one-click QTC package and its historical releases were preserved during the repository rename. Latest preserved package: [QTC Miner v2.3.3](https://github.com/douglaszaratul/miner/releases/tag/v2.3.3).

## Quantus / F2Pool launch templates

| Template | Pinned miner | Pool |
|---|---|---|
| PeakMiner | 2.22.2 stable | `qtc.f2pool.com:4500` |
| Quantuski comparison | JETSKI-Miner 0.0.6 | `qtc.f2pool.com:4500` |

Clarification: the `Quantuski 0.6` label refers to the JETSKI-Miner 0.0.6 test build. It is not JETSKI-Miner 0.0.26.

## Files

- `scripts/Start-Miner.ps1`: common verified downloader, independent Mihomo proxy, F2Pool TCP watchdog, miner process lifecycle.
- `scripts/Launch-PeakMiner.vbs`: hidden PeakMiner launcher.
- `scripts/Launch-Quantuski06.vbs`: hidden JETSKI-Miner 0.0.6 launcher.
- `config/f2pool-account.txt`: F2Pool account name only.
- `software/`, `proxy/`, `logs/`: generated on the mining PC at first launch; not committed.

## Behavior

- Downloads are pinned to official release URLs and SHA-256 checked before extraction/execution.
- Mihomo 1.19.34 runs independently on SOCKS5 `127.0.0.1:17907`; its API binds only to `127.0.0.1:17908` and the isolated DNS listener is `127.0.0.1:17909`. These ports are deliberately separate from the existing Pearl/Peak proxy ports 17905/17906.
- The miner is explicitly passed the SOCKS5 proxy; no direct route is intended.
- A hidden watchdog tests the actual F2Pool TCP tunnel every 20 seconds. After 3 failures it rotates the selector group from the imported Clash Verge profile and tests the pool tunnel again.
- Existing Stratum sessions may reconnect after a node switch; the failover is not seamless migration.
- VBS, PowerShell supervisor, Mihomo and watchdog are hidden. The only intended visible window is the miner's live monitoring console.
- No current miner is stopped or modified. No GPU clocks, power limit, drivers, Windows proxy, TUN, firewall or startup settings are changed.
- The original Clash Verge config is never edited. It is copied into a private local profile on first launch and reused thereafter.

## Quantus prerequisites

- Quantus uses Poseidon2-Goldilocks. For F2Pool pool mining, use the F2Pool account login and worker; the payout wallet is managed in F2Pool's QTC payout settings.
- No local Quantus node, CLI wallet, private key, mnemonic or wallet password is needed for this pool workflow.
- Worker names are separate: `rig4070ti-peak` and `rig4070ti-quantuski06`. The JETSKI-Miner 0.0.6 template disables its optional telemetry (`--no-telemetry`).
- F2Pool account is read from `config/f2pool-account.txt`; the default is `douglaszaratul`.
- PeakMiner 2.22.2 Windows SHA-256: `8aff174de24887da1a0b68bf80abff48b3f09fba46ade97674a10c51fe073d0c`.
- JETSKI-Miner 0.0.6 Windows SHA-256: `813c7327fb70b98de39043bf68bf1773de1a467de21494613a7444ff26787dd4`.
- Published miner developer fee is 2% for each of these two pinned builds; this is separate from any F2Pool pool fee.
- Mihomo 1.19.34 ZIP SHA-256: `f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488`.

## First launch

1. Clone/download the repository to a dedicated directory on the mining PC.
2. Ensure Clash Verge has a valid running profile on the first launch so the independent proxy profile can be imported. Do not share the subscription/config file.
3. Double-click `scripts/Launch-PeakMiner.vbs` or `scripts/Launch-Quantuski06.vbs`.
4. The first run downloads and verifies miner + Mihomo packages, then creates private proxy and log folders. Only the miner console should appear.
5. Subsequent runs reuse the private Mihomo profile; Clash Verge may then be closed or its mode changed without changing the miner's independent proxy.