# RX 9070 XT 与 Strix Halo：两个较大视觉模型的 Windows 实测

实测日期：**2026-12-01**；回传复核与编辑：2026-12-02（Asia/Shanghai）。这是第 001 篇发布文的配套实测资料。

同一份 Windows 离线验证包在 **RX 9070 XT（gfx1201）与 Strix Halo 内置 Radeon 8060S（gfx1151）** 上完成 HIP 自定义计算，以及 ResNet-152 v2、YOLOX-X 的 FP32 推理。两份原始结果经独立导入和原始样本复算，均通过正确性与测量条件核对。**9070 XT 通过 USB4 显卡坞外接，两款 GPU 属于同一台主机，按先后顺序测试。**

## 环境与验证包

| 项目 | 实测配置 |
| --- | --- |
| 主机 | Ryzen AI Max+ PRO 395，16 核 / 32 线程，128 GiB 安装内存 |
| 系统与驱动 | Windows 11 专业版，Build 26300；两款 GPU 显示驱动均为 `32.0.32029.2010` |
| RX 9070 XT | `gfx1201`；UGREEN CM980 USB4 显卡坞；没有直插 PCIe 插槽的对照数据 |
| Strix Halo | 集成 Radeon 8060S，`gfx1151`；BIOS UMA 预留与 TDP 档位未记录 |
| 运行环境 | 随包 .NET 10.0.15；HIP / MIGraphX / HIP.Interop 1.0.0；ORT CPU 1.23.2 |
| 原生组合 | ROCm 10.1 用户态计算库，MIGraphX 2.18 Windows 项目构建，多架构设备 DLL |
| 功耗条件 | 接交流电、Windows 平衡方案；未锁时钟、温度或功耗 |

**本次使用独立构建的多架构验证包。** 原已发布 Windows MIGraphX Runtime 的设备代码针对 `gfx1100`；本包从同一 Windows 补丁源码重编设备 DLL，包含 `gfx1100/gfx1151/gfx1201`，并随包提供官方 ROCm 10.1 设备数据。不能用这次通过扩大原发布包的支持声明。完整文件清单与原生构建记录见[第十二轮](research/validation/round12/README.md)。

应用实际记录的 `amdhip64_7.dll` 文件版本为 `10.0.3684.0`，HIP C# 查询为 `7.16.26385`。独立枚举程序的查询原值为 `71726434`；该辅助进程没有 DLL 加载位置记录，不能把两种查询当成同一个版本。本文计算结论以应用进程的模块哈希为依据：两台设备共 **1,044 条模块记录**均匹配交付包。两种枚举与实际编译日志的设备名、架构和 PCI 标识一致。

## 模型与真实输入

| 模型 | 规模 | 输入与输出 |
| --- | --- | --- |
| ResNet-152 v2 | 约 6,000 万参数，约 242 MB FP32 ONNX | `N×3×224×224` → `N×1000` 分类分数 |
| YOLOX-X | 约 9,900 万参数，约 396 MB FP32 ONNX | `N×3×640×640` → `N×8400×85` 检测原始输出 |

使用公开训练权重与 NASA Eileen Collins 公有领域真实照片。ResNet 用短边 256、中心裁剪 224、RGB ImageNet 均值/标准差归一化；YOLOX 用 640、BGR 0–255、保持宽高比和 114 填充。batch=4 重复同一预处理张量，采用包内经过形状适配、训练权重不变的模型；原模型与副本的身份分别记录。

这组输入用于固定负载、数值与吞吐检查，不能据此报告 ImageNet Top-1、COCO mAP 或生产精度。公开来源可复制：

```text
ResNet-152 v2
https://github.com/onnx/models/tree/main/validated/vision/classification/resnet

YOLOX-X
https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0

NASA 照片（via scikit-image）
https://github.com/scikit-image/scikit-image/blob/v0.19.3/skimage/data/astronaut.png
```

## 自定义计算与模型正确性

C# 使用 HIPRTC 按真实架构、`-O2` 编译 VectorAdd，执行 65,539 个 FP32 元素，每次输出预填 NaN，验证非整线程块的尾部。两款 GPU 各运行三次，最大绝对误差均为 **0**；单次源码编译记录分别为 **676.63 ms / 321.82 ms**，不含后续内核运行。

模型每个 batch 先用独立 ORT CPU 进程生成参考。首次调用、10 次预热和30 次测量均执行逐元素比较：`abs(actual-reference) <= 0.001 + 0.001×abs(reference)`。所有正式进程通过；JSON 保存的是每个进程**最后一次输出的误差摘要**，并非所有执行误差的最大值。下表取相应 GPU 路径各三轮、共六条最终摘要的最大绝对误差：

