# 在 Windows 上用 C# 调用 HIP：RX 9070 XT 与 Strix Halo 实机验证

2026 年 12 月 1 日 · Windows x64 · HIP 与 MIGraphX C# API 1.0.0

**同一份 Win64 离线验证包在 Radeon RX 9070 XT（gfx1201）和 Strix Halo 内置 Radeon 8060S（gfx1151）上均通过。** C# 应用在两款 GPU 上分别完成了两类工作：通过 HIPRTC 针对实际架构编译并运行向量加法内核，以及通过 MIGraphX 编译 ONNX 模型并完成 FP32 分类和检测。每款 GPU 的三次向量加法结果均与参考值完全一致，两种 GPU I/O 路径的模型输出也均通过了与 CPU 参考的逐元素比较。

## 1. 一览：从单张延迟到批量吞吐

下表采用 MIGraphX **Device I/O**。batch 1 的 P50 表示一张图像从主机输入到主机取得模型输出所经历的中位时间。batch 4 的吞吐表示连续串行处理四张一批时，每秒完成的图像数。

| 模型与指标 | RX 9070 XT（USB4 外接） | Radeon 8060S（集成） |
| --- | --- | --- |
| ResNet-152 v2 · batch 1 P50 延迟 | 24.01 ms | 17.45 ms |
| ResNet-152 v2 · batch 4 吞吐 | 127.60 张/秒 | 107.08 张/秒 |
| YOLOX-X · batch 1 P50 延迟 | 48.06 ms | 49.13 ms |
| YOLOX-X · batch 4 吞吐 | 30.10 张/秒 | 25.16 张/秒 |

**怎样读这些结果。** 在这两款模型、两种 batch 和两款 GPU 的八个组合中，Device I/O 的 P50 均低于同条件下的 Host I/O。例如 RX 9070 XT 上的 ResNet-152 v2（batch 1），Host I/O 为 41.79 ms，Device I/O 为 24.01 ms，同机 ORT CPU 为 20.00 ms。换成 batch 4 后，三者的串行吞吐分别为 94.65、127.60 和 57.05 张/秒。对 C# 应用开发者而言，单张响应时间和批量处理能力值得分别衡量。

YOLOX-X 在 batch 1 时，两款 GPU 的 Device I/O P50 接近。外接卡三轮 P50 的范围为 46.75–48.28 ms，核显为 47.64–52.31 ms，两者有重叠。到了 batch 4，外接卡测得 30.10 张/秒，核显测得 25.16 张/秒。这些数字描述各自的整机配置，包含传输与同步。

## 2. 实测硬件与软件

| 项目 | 实测配置 |
|---|---|
| 主机与系统 | Ryzen AI Max+ PRO 395，128 GiB 安装内存，Windows 11 Pro（Build 26300）。接交流电，Windows 平衡电源方案，两款 GPU 依次测试。 |
| 独立 GPU | AMD Radeon RX 9070 XT，目标架构 `gfx1201`，经 UGREEN CM980 USB4 显卡坞外接。文中该卡的性能均对应此外接配置。 |
| 集成 GPU | AMD Radeon 8060S，目标架构 `gfx1151`，集成于 Strix Halo，与 CPU 共享系统内存。BIOS UMA 预留和平台 TDP 档位未记录。 |
| 驱动与 HIP | 两款 GPU 的 Windows 显示驱动均为 `32.0.32029.2010`。验证应用加载随包 `amdhip64_7.dll`（文件版本 `10.0.3684.0`），C# HIP 运行时查询返回 `7.16.26385`。 |
| 托管组件 | .NET 10.0.15。HIP C# API、MIGraphX C# API、MIGraphX HIP Interop 均为 1.0.0。ONNX Runtime CPU 1.23.2。 |
| 原生组件 | 2026-11-30 Win64 离线包，ROCm 用户态计算组件 10.1.0，项目定制的 MIGraphX 2.18 Windows 构建。包内设备库包含此次实测的两种架构。 |

