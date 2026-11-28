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

因此，不能将 Mo-Miner 的通用 PearlHash subscribe dialect 直接标记为 F2Pool 兼容，也不能靠盲目切换 `use_subscribe` 来推断协议。当前实验性启动脚本仍默认 fail-closed。

## 0% 开发者费

Mo-Miner README 说明在配置中将 `pool_ids.donate` 设为 JSON `null` 可关闭捐赠挖矿。本项目显式设置该字段为 null。它关闭矿工开发者捐赠时段，不影响 F2Pool 自身矿池费。

## 当前状态

- 已有 Windows bootstrap/launch 脚本，固定检出上游源码。
- 已有 F2Pool 配置模板，donation pool 显式禁用。
- 已有真实 F2Pool 抓包和脱敏离线分析工具。
- 已修正离线分析器对 relay 的 `{"type":"NoneType"}` null-error 标记的识别，避免把正向应答误判为拒绝。
- 尚未完成专用 proof codec、独立 adapter、Windows 编译、GPU correctness、F2Pool 实际记账和 4070 Ti 同功耗对照。
