# ForgeMiner F2Pool 抓包启动器

## 文件用途
Start-PEARL-Capture.ps1 是临时抓包启动器，不替换日常挖矿启动器。它保留 ForgeMiner 2.1.2、鱼池账号、矿工名 rig4070ti 和原脚本的 190W 参数，但将矿池入口改为本机 TCP 抓包代理 127.0.0.1:15500。它不会启动 Mihomo，也不会向 ForgeMiner 传入 --proxy。

## 放置位置
把此文件下载到原来的一键挖矿包根目录，也就是与 Start-PEARL-Mining.ps1、f2pool-account.txt 同一目录。不要覆盖或删除原文件。

## 操作顺序
1. 在 PearlMiner\tools 目录打开 PowerShell，运行 python .\stratum_capture_proxy.py，保持窗口开启。
2. 在原一键挖矿包根目录运行：
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Start-PEARL-Capture.ps1"
3. 等待 ForgeMiner 显示连接、new job 和 share 响应。抓包完成后，在矿工窗口按 Ctrl+C。
4. 回到 Python 代理窗口按 Ctrl+C。
5. 把 PearlMiner\tools\f2pool-stratum-redacted.jsonl 和 logs\pearl-capture-*.log 发回分析。

## 注意
- 这是一次性的协议采集流程，不是新的日常挖矿方案。
- 中继进程直接连接 pearl.f2pool.com:5500，运行时必须确保该进程本身可以直连矿池。当前抓包代理不通过 Mihomo 转发。
- 原始 Start-PEARL-Mining.ps1 保持不变；抓包完成后继续用原来的 BAT/PS1 正常启动。