HIP C# 绑定负责设备选择、显存操作和内核调用。模型实验中，MIGraphX C# 绑定负责解析 ONNX、编译计算图和运行推理，HIP Interop 将应用管理的 HIP 缓冲区交给 MIGraphX。验证结果对应这一套具体的托管与原生组件组合。[HIP C# API 项目](https://github.com/guojin-yan/HIP-CSharp-API) · [MIGraphX C# API 项目](https://github.com/guojin-yan/MIGraphX-CSharp-API)

## 3. 从 C# 到 GPU：HIPRTC 与向量加法

应用查询所选 GPU 架构，以 `--offload-arch=<gfx>` 和 `-O2` 调用 HIPRTC，把内核源码编译为目标代码，然后加载模块并启动内核。每个线程块含 256 个线程，输入有 65,539 个 FP32 元素，最后一个线程块需处理边界。每次运行前将输出填为 NaN，运行后同步、读回，并逐元素与主机上计算的和比较。

| 设备 | 编译目标 | HIPRTC 编译用时¹ | 执行次数 | 各次最大绝对误差 |
| --- | --- | --- | --- | --- |
| RX 9070 XT（USB4 外接） | gfx1201 | 676.63 ms | 3 | 0 / 0 / 0 |
| Radeon 8060S（集成） | gfx1151 | 321.82 ms | 3 | 0 / 0 / 0 |

¹ 每个目标各记录了一次源码编译用时。内核启动、同步和结果校验发生在编译计时之后。

## 4. 模型输入、参考输出与正确性

两个模型都以同一张 NASA 宇航员照片作为输入。batch 4 将同一预处理张量复制四次，使用随包的 batch 4 形状适配模型，训练权重保持一致。

| 模型 | 输入（N 为批量大小） | 输出 | 预处理 |
|---|---|---|---|
| ResNet-152 v2 图像分类 | FP32，N × 3 × 224 × 224 | N × 1,000 个分类分数 | 短边缩放至 256，中心裁剪至 224 × 224，RGB 按 ImageNet 均值及标准差归一化。 |
| YOLOX-X 目标检测 | FP32，N × 3 × 640 × 640 | N × 8,400 × 85 个数值 | 保持宽高比缩放，按模型要求填充、转换为 BGR 并排列为 NCHW。检测框解码与 NMS 在模型输出后执行。 |

每款设备的每个模型和 batch 都先在单独的 ONNX Runtime CPU 进程中生成参考张量。各路径的首次调用、预热和正式测量均校验输出长度、有限性和逐元素误差。判据为 `abs(actual − reference) ≤ 0.001 + 0.001 × abs(reference)`。所有正式工作进程均通过。

下表取各模型、各 batch 下两种 GPU 路径各三轮的**最终输出误差摘要**，列出六条记录中最大的绝对误差。每个误差数值对应整批输出张量中误差最大的元素。各组记录中的超差与非有限元素数均为 0。

| 模型 | Batch | 每次比较元素数 | RX 9070 XT 最大绝对误差 | 8060S 最大绝对误差 |
| --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 1,000 | 1.812e-05 | 1.812e-05 |
| ResNet-152 v2 | 4 | 4,000 | 2.1935e-05 | 2.4796e-05 |
| YOLOX-X | 1 | 714,000 | 7.5102e-05 | 9.3102e-05 |
| YOLOX-X | 4 | 2,856,000 | 7.6294e-05 | 6.6102e-05 |

