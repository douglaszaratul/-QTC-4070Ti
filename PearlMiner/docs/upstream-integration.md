# 上游引擎接入审计（2026-11-29）

## 当前固定版本

- 上游：https://github.com/MoneroOcean/mo-miner
- 审计源码 commit：`d6d4d7de10ac7cc80455d928e66bccdc807bd048`
- package.json version：`0.9.7`
- License：GPL-3.0-or-later
- 本项目不复制上游源文件；构建脚本将该 commit 检出到 `third_party/mo-miner`，避免源代码重复维护。

## 4070 Ti 路径

上游 GPU 配置明确列出 Windows + NVIDIA + PearlHash = native backend。CUDA 目标默认使用单个 `nvidia_gpu_sm_80` PTX image，以便 Ada（SM 8.9）驱动 JIT；不要同时生成一组 nvptx 架构 image，除非重新验证编译器和运行时。

## F2Pool 适配判断

F2Pool PRL 端点为 `stratum+tcp://pearl.f2pool.com:5500`。2026-11-28 的真实 ForgeMiner 2.1.2 抓包现已确认：
- `mining.authorize` 使用对象参数。
- `mining.notify` 使用对象参数，字段包括 `cert_version`、`header`、`height`、`job_id`、`target`。
- `mining.submit` 使用对象参数，字段为 `job_id` 和 `plain_proof`。
- 单次授权成功；57 次 job 通知；144 次 share 提交全部收到 `result: true`。
- 捕获任务的 `cert_version` 为 3。

这些事实足以描述 session 的外层 JSON-RPC 形态，但 proof 本体被脱敏，无法确定其编码、压缩或内部布局。

6block/six-pearl-miner 的公开 README 对 F2Pool 明确要求 `--protocol f2pool`，并分别传入账户 `--wallet` 和 `--worker`。这证实 F2Pool 需要独立协议模式；公开 README 并未披露该模式的完整实现。项目不复制其代码或二进制。

固定版本 Mo-Miner（`d6d4d7de...`）的源码审计进一步确认存在硬性 wire mismatch：
- 默认 PearlHash 路径在 `pool/connection.js` 中先发 `mining.subscribe`，再发 `mining.authorize`，其对象参数由 `{wallet, worker, pass}` 构成。
- `use_subscribe: false` 并不会生成 F2Pool 抓包中的 authorize 对象，而是切换为 `login` 方法，参数由 `poolLoginParams()` 生成（含 `login`、`pass`、`agent`、`algo` 等）。
- `miner/messages.js` 的 `pearlhashSubmitParams()` 要求 worker result 同时包含 `plain_proof`、`jackpot`、`adjustment_factor`；缺少任一字段即返回 null。通过校验后还会把 `jackpot` 与 `adjustment_factor` 附加到 submit 参数。
- 本次 ForgeMiner 抓包的 authorize 对象包含 `agent`、`devices`、`encoding`、`type` 等字段；submit 参数观察到的字段只有 `job_id`、`plain_proof`。

因此 Mo-Miner 的现有通用 PearlHash pool 层不能直接用作 F2Pool adapter。不能靠切换 `use_subscribe` 修复。GPU proof 计算部分仍可继续评估复用，但必须单独实现 F2Pool 握手和 submit codec。为了补齐握手参数，本项目已升级脱敏采集器：下一次采集会保留非敏感的 `agent`、`devices`、`encoding`、`type` 值，同时继续遮蔽账户、worker、密码和 proof。当前实验性启动脚本仍默认 fail-closed。

## 0% 开发者费

Mo-Miner README 说明在配置中将 `pool_ids.donate` 设为 JSON `null` 可关闭捐赠挖矿。本项目显式设置该字段为 null。它关闭矿工开发者捐赠时段，不影响 F2Pool 自身矿池费。

## 当前状态

- 已有 Windows bootstrap/launch 脚本，固定检出上游源码。
- 已有 F2Pool 配置模板，donation pool 显式禁用。
- 已有真实 F2Pool 抓包和脱敏离线分析工具。
- 已修正离线分析器对 relay 的 `{"type":"NoneType"}` null-error 标记的识别，避免把正向应答误判为拒绝。
- 尚未完成专用 proof codec、独立 adapter、Windows 编译、GPU correctness、F2Pool 实际记账和 4070 Ti 同功耗对照。
