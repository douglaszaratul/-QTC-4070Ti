# F2Pool PRL 协议确认与脱敏抓包

## 为什么不能直接复用通用 PearlHash 握手

F2Pool 2026-11-25 官方 PRL 教程要求 six-pearl-miner 使用 --protocol f2pool。同一矿工对 Fortune Pool 又要求 --protocol fortune。这证明至少有按矿池选择的协议适配层。

本项目当前评估的 mo-miner 通用 PearlHash dialect 使用 subscribe + object-param authorize；目前没有证据证明它与 F2Pool 的 f2pool dialect 相同。不能把通用 protocol=pearlhash 配置标成 F2Pool 已验收。

参考：
- F2Pool 教程：https://f2pool.zendesk.com/hc/zh-cn/articles/59248379419417-PRL-Pearl-%E6%8C%96%E7%9F%BF%E6%95%99%E7%A8%8B
- six-pearl-miner README：https://github.com/6block/pearl-miner
- six-pearl-miner changelog：v0.1.6 在 2026-07-20 加入 --protocol f2pool。

six-pearl-miner 仓库当前可见内容主要是 README/CHANGELOG，未找到可审计的协议源文件或许可证文件；因此本项目不复制其二进制或代码，只把官方使用说明作为协议存在的证据。

## 从已在用的 ForgeMiner 捕获真实消息

新增 tools/stratum_capture_proxy.py：本地 TCP 中继，逐行转发 JSON-RPC，不修改矿池消息；日志只保存方法名、消息 ID、字段名、字段类型/长度及少数安全字段值。它会自动遮蔽账号、worker、密码、PlainProof，不记录原始报文。

1. 安装 Python 3.10+。
2. 在一个 PowerShell 窗口运行：

   python tools/stratum_capture_proxy.py

3. 将 ForgeMiner 的矿池地址临时改为：

   stratum+tcp://127.0.0.1:15500

   账号、worker 和算法仍保持原样。
4. 运行 ForgeMiner，等它完成连接、收到 job，最好再等到至少一次 share response。
5. 停止 ForgeMiner，再按 Ctrl+C 停止代理。
6. 查看 f2pool-stratum-redacted.jsonl。该日志不包含原始账号、密码或 proof 内容，可用于实现并测试 F2Pool adapter。
7. 运行 `python tools/stratum_replay.py f2pool-stratum-redacted.jsonl`，生成请求/响应关联、authorize 结果、share ACK、notify 字段结构和未响应请求报告。

代理只绑定 loopback，默认转发到 pearl.f2pool.com:5500。不要把监听地址改为公网网卡。

## 验证目标

- 客户端首条消息和 F2Pool 首条响应的准确结构。
- authorize 的 params 形态和成功 ACK。
- notify/job 的字段名、类型、证书版本、target/difficulty 语义。
- submit 的字段名、proof encoding 和 ACK/error。
- job 更新、stale share、断线重连。
- 每种消息均能在本地 fixture 中回放测试。

只有在 F2Pool 实际返回 authorize 成功并接受至少一个有效 share 后，才把 adapter 标为可用。
