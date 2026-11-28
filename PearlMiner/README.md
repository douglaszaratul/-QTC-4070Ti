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

固定审计 commit：`d6d4d7de10ac7cc80455d928e66bccdc807bd048`，其 `package.json` 版本为 0.9.7。该版本的 GPU 配置列出 Windows + NVIDIA + PearlHash 的 native backend。项目不复制上游代码；Windows 脚本将固定 commit 检出到 `third_party/mo-miner`，按上游开发流程编译和运行。

## 快速开始（Windows）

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

脚本会询问 F2Pool 帐户名，默认 worker 为 `4070ti`。也可显式指定：

```powershell
.\scripts\build-and-run-f2pool.ps1 -F2PoolAccount YOUR_ACCOUNT -Worker 4070ti
```

首次构建会花较长时间。当前脚本使用上游 Engineering Mode 构建原生 worker；并非预先编译好的安装包。

## 0% 开发者费

配置模板 `config/f2pool.example.json` 显式设置：

```json
"pool_ids": { "primary": 0, "donate": null }
```

这是上游关闭 donation mining 的正式配置方式。F2Pool 当前 PRL 矿池费率另计，不能将关闭开发者捐赠误称为矿池费率为零。

## F2Pool 协议状态

F2Pool 官方 PRL 教程确认端点 `stratum+tcp://pearl.f2pool.com:5500` 和帐户名/worker 登录方式，但没有公开完整 JSON-RPC 消息结构。

当前集成先使用上游 PearlHash subscribe dialect（subscribe 后立即 authorize）。这条握手是否被 F2Pool 端点接受，必须通过实际连接日志确认；不能把其他矿池的协议文档当成 F2Pool 规范。详见 `docs/upstream-integration.md`。

## 文件

- `docs/upstream-integration.md` — 上游版本、F2Pool 协议和零捐赠审计
- `docs/hashrate-method.md` — 本地/矿池算力差异排查
- `docs/telemetry-schema.md` — 遥测事件定义
- `tools/hashrate_audit.py` — 基准比率计算工具
- `tools/telemetry_audit.py` — JSONL 遥测审计工具
- `scripts/build-and-run-f2pool.ps1` — 固定上游、准备配置并启动
- `tests/` — 自动化测试

## 尚未验收的项目

- 用户 4070 Ti 上的 Windows 编译结果。
- PearlHash GPU correctness / proof 验证。
- F2Pool 实际 authorize、job 下发和 Accepted share。
- 4070 Ti 与 ForgeMiner 同功耗对照。
- 独立代理与最终一键安装包。

在这些项目通过实机测试前，不发布“已可稳定挖矿”或性能提升承诺。
