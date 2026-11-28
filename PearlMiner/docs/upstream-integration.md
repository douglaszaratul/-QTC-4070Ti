# 上游引擎接入审计（2026-11-28）

## 当前固定版本

- 上游：https://github.com/MoneroOcean/mo-miner
- 审计源码 commit：`d6d4d7de10ac7cc80455d928e66bccdc807bd048`
- package.json version：`0.9.7`
- License：GPL-3.0-or-later
- 本项目不复制上游源文件；构建脚本将该 commit 检出到 `third_party/mo-miner`，避免源代码重复维护。

不要将 v0.9.5 发布页误认为当前源码版本。该审计 commit 的 package.json 已是 0.9.7；源码可能领先于最近公开 Release tag。

## 4070 Ti 路径

上游当前 GPU 配置明确列出 Windows + NVIDIA + PearlHash = native backend。CUDA 目标默认使用单个 `nvidia_gpu_sm_80` PTX image，以便 Ada（SM 8.9）驱动 JIT；不要同时生成一组 nvptx 架构 image，除非重新验证编译器和运行时。

上游 GPU 配置参数已变化，必须以当前 checkout 的 `GPU-CONFIG.md` 和实际运行时输出为准。不要沿用旧的 M/N/K/rank 数值。

## F2Pool 适配判断

F2Pool 官方 PRL 教程（更新于 2026-11-25）确认：
- 地址：`stratum+tcp://pearl.f2pool.com:5500`
- 登录：F2Pool 帐户名/子帐户名 + worker 名
- 示例矿工使用 `accountname.workername` 形式的登录标识
- 当前教程列出的软件不包括 Mo-Miner

Mo-Miner 当前源码实现 PearlHash 标准 subscribe dialect：
1. `mining.subscribe`
2. 紧接着 `mining.authorize`，params 为对象 `{wallet, worker, pass}`
3. 接收 object-param `mining.notify`
4. 提交 object-param `mining.submit`，包含 `job_id` 与 `plain_proof`

但 F2Pool 官方教程没有公开该端点的 JSON-RPC 消息结构。更重要的是，6block 的 six-pearl-miner README 明确要求 F2Pool 使用 `--protocol f2pool`，而其 Fortune Pool 使用 `--protocol fortune`；CHANGELOG 记载 v0.1.6 加入 F2Pool 支持。因此 F2Pool 确实存在单独协议适配的证据，不能声称通用 PearlHash dialect 已兼容。six-pearl-miner 当前公开仓库未找到协议源文件或许可证文件，本项目不复制其代码或二进制。我们新增脱敏 TCP 中继，通过用户当前 ForgeMiner 与真实 F2Pool 通信采集 JSON-RPC 形态，再实现自有 adapter。不能盲目把 `use_subscribe=false` 当成解决方案，因为这会切换到另一种 login dialect，也未证实 F2Pool 接受。

协议参考：
- https://github.com/6block/pearl-miner
- https://github.com/6block/pearl-miner/blob/master/CHANGELOG.md

## 0% 开发者费

Mo-Miner 默认存在 donation mining。其 README 明确说明，在配置中将 `pool_ids.donate` 设为 JSON `null` 可关闭捐赠挖矿。本项目配置固定设置该字段为 null，并且只保留 F2Pool 主矿池。

这关闭的是矿工开发者捐赠时段，不影响 F2Pool 自身 1% 矿池费。PRL 池当前费率和支付模式以 F2Pool 当前页面为准。

## 本项目当前状态

- 已有 Windows bootstrap/launch 脚本，固定检出上游源码。
- 已有 F2Pool 配置模板，donation pool 显式禁用。
- 尚未在用户的 RTX 4070 Ti / Windows 主机完成编译、GPU correctness、F2Pool 登录和 Accepted share 验证。
- 因 F2Pool wire protocol 尚未由官方公开文档证明兼容，不能把构建成功等同于矿池可用。
