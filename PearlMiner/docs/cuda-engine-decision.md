# CUDA 内核路线决策（2026-11-28）

## 结论：不从零重写 GEMM 内核

源码审计发现，MoneroOcean 的 `mo-miner` 已经有独立 PearlHash CUDA 路径，且明确列入 Windows + NVIDIA + PearlHash 的 native backend。它使用 NVRTC / CuTe / CUTLASS 与 CUDA Tensor Core，不是之前误以为只有 Intel SYCL 的实现。

上游：
- https://github.com/MoneroOcean/mo-miner
- 当前审计 commit：`a2f85d6183c06fcd09158bb22232cfebf5c8266a`
- PearlHash kernel：`sycl/pearlhash/cuda-kernel.inc`
- CUDA search/JIT：`sycl/pearlhash/cuda-search.inc`、`cuda-jit.inc`、`cuda-sycl-search.inc`
- Windows build：`scripts/build-sycl-cuda-win.ps1`
- GPU support matrix：`GPU-CONFIG.md`

## 为什么这是当前最优起点

上游 GPU-CONFIG 明确列出：
- Windows / NVIDIA / PearlHash：`native`
- Linux / NVIDIA / PearlHash：`native`
- Windows / NVIDIA 默认 profile：M=131072, N=524288, K=8192, rank=128

上游 CUDA kernel 使用 CuTe staged GEMM mainloop；源码注释给出 RTX 5060 Ti 在 150W 下的 retained benchmark：SYCL-native 56.39 TH/s，CuTe mainloop 80.24 TH/s（2026-09-26）。这是上游单卡数据，不是 RTX 4070 Ti 的性能承诺，也不能直接与用户 ForgeMiner 的 160 TH/s 比较，必须先统一算法版本、shape、功耗、计数定义和 pool workload。

## 许可证

mo-miner 为 GPL-3.0-or-later。若把其 CUDA PearlHash engine 复制或链接进本项目并对外分发，整个相应衍生作品需要满足 GPLv3 对应源码、版权声明、许可证和构建/安装信息等要求。GPL 不要求收开发者费；0% developer fee 与 GPL 兼容。

因此本项目采取：
1. 允许以 GPL-3.0-or-later 方式复用上游 PearlHash CUDA engine，保留原版权和 NOTICE。
2. 不从受限的 PrimeAI Pearl-Miner 复制代码。
3. 尽可能将独立 F2Pool adapter、Windows launcher、telemetry 作为清晰模块维护；分发时仍需由法律审查确定整体 GPL 义务。
4. 所有上游改动都记录 commit、文件、patch 和测试结果。

## 当前代码的重要风险

- 上游 `pearlhash.cpp` 在审计快照中对 `cert_version != 3` fail closed。官方节点当前代码虽然具备 V4，但同一快照的 `TestShippedNetworksFp8ForkHeights` 明确断言 MainNet 的 `Fp8ForkHeight=0)（即主网禁用 V4），TestNet 才启用 FP8 fork。因此在该快照下主网使用 V3 与矿工代码一致；仍必须在实际运行时读取当前 job 的 cert_version，不能硬编码。
- V3 salted-seed 需要按证书版本正确派生种子；错误版本会导致 invalid share。
- 不能在没有完整源树、依赖版本和 NVRTC/CUDA Toolkit 环境时宣称 Windows 编译成功。

## 下一步工程顺序

1. 固定 mo-miner 上游 commit 和许可证材料。
2. 在 Windows 11 + RTX 4070 Ti 上构建最小 PearlHash engine，先运行上游 self-test / verify path。
3. 对照 ForgeMiner：同一 job shape、cert version、功耗限制和温度区间。
4. 再将 engine 接入独立的 F2Pool adapter；通过真实 Stratum 消息录制/回放验证。
5. 最后做独立代理和 Windows 一键包。
