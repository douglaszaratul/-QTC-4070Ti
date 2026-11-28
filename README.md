# QTC Miner Package

## Latest release

**QTC Miner v2.3.2 — Independent Proxy + F2Pool TCP Watchdog**

[Download the Windows x64 one-click package](https://github.com/douglaszaratul/-QTC-4070Ti/releases/download/v2.3.2/QTC_4070Ti_OneClick_v5_2_F2PoolWatchdog.zip)

[Release notes and SHA-256](https://github.com/douglaszaratul/-QTC-4070Ti/releases/tag/v2.3.2)

### What it does
- Double-click `START_QTC_MINING.bat` to start.
- Includes an isolated Mihomo v1.19.34 core on `127.0.0.1:17905`.
- No dependency on Clash Verge's local proxy port or mode after startup.
- Live F2Pool TCP watchdog: checks `qtc.f2pool.com:4500` through the isolated SOCKS5 proxy every 20 seconds while mining.
- After 3 consecutive failures, it uses the local Mihomo controller API to cycle candidate nodes and re-tests the actual F2Pool TCP tunnel after each switch.
- Existing Stratum TCP sessions may reconnect after a node switch; this is failover, not seamless TCP migration.
- Watchdog events are recorded in `logs/f2pool-watchdog.log`.
- Does not create, unlock, import, export, or modify a wallet.
- Does not include private keys, recovery phrases, or proxy subscription credentials.
- Uses the public payout address in `wallet/wallet-address.txt` and the F2Pool account in `f2pool-account.txt`.

Keep the payout address bound in F2Pool's QTC Payout Settings consistent with the wallet whose private key you have backed up. First startup requires a working local Clash Verge profile so the independent proxy can import your node configuration.

## Previous release

[QTC Miner v2.2.0 — One-Click Independent Proxy](https://github.com/douglaszaratul/-QTC-4070Ti/releases/tag/v2.2.0)



[QTC Miner v2.1.0 — Independent Proxy](https://github.com/douglaszaratul/-QTC-4070Ti/releases/tag/v2.1.0)
