# QTC Miner Package

## Latest release

**QTC Miner v2.1.0 — Independent Proxy**

- [Download the Windows x64 package](https://github.com/douglaszaratul/-QTC-4070Ti/releases/download/v2.1.0/QTC_4070Ti_OneClick_v3_IndependentProxy.zip)
- [Release notes and checksums](https://github.com/douglaszaratul/-QTC-4070Ti/releases/tag/v2.1.0)

This version retains the original F2Pool QTC / ForgeMiner 2.1.2 setup and adds an embedded Mihomo v1.19.34 proxy core. The miner uses a private SOCKS5 listener at `127.0.0.1:17905`, independent of Clash Verge's system-proxy mode and local listener ports.

On first start, the package attempts to import the local Clash Verge runtime profile. Proxy subscriptions and wallet recovery phrases are not included in the release package. See `README_FIRST.txt` and `proxy/README_PROXY.txt` in the archive before use.

## Previous release

[QTC Miner v2.0.0](https://github.com/douglaszaratul/-QTC-4070Ti/releases/tag/v2.0.0)
