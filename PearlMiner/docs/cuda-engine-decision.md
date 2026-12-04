# CUDA / PearlHash 引擎路线（2026-11-28）

## 当前结论

不从零重写 GEMM 内核。固定审计并接入上游 `MoneroOcean/mo-miner`：

- Commit：`d6d4d7de10ac7cc80455d928e66bccdc807bd048`
- package version：`0.9.7`
- License：GPL-3.0-or-later
- Windows + NVIDIA + PearlHash：上游 GPU 配置列为 `native` backend
- Windows CUDA 编译配置默认单一 `nvidia_gpu_sm_80` PTX image；源码注释说明此 PTX 可由驱动 JIT 到 Ampere/Ada/Hopper，包括 SM 8.9。

注意：这里的 `native` 是上游按算法路由的 native PearlHash backend，不等于整个程序只用纯 CUDA C++；构建系统仍包含 SYCL/DPC++/CUDA 相关组件。旧版 `build-sycl-cuda-win.ps1` 是构建 worker/runtime 的一部分，不能当成完整矿工构建流程。

## 参数与性能

当前 GPU-CONFIG 中 Windows NVIDIA PearlHash 参数为 M=65536, N=65536, K=4096, rank=256。运行时自动配置和实际 job shape 可能影响最终参数；不得把旧版本的 131072x524288x8192/rank128 固定到新版本。

上游 README 当前列出 RTX 5060 Ti 的 PearlHash Windows 数据，并说明与 BZMiner 100.52 对照。该数据不是 RTX 4070 Ti 的实测，不能据此承诺超过 ForgeMiner。

## 接入方式

本项目不复制上游代码，使用固定 commit 的 source checkout：
`third_party/mo-miner`。

构建通过上游当前 `npm run dev` / Windows native multicompiler 流程完成。不要再使用早期自制的旧版 bootstrap 脚本构建单个 SYCL DLL 并误认为完整程序已经生成。

## 许可证与开发者费

上游采用 GPL-3.0-or-later。分发集成版本时必须满足 GPL 对应源码、版权、许可证和构建信息义务。GPL 不要求开发者费；本项目配置显式关闭上游 donation mining。F2Pool 自身手续费不因此改变。

## 验收顺序

1. 固定源码 commit 和依赖版本。
2. Windows x64 编译并确认 NVIDIA 设备识别为 RTX 4070 Ti。
3. 执行上游 PearlHash GPU correctness / proof 路径。
4. 连接 F2Pool，确认实际握手和 Accepted share。
5. 统一算法版本、job shape、功耗、温度和测量窗口，与 ForgeMiner 做对照。
6. 再优化 kernel 参数、任务并行度和独立代理。

没有用户主机的 GPU/驱动/工具链环境，本项目不能远程替用户执行 GPU 编译或性能实测。
