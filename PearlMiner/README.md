# PearlMiner — 独立 PRL GPU 矿工

> 状态：Phase 0（协议/算法审计与工程骨架）。**当前不是可运行的挖矿程序，不会连接矿池，也不会提交 Share。**

本项目在独立分支 `pearlminer-dev` 的 `PearlMiner/` 目录开发。原有 QTC 软件包和 `main` 分支不做修改。

## 目标

- 面向 Windows x64 + NVIDIA Ada，首个目标设备 RTX 4070 Ti 12GB。
- 独立实现 PearlHash 搜索内核与 F2Pool PRL Stratum 适配层。
- 自研版本开发者费 0%。
- 不依赖 Clash Verge 当前系统代理模式；代理配置与矿工网络连接隔离。
- 本地算力、候选证明、提交数、Accepted / Rejected / Stale、矿池估算算力分层统计。
- 同功耗条件下不低于现有 ForgeMiner 基线；任何性能结论必须经同时间窗实测。

## 当前基准（用户此前提供）

| 项目 | 基准 |
|---|---:|
| GPU | RTX 4070 Ti 12GB |
| 对照矿工 | ForgeMiner 2.1.2 |
| 算法 | PearlHash |
| 矿池 | F2Pool PRL |
| 本地瞬时算力 | 约 160 TH/s |
| 曾记录的本地 1h 算力 | 约 161 TH/s |
| 曾记录的矿池估算 | 约 136 TH/s |
| 一次观测 Accepted / Stale / Rejected | 203 / 1 / 0 |

这些读数提示存在需要解释的本地/矿池口径差异，不能直接推断 GPU 丢失了相同比例的工作。比较时必须对齐 share difficulty、有效工作量定义和矿池统计窗口。

## 开发阶段

1. **Phase 0 — 工程基线**：源码/许可证审计、指标定义、基准记录、协议抓包方案（已完成第一批文档与工具）。
2. **Phase 1 — CUDA 引擎接入**：优先评估并按 GPL-3.0-or-later 合规复用 mo-miner 已有的 Windows/NVIDIA PearlHash native CUDA engine，不盲目从零重写 GEMM。详见 `docs/cuda-engine-decision.md`。
3. **Phase 2 — 正确性验证**：确认当前主网 cert_version、job shape、seed derivation；运行上游 self-test / verifier 与候选 proof 校验。
4. **Phase 3 — F2Pool 协议适配**：确认真实 subscribe / authorize / notify / set_difficulty / submit 字段与 ACK，建立离线回放测试。
5. **Phase 4 — 算力归因与优化**：统一完整 attempts、candidate、accepted work 和 pool window；在 4070 Ti 同功耗下 profiling。
6. **Phase 5 — 稳定性与 Windows 发布**：独立代理、断线恢复、完整遥测、可复现构建、SHA-256 与回滚说明。

## 重要限制

- Pearl 的证书版本属于共识规则，不能把 V2/V3 写死；必须按每个 job/template 的版本分派。
- 官方 Pearl gateway 的 Stratum 实现可作协议参考，但不能据此假定 F2Pool 的 PRL 端点完全同构。
- 不复制带有不兼容分发条款的第三方矿工代码；只采用许可证允许的独立实现路径。
- 在内核通过官方测试向量/本地 verifier 前，不允许连接主矿池挖矿。

## 目录

- `docs/source-audit.md` — 源码与许可证审计
- `docs/architecture.md` — 组件边界与验收门槛
- `docs/hashrate-method.md` — 本地/矿池算力差异排查方法
- `docs/cuda-engine-decision.md` — CUDA 内核路线与 GPL 合规决策
- `docs/telemetry-schema.md` — 遥测事件定义
- `tools/hashrate_audit.py` — 基准比率计算工具
- `tools/telemetry_audit.py` — JSONL 遥测审计工具
- `tests/` — 自动化测试
