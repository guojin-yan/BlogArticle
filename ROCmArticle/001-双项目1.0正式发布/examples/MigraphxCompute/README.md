# MigraphxCompute：固定 ONNX 的 MIGraphX 验证样例

这个样例消费正式版 C# 包，使用随文生成的 `affine-relu.onnx` 验证一条可复现的非平凡计算路径：

`float32[64,64] → max(0, x × 0.5 + 0.25)`

程序同时比较独立 C# 公式、ONNX Runtime CPU、MIGraphX 主机输入输出和 HIP 联合设备路径的 4,096 个输出。默认容差是 `0.001 + 0.001 × abs(CPU参考)`。先按[配套说明](../../05-上手与验证.md)配置当前终端的原生环境，再从本示例目录运行；模型生成器只使用 Python 标准库：

```powershell
python generate-model.py
dotnet run -c Release -- --mode verify
dotnet run -c Release -- --mode trace
dotnet run -c Release -- --mode doctor
```

从文章仓库根目录执行时，也可以使用：

```powershell
pwsh -File './ROCmArticle/001-双项目1.0正式发布/examples/run-windows.ps1' -Mode trace
```

包装脚本默认读取 `HIP_PATH`；未配置时会提示输入自己的 ROCm 10.1 HIP 安装目录，也可用 `-HipRoot` 显式指定。

`trace` 输出 MIGraphX 的执行记录和 HIP 同步信息；它用于确认固定模型走过 GPU 执行路径，不是独立硬件 Profiler 的逐 Kernel 时间线。`benchmark` 的计时边界包含程序运行、设备拷贝和同步，不能直接当成单个 Kernel 时间。

`matmul-relu.onnx` 的旧编译故障已于 2026-11-21 定位到本机 Windows hipBLASLt 设备库路径分隔符。请通过修正后的 `run-windows.ps1` 配置环境；`-HipRoot` 输入正、反斜杠均已实跑通过 4,096 元素 CPU/Host GPU/联合 GPU 对照。手动配置时，`HIPBLASLT_TENSILE_LIBPATH` 使用 Windows 反斜杠路径。旧失败与本轮成功证据见[第五轮记录](../../research/validation/round5/README.md)。

## 第二轮新增模式

| 模式 | 用途与参数 |
| --- | --- |
| `doctor` | 非破坏性预检；完整系统清单请使用上级包装脚本 `-CheckOnly` |
| `ablation` | `--model PATH --seed 20261121`；CPU、Host 新建、Host 固定输入复用、Device+CPU、完整 HIP 五路随机交错测量 |
| `detect` | `--model PATH --image PATH`；真实图片预处理、GPU、YOLOX 解码/NMS、PNG/JSON/HTML 导出 |
| `cache` | `--model PATH --cache ASCII_PATH --cache-kind parsed`；显式缓存、保存/加载、重新编译与 CPU 校验 |

所有模式均可传 `--output PATH`；输入/输出参数是键值对。`detect` 固定为 YOLOX Nano 416、COCO 80 类 raw 输出，不是任意 ONNX 检测器。Host 参数深拷贝且无原地更新接口，复用组仅固定输入重放。`cache-kind compiled` 当前是失败复现分支，默认 `parsed`。

可复制的照片下载/hash检查、缓存三进程命令、五轮入口和许可见[上级说明](../README.md)。Nano 的 `benchmark` 三路径与 `ablation` 五路径属于[历史实验](../../research/issue-2-修订说明.md)；当前正文的三款 GPU 性能表统一采用 ResNet-152 v2 与 YOLOX-X，见[完整实测](../../06-9070XT与StrixHalo实测.md)。两组计时范围不同，不混算加速比。
