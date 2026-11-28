# PearlMiner — 独立 PRL GPU 矿工

> 当前交付路线：Windows x64 + NVIDIA Ada；通过 GPL-3.0-or-later 合规集成成熟的 PearlHash GPU 引擎，独立维护 F2Pool 配置、0% 开发者捐赠、启动器和遥测。当前尚未完成用户 RTX 4070 Ti 的实机编译与矿池验收。

项目在独立分支 `pearlminer-dev` 开发，原 QTC 软件包和 `main` 分支不修改。

## 目标

- 首个目标设备：RTX 4070 Ti 12GB。
- 0% 矿工开发者费/捐赠时段；矿池自身费率不受影响。
- 固定 PearlHash 算法，避免自动切换到其他币种。
- 独立 F2Pool 配置、连接日志、Share 统计和后续代理隔离。
- 同功耗比较有效算力，不以本地计数器数字代替 Accepted work。

## 当前引擎

上游：`MoneroOcean/mo-miner`，GPL-3.0-or-later。

固定审计 commit：`d6d4d7de10ac7cc80455d928e66bccdc807bd048`（package.json 版本 0.9.7）。该版本的 GPU 配置列出 Windows + NVIDIA + PearlHash 的 native backend。项目不复制上游代码；Windows 脚本将固定 commit 检出到 `third_party/mo-miner`，按上游开发流程编译和运行。

## F2Pool 协议：已完成真实流量采集

2026-11-28 使用你的 ForgeMiner 2.1.2 通过本项目脱敏中继采集了 F2Pool 真实通信。**347 条记录 / 约 41 分 51 秒：1 次 authorize 成功、57 次 job 通知、144 次 submit 全部收到 `result:true`，未观察到拒绝响应。**

已经确认的消息形态：
- `mining.authorize`：对象参数，含 agent、devices、encoding、type、账号和 worker 信息。
- `mining.notify`：对象参数，含 `cert_version`、`header`、`height`、`job_id`、`target`。
- `mining.submit`：对象参数，含 `job_id`、`plain_proof`。

`plain_proof` 在日志中被完整脱敏，不能从这份日志反推出 proof 编码或生成算法。144/144 表示矿池对提交返回了正向协议应答，不等于已独立核验账户记账或收益。完整边界和实现要求见 [F2Pool wire observations](docs/f2pool-wire-observations.md)。

外部协议交叉验证：6block 的公开 README 明确要求 F2Pool 使用 `--protocol f2pool`，登录参数将账户与 worker 分开。进一步审计固定版本 Mo-Miner 后发现：其 PearlHash 默认握手为 `mining.subscribe` + `mining.authorize {wallet,worker,pass}`；关闭 subscribe 后走的是另一套 `login` 消息；其 PearlHash submit builder 还强制要求 `jackpot` 和 `adjustment_factor`，并会把这两个字段附加到提交中。与本次 ForgeMiner 抓包中的 authorize 字段和 `{job_id,plain_proof}` 提交形态不一致。因此 Mo-Miner 可以作为待评估的算力引擎，但不能不改协议层就直连 F2Pool。项目不复制 6block 的闭源实现或二进制。

## Windows 构建准备

1. 安装 Git for Windows。
2. 准备 Node.js 24.15+、npm 11.10+、Visual Studio C++ Build Tools、CUDA Toolkit 和上游要求的 DPC++ 工具链。
3. 在 PowerShell 运行：

```powershell
.\scripts\build-and-run-f2pool.ps1
```

如需脚本调用上游安装器配置构建依赖，可使用管理员 PowerShell：

```powershell
.\scripts\build-and-run-f2pool.ps1 -InstallBuildPrerequisites
```

脚本会固定检出上游源码、安装依赖、运行静态检查并生成实验性 F2Pool 配置。由于 F2Pool 专用 proof codec 尚未完成审计，默认不会启动挖矿；`-AllowUnverifiedGenericDialect` 仅用于受控诊断，不是正式可用模式。

## 0% 开发者费

配置模板显式设置 `pool_ids.donate = null`，这是上游关闭 donation mining 的配置方式。它关闭矿工开发者捐赠时段，不影响 F2Pool 自身矿池费。

## 文件

- `docs/upstream-integration.md` — 上游版本、许可证和协议适配审计
- `docs/f2pool-wire-observations.md` — 真实抓包观察与 adapter 约束
- `docs/f2pool-protocol-capture.md` — 脱敏采集步骤
- `docs/hashrate-method.md` — 本地/矿池算力差异排查
- `docs/telemetry-schema.md` — 遥测事件定义
- `tools/hashrate_audit.py` — 基准比率计算工具
- `tools/telemetry_audit.py` — JSONL 遥测审计工具
- `tools/stratum_capture_proxy.py` — 脱敏采集真实 Stratum 消息
- `tools/stratum_replay.py` — 离线分析请求/响应和 Accepted/Rejected
- `tests/` — 自动化测试

## 尚未验收

- 用户 RTX 4070 Ti 上的 Windows 编译和 GPU correctness。
- F2Pool 专用 proof codec 的可审计实现与独立 adapter。
- 独立程序在 F2Pool 的真实 Accepted share 和账户记账。
- 与 ForgeMiner 同功耗、同时间窗的有效算力对照。
- 独立代理与最终一键安装包。

在这些门槛通过前，不发布“已可稳定挖矿”或性能提升承诺。
