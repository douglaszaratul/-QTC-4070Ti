# PearlMiner 遥测事件格式

每行一个 JSON object，写入 `logs/telemetry.jsonl`。所有时间使用 UTC ISO-8601；所有计数器在进程启动后单调递增，重启时通过 `session_id` 区分。

## 事件示例

```json
{"ts":"2026-11-28T12:00:00Z","session_id":"uuid","event":"sample","device":"NVIDIA GeForce RTX 4070 Ti","cert_version":3,"job_id":"job-123","local_attempts_total":100000,"candidate_proofs_total":3,"local_verify_ok_total":3,"submitted_total":3,"accepted_total":3,"rejected_total":0,"stale_total":0,"gpu_power_w":260,"gpu_temp_c":78,"local_rate_th_s":160.0,"pool_rate_th_s":136.0,"pool_window_s":900}
{"ts":"2026-11-28T12:00:10Z","session_id":"uuid","event":"share_result","job_id":"job-123","share_id":"submit-42","share_difficulty":1000000,"result":"accepted","latency_ms":280}
```

## 计数器语义

| 字段 | 定义 |
|---|---|
| local_attempts_total | 完成的完整 PearlHash search attempts，不是 MAC/s |
| candidate_proofs_total | GPU 搜索命中的候选 proof 数 |
| local_verify_ok_total | 本地 verifier 验证通过的候选数 |
| submitted_total | 发出 mining.submit 的次数 |
| accepted_total | 矿池明确 ACK accepted 的次数 |
| rejected_total | 矿池明确拒绝的次数（不含 stale） |
| stale_total | 矿池明确判定 stale/expired 的次数 |
| share_difficulty | 该 share 被矿池接受/判定时使用的 difficulty；必须保留原始数值 |
| local_rate_th_s | 矿工根据完整 attempts 推算的速率，并在配置中说明换算口径 |
| pool_rate_th_s | 矿池页面显示的估算值，附带 pool_window_s |

## 必须遵守

- 不能仅以 accepted share 数量比较不同 difficulty 的矿工。
- 不能将本地 GEMM MAC/s 直接标成 TH/s。
- share_difficulty 的换算成有效工作量需要矿池/算法定义；在未确认前只累计原始 difficulty 加权值，不伪造 TH/s。
- 每次 job 切换、difficulty 改变、断线、重连和 submit ack/reject 都要写事件。
- 将本地 rate 与 pool rate 画在同一图时，必须显示两者各自定义和时间窗。