**一张真实图片的输出。** 在 batch 1 的 Device I/O 路径上，两款 GPU 的 ResNet 第一预测类别均为 `football helmet`，softmax 分数约 54.64%，第二项为 `crash helmet`，约 11.33%。YOLOX-X 均输出一个 `person` 框，分数约 0.9506。置信阈值为 0.30，NMS IoU 阈值为 0.45。单图展示的是模型的实际输出。ImageNet Top-1 准确率与 COCO mAP 需要相应的标注评测集。配图署名使用 **NASA, via scikit-image**。[照片来源](https://github.com/scikit-image/scikit-image/blob/v0.19.3/skimage/data/astronaut.png) · [ResNet 模型来源](https://github.com/onnx/models/tree/main/validated/vision/classification/resnet) · [YOLOX 模型来源](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0)

## 5. 性能测量方法

| 执行路径 | 单次计时所覆盖的工作 |
|---|---|
| ORT CPU | 同机 CPU 运行 ONNX Runtime，将输出取为主机数组。图顺序执行，算子内及算子间的线程数取运行时默认值。 |
| MIGraphX GPU Host I/O | C# 从主机张量创建参数与映射，MIGraphX 管理设备传输，运行模型后同步并将结果取为主机数组。 |
| MIGraphX GPU Device I/O | 在计时前分配并复用 HIP 缓冲区和 stream。每次上传输入、异步运行模型、执行接口所需的设备内输出复制、回读并同步，最后获得主机数组。 |

- **共同边界**　从已预处理的 FP32 主机张量开始，到获得主机输出为止。图像解码、缩放、归一化、模型编译、数值校验、检测框解码及 NMS 均在热态计时区间之外。GPU 编译设置为 `fastMath=false`、`exhaustiveTune=false`。
- **样本与次序**　每个条件开三个独立进程，每进程首次调用后预热 10 次，再串行计时 30 次。每轮三种路径采用固定种子打乱执行次序。同一台主机先测外接卡、再测核显，各自保留该时段的 CPU 对照。每个设备对应 12 个条件、36 个正式进程、1,080 个计时样本，两者合计 2,160 个。
- **统计方法**　每轮将 30 个样本升序排列，用第 15、29 个样本作为 P50、P95，保留全部样本。每轮吞吐为 `batch × 30 × 1000 / 30 次耗时总和（ms）`。下表分别取三轮 P50、P95、吞吐的中位数，并给出三轮 P50 的最小值至最大值。批延迟以每批计，吞吐以每秒处理的图片数计。

## 6. 完整热态实测数据

### RX 9070 XT（USB4 外接）

| 模型 | Batch | 路径 | P50（ms） | P95（ms） | 三轮 P50 范围（ms） | 吞吐（张/秒） |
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

### Radeon 8060S（集成）

| 模型 | Batch | 路径 | P50（ms） | P95（ms） | 三轮 P50 范围（ms） | 吞吐（张/秒） |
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

### 初始化与首次推理

首次运行模型时，C# 应用需要加载、解析 ONNX、针对 GPU 编译计算图并建立执行所需的对象。下表单列 Device I/O 路径的初始化用时和初始化后的首次推理延迟，均取三个独立进程的中位数。进程之间共享包内缓存，本次测量保留了系统和驱动缓存，因此这些数值对应本次运行的缓存状态。

| 模型 | Batch | 9070 XT 初始化（s） | 9070 XT 首次推理（ms） | 8060S 初始化（s） | 8060S 首次推理（ms） |
| --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 67.66 | 84.57 | 66.78 | 146.09 |
| ResNet-152 v2 | 4 | 74.81 | 88.48 | 68.29 | 139.08 |
| YOLOX-X | 1 | 57.44 | 84.50 | 45.56 | 82.67 |
| YOLOX-X | 4 | 72.79 | 170.94 | 65.63 | 186.99 |

## 7. 可直接使用的中英文正文与图注

**微信公众号正文**

在同一台 Windows 11 主机上，C# 应用通过 HIPRTC 为 Radeon RX 9070 XT 和 Strix Halo 内置 Radeon 8060S 分别编译并运行了向量加法内核，两款 GPU 的三次结果均与主机参考值完全一致。进一步使用 MIGraphX 运行 ResNet-152 v2 和 YOLOX-X 时，两种 GPU I/O 路径在 batch 1 和 4 下均通过逐元素数值校验。在显式管理设备缓冲区的 Device I/O 路径上，YOLOX-X 的单张 P50 延迟分别为 48.06 ms 和 49.13 ms，batch 4 吞吐分别为 30.10 和 25.16 张/秒。RX 9070 XT 通过 USB4 显卡坞连接。两款 GPU 的计时均包含输入传输、输出回读与同步。

**AMD Blog 正文**

On a Windows 11 system, a C# application used HIPRTC to compile and run a vector-add kernel on both a Radeon RX 9070 XT and the Radeon 8060S integrated into a Ryzen AI Max+ PRO 395 processor. All three runs on each GPU matched the host reference exactly. For ResNet-152 v2 and YOLOX-X, both MIGraphX GPU I/O paths matched an independent ONNX Runtime CPU reference within the specified element-wise tolerance at batch sizes 1 and 4. With explicit device buffers, YOLOX-X recorded batch-1 P50 latencies of 48.06 ms on the RX 9070 XT and 49.13 ms on the Radeon 8060S. At batch size 4, the two configurations sustained 30.10 and 25.16 images/s, respectively. The RX 9070 XT was connected through a UGREEN CM980 USB4 eGPU enclosure. Timing includes input and output transfers and synchronization.

**性能图图注（中 / 英）**

上排为 batch 1 的 P50 延迟，下排为 batch 4 的串行吞吐。柱高取三个独立进程的中位数，误差线为三轮实测最小值至最大值。CPU 柱表示同一主机在相应 GPU 测试时段取得的 ONNX Runtime 结果。

Top panels show batch-1 P50 latency. Bottom panels show batch-4 serial throughput. Bars show the median across three independent processes, and whiskers span the minimum and maximum. The CPU results were collected on the same processor during each GPU’s validation session.

**检测图图注（中 / 英）**

YOLOX-X 在宇航员照片上检测到一人，置信分数为 0.951。图中边框由 C# 程序根据 GPU 的实际输出绘制。原图署名为 NASA, via scikit-image。

YOLOX-X detected one person in the astronaut image with a score of 0.951. The C# application drew the bounding box from the GPU model output. Photo credit: NASA, via scikit-image.

## 8. 复现与原始数据定位

在已安装兼容 AMD 驱动的 Windows x64 主机上完整解压 2026-11-30 版离线包至英文短路径。要复现默认矩阵，从包根目录分别运行 `Start-9070XT.cmd` 和 `Start-StrixHalo.cmd`，待一个目标结束后再运行另一个。两个入口会按目标架构选择设备，保留各自独立的结果 ZIP。导入器已确认两份结果的文件哈希、原始包清单和正式测量资格。

下面的文件名可在相应设备的原始结果 ZIP 内定位。性能附表与误差表已经完整列在本文，阅读时无需打开附件。

| 文件 | 内容 |
|---|---|
| `summary.json`、`hip.json` | 实际选中的设备与架构、子进程退出状态、HIPRTC 编译和三次向量校验。 |
| `<model>-b<batch>-r<round>-<backend>.json` | 该进程的 30 个原始样本、初始化与首次推理时间、最终误差、模型与输入哈希、加载模块。例如 `yolox-x-b4-r1-gpu-device.json`。 |
| `resnet152-gpu-device/classification.json` | 单图 Top-5 标签、logit 和概率。 |
| `yolox-x-gpu-device/detections.png`、同目录 `detections.json` | 可配图的真实检测结果，以及对应的框坐标、标签与分数。 |
| `report.html`、`result-manifest.json` | 可浏览的单设备结果页，以及封包时记录的文件校验值。 |

**文件身份（SHA-256）**

| 文件 | SHA-256 |
| --- | --- |
| `ROCm-DeviceValidation-Win64-20261130.zip` | `9de9ca7b549609945a2050be99ab1c1b60089eb14def9277a3421b825016f74b` |
| `9070xt-20261201-172501-ff2973.zip` | `8ca17f5560aba992079d0113d29dd4d2fe7ec6e2612d26d8af913bef12a44629` |
| `strix-halo-20261201-180354-18e186.zip` | `1d8defb100c109eb23acf37f3a2a640ccc97bcdc6a5452d1ef93ed8ebcdad7bc` |
