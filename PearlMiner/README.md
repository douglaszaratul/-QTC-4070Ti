# PearlMiner — 独立 PRL GPU 矿工

> 当前状态：**Windows 原型已具备 F2Pool 授权、任务接收和协议转换能力；RTX 4070 Ti 实际挖矿、有效份额和矿池记账尚待实测。** 第一性能目标是矿池确认算力稳定达到 160 TH/s，而不是只追求本地显示数字。

项目在独立分支 **pearlminer-dev** 开发；不修改原 QTC 软件包和 **main** 分支。

## 目标

- 首个目标设备：RTX 4070 Ti 12GB。
- 目标：矿池侧有效算力 160 TH/s，尽可能缩小本地算力与矿池接受份额折算算力的差距。
- 0% 矿工开发者捐赠时段；F2Pool 自身矿池费仍按其规则收取。
- 固定 PearlHash 算法，避免自动切换到其他币种。
- 独立 F2Pool 连接、代理、日志、Accepted/Rejected 统计和功耗控制。
- 同功耗、同时间窗比较有效算力；不把本地 kernel 计数器当作矿池有效算力。

## GPU 计算引擎

上游：MoneroOcean/mo-miner，GPL-3.0-or-later，固定源码审计 commit：

**d6d4d7de10ac7cc80455d928e66bccdc807bd048**（版本 0.9.7）。

本机已下载并校验官方 Windows 预编译包，SHA-256：

**a1d9db64df6889603dd3a62d8a5a2c2697a5278fdd7b6a749030b40d0711e46a**

mom.exe algos 已识别 RTX 4070 Ti 和 PearlHash native CUDA backend。自动配置显示的初始 PearlHash 形状为 **m=131072, n=524288, k=8192, rank=128**。本项目复用上游成熟的 GPU 计算引擎，自己维护 F2Pool 协议适配、代理、配置、启动器和遥测；当前版本不宣称已经从零重写 CUDA kernel。

官方二进制保存在本机 **third_party/mo-miner-v0.9.7-win/**，该目录被 .gitignore 排除，不提交第三方二进制。

## F2Pool 专用适配器

F2Pool 地址：**pearl.f2pool.com:5500**。

### 已有证据

2026-11-28 的 ForgeMiner 2.1.2 脱敏会话记录了 347 条消息：1 次授权、57 次任务通知、144 次提交均收到 result: true。这代表协议层正向应答，不等于独立核验了账户记账。

2026-11-29 又用独立临时 Worker 完成了不占用 GPU 的 F2Pool 探测：
- PearlMiner/0.1.0 的 authorize 被接受。
- F2Pool 授权应答为 result: true、type: "v2"。
- 成功收到 cert_version=3 的任务。
- header 为 152 个十六进制字符（76 字节），target 为 64 个十六进制字符。
- 通过本地 Mihomo SOCKS5 和新适配器的端到端测试通过；适配器向计算引擎交付 proof_encodings=["gzip"]。
- 该测试没有启动 GPU，也没有提交伪造份额。

### 适配器做什么

tools/f2pool_adapter.py 只监听 127.0.0.1:15501，上游连接必须经过本机 Mihomo SOCKS5 127.0.0.1:17906。

1. 拦截 Mo-Miner 的 mining.subscribe，本地应答，不把 F2Pool 不支持的 subscribe 转发出去。
2. 把 Mo-Miner 的 authorize 转成 F2Pool 对象参数，补充 agent、devices、encoding 和 GPU type。
3. 收到 F2Pool type="v2" 授权应答后，按 ForgeMiner 运行日志中“compressed proofs, gzip”的行为选择 gzip，并在任务中向 Mo-Miner 声明 proof_encodings=["gzip"]。
4. 透传 F2Pool 的 mining.notify，保留 job_id、header、height、cert_version、target。
5. 将 Mo-Miner 的 submit 精简为 F2Pool 所需的 {job_id, plain_proof}，剥离上游专用的 jackpot、adjustment_factor 和 proof_encoding 字段，并映射提交应答 ID。
6. 日志只记录连接、任务元数据、接受/拒绝结果和应答延迟，不记录账户、密码或 proof 内容。

F2Pool 的 target 当前按最终 jackpot/share threshold 处理（pearlhash_target_format="jackpot"）。这一语义与公开 Pearl Stratum 协议说明一致，但仍须由 F2Pool 实际 Accepted share 验证；若出现低难度拒绝，优先检查该配置。

## 0% 开发者费

运行配置显式设置 pool_ids.donate = null，关闭矿工开发者捐赠挖矿时段。它不会取消 F2Pool 自身的矿池费。

## Windows 启动

首次运行前，确认旧 ForgeMiner 已停止。启动器会检测 forge.exe / mom.exe，发现已有矿工时直接退出，不会擅自结束现有进程，避免双重占用显卡。

**启动命令：**

    .\Start-PearlMiner.bat

默认不更改 GPU 功耗限制，先用于建立同条件算力基线。后续可选择：

    .\Start-PearlMiner.bat -PowerLimitW 220

该参数会请求 UAC 管理员权限，应用指定功耗上限，并在矿工退出后恢复原功耗上限。220W 只是待测档位，不代表已经证明它是最佳值；不要在基线测试前启用。

账户名放在本机 f2pool-account.txt。本机 proxy/（含私有代理节点配置）、third_party/（上游二进制）、logs/、账户文件和运行时配置均被 .gitignore 排除，不上传到 GitHub。

日志位置：logs/
- pearlminer-mom.log：GPU 引擎和本地算力
- f2pool-adapter.log：F2Pool 连接、任务、Accepted/Rejected 与响应延迟
- mihomo-pearlminer.*.log：独立代理进程日志

按 Ctrl+C 停止矿工，启动器会关闭本次启动的 adapter 和 Mihomo 实例。

## 测试与尚未验收项目

当前 Python 自动化测试覆盖协议字段映射、gzip 校验、提交字段裁剪、0% donation 配置和遥测；协议适配器也已通过真实 F2Pool authorize/job 端到端探测。

**尚未验收：**
- Mo-Miner 在 RTX 4070 Ti 上实际启动 PearlHash kernel 并稳定运行。
- 第一笔真实 GPU proof 被 F2Pool 接受，且账户页面确认记账。
- target_format="jackpot" 和 gzip proof codec 的 F2Pool 实际 share 验证。
- 本地算力与矿池算力的长时间窗口比率。
- 矿池侧 160 TH/s 目标。
- 不同功耗档位下的有效算力、板卡功耗、温度和效率对照。

在这些门槛通过前，不宣称已达到 160 TH/s，也不宣称已经超过 ForgeMiner。
