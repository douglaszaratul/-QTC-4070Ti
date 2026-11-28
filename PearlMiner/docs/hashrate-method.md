# 本地算力与矿池算力：统一口径

本地 hashrate 通常是矿工根据内部工作计数推算的速率；矿池 hashrate 通常由有效提交、share difficulty 和统计时间窗估算。两者不是天然相同的测量量。

## 排查顺序

1. 确认本地数值代表完整 PearlHash attempts/s，而不是 Tensor Core 理论 MAC/s、部分 kernel 阶段吞吐或未经校准的换算值。
2. 确认矿池 share difficulty 的定义，以及一个有效 share 对应的工作量。
3. 使用同一时间窗对比 accepted work，并考虑矿池平滑/估算窗口。
4. 在矿工端计数 candidate、local verify pass、submitted、accepted、stale、rejected。
5. 将差异归因到 GPU 搜索、proof assembly、提交队列、网络延迟、旧 job、矿池估算口径之一。
6. 至少做多轮匹配的 60 分钟测试。

## 关键判断

如果 Accepted 接近 100%、Rejected/Stale 接近 0，但矿池估算长期低于本地显示值，不能简单断定是网络丢包或 GPU 无效工作。应先审计本地计数器的定义、share 难度换算和矿池估算窗口。

项目必须同时展示：

- Local raw work rate
- Local verified work rate
- Submitted proof rate
- Accepted work rate
- Pool estimated hashrate

只有定义统一后的有效工作率才用于矿工间性能比较。