| 模型 | Batch | 每次输出元素数 | 9070 XT | 8060S |
| --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 1,000 | 1.811981e-05 | 1.811981e-05 |
| ResNet-152 v2 | 4 | 4,000 | 2.193451e-05 | 2.479553e-05 |
| YOLOX-X | 1 | 714,000 | 7.510185e-05 | 9.310246e-05 |
| YOLOX-X | 4 | 2,856,000 | 7.629395e-05 | 6.610155e-05 |

所有摘要的超差与非有限元素均为 0。YOLOX-X 两款 GPU 的实际输出均为一个 `person`，分数约 **0.9506**；ResNet 实际第一预测为 `football helmet`，约 54.64%，原始 Top-5 全部保留，不按照片内容修改标签。

![9070 XT 的 YOLOX-X 实际 GPU 输出](research/validation/round13/received/figures/9070xt-yolox-x.png)

*NASA, via scikit-image。框由运行中的 C# 程序根据 GPU 输出绘制，置信阈值 0.30、NMS IoU 0.45；这是模型导出 PNG，不是桌面或终端截图。两份配图分别与各自封存 ZIP 的 Device I/O 输出字节一致。*

## 性能怎么测

- **共同计时范围**：已预处理的 FP32 主机 NCHW 输入 → 主机原始模型输出。包含相应传输、复制与同步，排除图片解码/缩放/归一化、编译、数值校验、检测框解码与 NMS。
- **CPU**：ORT CPU Run 并取出主机数组，图顺序执行，线程数为运行时默认值。
- **GPU Host I/O**：每次创建主机参数与映射，由 MIGraphX 管理传输，运行后同步并取主机数组。
- **GPU Device I/O**：预分配并复用 HIP 缓冲区与 Stream，每次上传、推理、接口所需 D2D 复制、回读并同步；不宣称零拷贝或纯 Kernel 性能。
- **采样**：GPU `fastMath=false`、`exhaustiveTune=false`。每条件三轮独立进程，每轮首次调用后预热10次、计时30次，三条路径按固定种子打乱顺序。共24条件、72正式进程、2,160样本，未剔除异常值。
- **统计**：每轮30样本的第15/29个值为P50/P95；吞吐为 `batch×30×1000/耗时总和(ms)`。下表分别取三轮统计量中位数；范围是三轮P50最小至最大，批延迟不能当作单张延迟。

CPU 是同一处理器在两次 GPU 测试时段分别取得的对照，不能当作两台不同 CPU。表中耗时与 W7900 / YOLOX Nano 那组包含前后处理的测量范围不同，不跨表计算加速比。

### RX 9070 XT（USB4 外接）

| 模型 | Batch | 路径 | P50 ms | P95 ms | 三轮 P50 范围 ms | 张/秒 |
| --- | --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | ORT CPU | 20.00 | 21.11 | 19.68–21.00 | 49.92 |
| ResNet-152 v2 | 1 | GPU Host I/O | 41.79 | 44.41 | 41.57–42.32 | 23.86 |
| ResNet-152 v2 | 1 | GPU Device I/O | 24.01 | 25.09 | 22.66–25.26 | 41.92 |
| ResNet-152 v2 | 4 | ORT CPU | 65.42 | 83.19 | 61.23–65.52 | 57.05 |
| ResNet-152 v2 | 4 | GPU Host I/O | 42.46 | 43.99 | 41.08–43.97 | 94.65 |
| ResNet-152 v2 | 4 | GPU Device I/O | 31.53 | 32.89 | 29.52–31.96 | 127.60 |
| YOLOX-X | 1 | ORT CPU | 310.00 | 318.42 | 305.53–311.69 | 3.23 |
| YOLOX-X | 1 | GPU Host I/O | 62.98 | 65.32 | 62.44–63.91 | 15.80 |
| YOLOX-X | 1 | GPU Device I/O | 48.06 | 49.04 | 46.75–48.28 | 20.76 |
| YOLOX-X | 4 | ORT CPU | 1102.54 | 1119.53 | 1101.92–1107.65 | 3.62 |
| YOLOX-X | 4 | GPU Host I/O | 148.14 | 159.55 | 147.85–150.55 | 26.55 |
| YOLOX-X | 4 | GPU Device I/O | 133.15 | 134.11 | 132.58–133.21 | 30.10 |

### Strix Halo / Radeon 8060S（集成）

