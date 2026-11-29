# 上游引擎接入审计（2026-11-29）

## 固定上游版本

- 上游：https://github.com/MoneroOcean/mo-miner
- 审计源码 commit：d6d4d7de10ac7cc80455d928e66bccdc807bd048
- package.json version：0.9.7
- License：GPL-3.0-or-later
- 本项目不复制上游源文件；当前 Windows 原型使用官方预编译 release，二进制未修改。
- 本机已校验 Windows release ZIP 的 SHA-256：a1d9db64df6889603dd3a62d8a5a2c2697a5278fdd7b6a749030b40d0711e46a。
- 第三方二进制保存在本机 third_party/，由 .gitignore 排除。

## RTX 4070 Ti 路径

上游 GPU 配置列出 Windows + NVIDIA + PearlHash = native backend。mom.exe algos 已在用户机器识别 RTX 4070 Ti 和 PearlHash native CUDA backend。

本机自动配置显示的初始 PearlHash 形状为：
- m=131072
- n=524288
- k=8192
- rank=128

这是首轮实测配置，不代表已证明是 4070 Ti 的最优配置。后续需要通过 Accepted work、板卡功耗、温度和长时间稳定性来比较矩阵形状与频率。

## F2Pool 协议适配

F2Pool PRL 端点为 pearl.f2pool.com:5500。

2026-11-28 的真实 ForgeMiner 2.1.2 脱敏抓包确认：
- mining.authorize 使用对象参数，含 agent、devices、encoding、type、账号和 worker。
- mining.notify 使用对象参数，含 cert_version、header、height、job_id、target。
- mining.submit 使用对象参数，只有 job_id、plain_proof。
- 1 次授权成功；57 次 job 通知；144 次 submit 全部收到 result:true。
- 抓包任务的 cert_version 为 3。

2026-11-29 的独立临时 Worker 探测确认：
- agent=PearlMiner/0.1.0、devices=[0]、encoding=["plain","gzip"]、type="gpu" 的 authorize 被接受。
- F2Pool 应答 result=true、type="v2"。
- 成功接收包含 76-byte header、64-hex target、cert_version=3 的 job。
- 没有使用 GPU，也没有提交份额。

## 为什么需要独立 adapter

固定版本 Mo-Miner 的 PearlHash 通用 pool 层与 F2Pool wire dialect 不完全一致：
- 默认路径先发 mining.subscribe，再发 mining.authorize，参数只有 wallet、worker、pass。
- F2Pool 不需要 subscribe，且 authorize 需要 agent、devices、encoding、type 等额外字段。
- Mo-Miner submit builder 会附加 jackpot、adjustment_factor 等上游字段；F2Pool 观察到的 submit 只有 job_id 和 plain_proof。

本项目新增 tools/f2pool_adapter.py 作为本地 loopback sidecar，不修改 Mo-Miner 二进制：
- 本地接收 Mo-Miner subscribe 并本地应答，不转发。
- 把 authorize 转成 F2Pool 对象参数。
- 把 F2Pool authorize id 1 映射为 Mo-Miner authorize id 2。
- F2Pool type="v2" 对应 gzip proof；该映射还参考了 ForgeMiner 当前日志中的 compressed proofs, gzip。adapter 向 Mo-Miner job 注入 proof_encodings=["gzip"]。
- 把 Mo-Miner submit 裁剪为 {job_id, plain_proof}，并映射 submit response ID。
- 上游连接通过独立 Mihomo SOCKS5，不修改系统代理、TUN 或 Clash Verge。

adapter 已通过真实 F2Pool authorize/job 端到端测试，但尚未发送真实 GPU proof。gzip codec、target_format="jackpot" 和 F2Pool 实际 Accepted share 仍需实机验证。

## 0% 开发者费

Mo-Miner 配置显式将 pool_ids.donate 设为 JSON null，关闭开发者 donation mining。F2Pool 自身矿池费不受影响。

## 本机启动器

Start-PearlMiner.bat 启动独立 Mihomo、F2Pool adapter 和 Mo-Miner。启动器检测 forge.exe / mom.exe，发现旧矿工仍在运行时拒绝启动，不会自动杀进程。

默认不改 GPU 功耗限制。可选 PowerLimitW 参数会请求 UAC、应用功耗限制，并在矿工退出后恢复原值；必须先建立默认功耗基线，再比较功耗档位。

## 当前验证等级

已完成：
- 官方 Windows release SHA-256 校验。
- RTX 4070 Ti 和 PearlHash native CUDA backend 识别。
- F2Pool 临时 Worker 授权和任务接收。
- 独立 Mihomo SOCKS5 + adapter 的本机端到端协议测试。
- Python 自动化测试覆盖授权映射、gzip proof 校验、submit 字段裁剪、配置与遥测。

尚未完成：
- Mo-Miner 在 RTX 4070 Ti 上实际计算和持续运行。
- F2Pool 第一笔真实 GPU Accepted share。
- F2Pool 账户页面记账核验。
- 本地与矿池有效算力的同窗口对照。
- 160 TH/s 矿池侧目标和功耗效率验证。

在这些项目完成前，不发布“稳定挖矿”“有效算力提升”或“已达到 160 TH/s”的结论。
