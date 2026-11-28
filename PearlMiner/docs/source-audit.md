# Pearl 源码与协议审计

审计日期：2026-11-28

## 官方 Pearl

仓库：https://github.com/pearl-research-labs/pearl

重点目录：

- `zk-pow/`：证明电路、验证和证书版本相关实现。
- `py-pearl-mining/`：CPU 参考搜索、证明数据结构、序列化与验证绑定。
- `miner/pearl-gateway/`：矿池/节点网关和 Stratum V1 客户端。
- `miner/pearl-gemm/`：NoisyGEMM GPU 计算路径。

官方 Python mining README 明确说明 CPU `mine()` 只是朴素参考实现，不适合生产挖矿；生产矿工在 GPU 上搜索矩阵解，再构造 PlainProof。官方矿工目录现有公开测试对 GPU 架构有 SM90（H100/H200）限制，不能直接认定适用于 RTX 4070 Ti。

## 第三方 PrimeAI-Foundation/Pearl-Miner

仓库：https://github.com/PrimeAI-Foundation/Pearl-Miner

README 描述 INT8 Tensor Core 融合计算路径，并宣称支持 Ampere/Ada；但其目标池配置与 F2Pool 不可直接等同。

其自定义 Pascal Pearl Miner License 对开发者费和衍生版本分发有限制：个人非商业自用关闭费用的豁免，不等于允许公开分发修改版。本项目不复制该仓库代码，避免许可证冲突。

## 独立实现参考：IAminer

仓库：https://github.com/BigShoots/IAminer

其 PearlHash 文件注释给出工作链路的高层描述：counter RNG、keyed-BLAKE3 commitment、稀疏低秩噪声、INT8 GEMM、transcript fold、jackpot/target 检查。该项目标注 GPLv3。本项目只将其作为独立算法研究线索，不直接移植其源代码；如未来确需复用，必须先做 GPL 合规决策。

## Stratum 协议

官方 gateway 的 `pool_stratum_client.py` 展示 Stratum V1 典型生命周期：

1. `mining.subscribe`
2. `mining.authorize`
3. 接收 `mining.set_difficulty`
4. 接收 `mining.notify`
5. 使用 `mining.submit` 提交证明数据

但官方 gateway 客户端不等于 F2Pool 端点的完整协议规范。实现 F2Pool adapter 前，必须以 F2Pool 实际矿工通信记录和官方 PRL 教程验证字段顺序、proof payload、认证方式、难度语义及错误码。

## F2Pool

PRL 端点：`stratum+tcp://pearl.f2pool.com:5500`

官方教程：https://f2pool.zendesk.com/hc/zh-cn/articles/59248379419417-PRL-Pearl-%E6%8C%96%E7%9F%BF%E6%95%99%E7%A8%8B

费率/起付额页面：https://f2pool.zendesk.com/hc/zh-cn/articles/360058887912-f2pool%E5%90%84%E5%B8%81%E7%A7%8D%E7%9F%BF%E6%B1%A0%E4%BF%A1%E6%81%AF-%E8%B5%B7%E4%BB%98%E9%87%91%E9%A2%9D%E5%92%8C%E8%B4%B9%E7%8E%87

矿池费由矿池规则决定；本项目的 0% 指自研矿工不收开发者费，并不代表矿池免手续费。

## 共识版本风险

Pearl 主网证书版本持续演进。V3 salted-seed upgrade guide 指出证书版本必须来自 job/template 的 `requiredcertversion`，并按版本选择 seed derivation。官方代码目前还包含 V4/FP8 路径。不得将版本硬编码为 V2 或 V3；每个 job 都要携带版本，并对照当前主网规则和官方测试向量验证。


## F2Pool 专用协议与可审计性

F2Pool 2026-11-25 PRL 教程列出 six-pearl-miner，并要求启动时指定 `--protocol f2pool`。6block 的 CHANGELOG 记载该选项于 v0.1.6（2026-07-20）加入；同一软件连接 Fortune Pool 则使用 `--protocol fortune`。因此不同矿池存在专用 dialect，不能默认套用通用 PearlHash handshake。

公开的 6block/pearl-miner 仓库快照中可见 README 和 CHANGELOG，但未找到可审计的协议源文件或许可证文件。项目不复制其二进制或代码，仅把公开文档作为“F2Pool 有专用协议模式”的证据。

为取得真实 wire schema，新增 `tools/stratum_capture_proxy.py`。它在本机 loopback 监听并原样转发 ForgeMiner 到 F2Pool 的 TCP JSON-lines，同时只记录脱敏后的方法、字段名、类型和长度。账号、worker、密码、PlainProof 不写入日志。捕获结果将作为 F2Pool adapter 的协议 fixture 来源。