| 模型 | Batch | 路径 | P50 ms | P95 ms | 三轮 P50 范围 ms | 张/秒 |
| --- | --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | ORT CPU | 20.66 | 22.08 | 19.92–21.18 | 48.23 |
| ResNet-152 v2 | 1 | GPU Host I/O | 37.09 | 38.52 | 36.23–37.09 | 27.16 |
| ResNet-152 v2 | 1 | GPU Device I/O | 17.45 | 19.69 | 17.10–19.37 | 56.94 |
| ResNet-152 v2 | 4 | ORT CPU | 66.68 | 82.79 | 63.07–66.91 | 55.79 |
| ResNet-152 v2 | 4 | GPU Host I/O | 48.97 | 51.90 | 48.85–50.18 | 81.49 |
| ResNet-152 v2 | 4 | GPU Device I/O | 36.84 | 40.01 | 35.64–37.40 | 107.08 |
| YOLOX-X | 1 | ORT CPU | 308.82 | 320.47 | 306.39–311.18 | 3.23 |
| YOLOX-X | 1 | GPU Host I/O | 66.13 | 70.69 | 65.07–68.05 | 15.02 |
| YOLOX-X | 1 | GPU Device I/O | 49.13 | 52.69 | 47.64–52.31 | 20.42 |
| YOLOX-X | 4 | ORT CPU | 1112.53 | 1124.34 | 1108.94–1113.22 | 3.60 |
| YOLOX-X | 4 | GPU Host I/O | 176.29 | 195.20 | 170.89–182.35 | 22.30 |
| YOLOX-X | 4 | GPU Device I/O | 155.26 | 174.52 | 153.90–168.80 | 25.16 |

### 性能图与启动成本

![从原始样本复算的两款 GPU 对照](research/validation/round13/performance.png)

*柱高为三轮统计量中位数，误差线为三轮观察到的最小值至最大值，不是置信区间。图由 matplotlib 根据独立复算结果生成；[绘图源码](research/plot-device-returns.py)、[CSV](research/validation/round13/summary.csv)与[计算结果](research/validation/round13/recomputed.json)均保留。这是统计图，不是实机截图。*

Device I/O 的初始化与初始化后的首次推理另计，取三轮中位数：

| 模型 | Batch | 9070 XT 初始化 s | 首次推理 ms | 8060S 初始化 s | 首次推理 ms |
| --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 67.66 | 84.57 | 66.78 | 146.09 |
| ResNet-152 v2 | 4 | 74.81 | 88.48 | 68.29 | 139.08 |
| YOLOX-X | 1 | 57.44 | 84.50 | 45.56 | 82.67 |
| YOLOX-X | 4 | 72.79 | 170.94 | 65.63 | 186.99 |

进程间共享包内缓存，未清驱动/系统缓存。这些中位数不能称为干净冷启动；原始逐轮数据也保留首次较慢进程，例如9070 XT的ResNet batch=1 Device初始化首轮为184.38秒。长驻应用应复用已编译程序，低频调用需计入启动。

## 结果说明与原始证据

- **YOLOX-X**：两款 GPU 的 Device I/O 单张P50约48–49ms，各自CPU约309–310ms；batch=4吞吐为30.10/25.16张/秒。9070 XT和8060S的单张三轮范围有重叠，不据此排硬件强弱。
- **ResNet-152**：9070 XT 单张Device P50为24.01ms，同期CPU20.00ms；8060S为17.45ms，同期CPU20.66ms。batch=4时Device吞吐升至127.60/107.08张/秒，同期CPU57.05/55.79张/秒。单张响应与批量吞吐应分别衡量。
- **条件边界**：这是同一主机、USB4外接与集成GPU、顺序运行的具体结果；没有直插对照、功耗锁定、冷缓存、峰值显存或业务精度。HIP报告内存不能当成独立显存峰值或BIOS UMA预留。

两份原始ZIP、操作者备注、返回资料原文与独立导入核对均归档于[第十三轮](research/validation/round13/README.md)。接收后只做离线检查，没有在本窗口重新连接目标设备运行。操作者注明为按用户要求自动执行，不能将其写成独立人类试用。每款设备43个子进程均正常退出、无超时；完整封存日志中stderr均为空。既有各轮原生错误和失败仍按原日期保留。

```text
交付运行包 SHA256
9de9ca7b549609945a2050be99ab1c1b60089eb14def9277a3421b825016f74b

9070 XT 原始结果 SHA256
8ca17f5560aba992079d0113d29dd4d2fe7ec6e2612d26d8af913bef12a44629

Strix Halo 原始结果 SHA256
1d8defb100c109eb23acf37f3a2a640ccc97bcdc6a5452d1ef93ed8ebcdad7bc
```
