# PearlMiner 架构与验收标准

## 组件

### 1. Device/runtime

- CUDA device enumeration、SM capability 检查。
- RTX 4070 Ti 为 Ada，Compute Capability 8.9。
- 记录 GPU clock、power、temperature、utilization、throttle reason、kernel duration。

### 2. PearlHash search kernel

- 以固定版本的上游 PearlHash GPU engine 为性能基线，先复用其 Ada 原生路径；只有 profiling 指出明确瓶颈后才维护独立 kernel patch。
- 按共识规范验证 counter RNG、矩阵生成、commitment、noise、GEMM、transcript 和 jackpot target。
- 先通过确定性测试向量与本地 verifier，再做性能优化。
- 区分 GEMM MAC/s、完整 attempt/s 和矿工对外显示的 TH/s，禁止混用。

### 3. Proof assembly / verifier

- 将搜索结果构造成矿池需要的 proof payload。
- 诊断构建中提交前本地验证候选证明。
- 按 job 的 certificate version 选择正确 seed derivation 和 proof 版本。
- job 更新后立即废弃旧任务结果。

### 4. F2Pool adapter

- 先用脱敏 TCP relay 捕获 ForgeMiner 与 F2Pool 的真实 wire messages，再编写独立 F2Pool dialect adapter。
- 按实际协议追踪 job id、difficulty/target、proof encoding、submit id、ack/reject reason。
- 不把官方 gateway、mo-miner 通用 PearlHash dialect 或其他矿池协议直接当作 F2Pool 规范。

### 5. Telemetry

至少分别记录：

- GPU attempts/s 与估算工作率
- candidate proofs
- 本地验证通过/失败
- submitted / accepted / rejected / stale
- share difficulty 与每份提交延迟
- pool hashrate 与统计窗口
- reconnect 次数、job age、过期 job 丢弃数

## 对照测试方法

- 同一 GPU、驱动、功耗上限、核心/显存频率、风扇曲线和温度区间。
- 每个矿工至少连续运行 60 分钟，至少重复 3 轮。
- 按 accepted work 和 share difficulty 归一化，不比较裸 accepted 数量。
- 记录矿池算力估算窗口；切换矿工后等待窗口稳定。
- 不允许两个矿工同时使用同一个 worker。
- 对比本地算力前先确认其定义是完整 PearlHash attempt，而非理论 Tensor Core MAC/s。

## 发布门槛

A. 共识测试向量全部通过。  
B. F2Pool 协议适配通过真实消息回放。  
C. 60 分钟矿池测试无无法解释的 reject，stale 不高于基准。  
D. 本地/矿池有效算力差异能用同窗口数据解释。  
E. 同功耗同热状态下不低于 ForgeMiner。  
F. Windows 包可复现构建，附日志、配置模板和回滚说明。
