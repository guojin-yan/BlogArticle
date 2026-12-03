# W7900、RX 9070 XT 与 Strix Halo：三款 GPU 的大模型实测

实测日期：**2026-12-01（9070 XT / 8060S）和 2026-12-02（W7900）**。本页沿用原双设备资料文件名，新增本机五轮，原始双设备记录仍按当时日期保存。正文 v17 的性能对照统一采用两个较大视觉模型；2026-12-03 仅复核细节并补充说明，实测日期和原始数据不变。

## 三款 GPU、两个主机环境

使用同一份2026-11-30离线验证包、C# API1.0.0、ROCm10.1计算库、MIGraphX2.18多架构设备DLL、ORT CPU1.23.2、自包含.NET10.0.15。模型、输入与全部固定文件清单一致，独立核对见[第十四轮](research/validation/round14/README.md)。

| GPU | 主机 / 连接 | 轮次 | 系统 / 显示驱动 |
| --- | --- | --- | --- |
| Radeon PRO W7900 / gfx1100 | Ryzen 9 5900XT / 32 GiB 本机工作站 / PCIe，链路宽度与速率未测 | 5 | Microsoft Windows 11 专业版 Build 26300 / 32.0.21030.2001 |
| RX 9070 XT / gfx1201 | Ryzen AI Max+ PRO 395 / 128 GiB / UGREEN CM980 USB4 显卡坞 | 3 | Microsoft Windows 11 专业版 Build 26300 / 32.0.32029.2010 |
| Radeon 8060S / gfx1151 | 同一 Max+ PRO 395 / 128 GiB / Strix Halo 集成 GPU | 3 | Microsoft Windows 11 专业版 Build 26300 / 32.0.32029.2010 |

9070XT与8060S属于同一台128GiB主机，先后运行；W7900来自另一台5900XT工作站。CPU、驱动、连接方式和轮数均有区别，**比较的是具体整机运行效果，不能当成控制变量一致的GPU性能排名**。CPU结果只对应各自测试时段的处理器，不跨主机归为同一CPU基线。所有缓存保留、未锁时钟/功耗，8060S的BIOS UMA预留和TDP档位未知。

本次多架构验证DLL包含gfx1100/gfx1151/gfx1201，与原已发布gfx1100 Runtime身份不同；实测通过不扩张原发布包支持声明。[第十二轮](research/validation/round12/README.md)保留原生构建、实际架构标记及交付清单。

## 大模型与输入

| 模型 | 规模 / 任务 | 输入 → 输出 |
| --- | --- | --- |
| ResNet-152 v2 | 约6,000万参数；分类 | `N×3×224×224` → `N×1000` |
| YOLOX-X | 约9,900万参数；检测 | `N×3×640×640` → `N×8400×85` |

使用公开训练权重与NASA Eileen Collins公有领域真实照片。ResNet采用短边256、中心裁剪224、RGB ImageNet均值/标准差；YOLOX采用640、BGR0–255、保持宽高比和114填充。batch4重复同图，使用包内训练权重不变的形状适配模型。三款GPU对应的每个模型/batch的ONNX SHA256、预处理张量SHA256均一致。

这不是ImageNet/COCO标注评测集，不据此报告分类准确率、mAP或生产精度。来源可复制：

```text
ResNet-152 v2
https://github.com/onnx/models/tree/main/validated/vision/classification/resnet

YOLOX-X
https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0

NASA 照片（via scikit-image）
https://github.com/scikit-image/scikit-image/blob/v0.19.3/skimage/data/astronaut.png
```

## HIP 与模型正确性

三款GPU均由HIPRTC针对实际架构编译VectorAdd，输出预填NaN，每次计算65,539个FP32元素，各运行三次，最大绝对误差全部为0。源码编译单次用时分别为：

| GPU | 编译目标 | 编译 ms | 三次最大绝对误差 |
| --- | --- | --- | --- |
| W7900 | gfx1100 | 82.50 | 0 / 0 / 0 |
| 9070 XT | gfx1201 | 676.63 | 0 / 0 / 0 |
| 8060S | gfx1151 | 321.82 | 0 / 0 / 0 |

模型每个batch先以独立ORT CPU进程生成参考，首次执行、预热和每次测量均按 `abs(actual-reference) <= 0.001 + 0.001×abs(reference)` 核对完整输出；全部正式进程通过。JSON保存每个进程最后一次输出的误差摘要，不是全部执行的误差最大值。下表取各组全部GPU轮次最后摘要的最大绝对误差：

| 模型 | Batch | 每次输出元素 | W7900 | 9070 XT | 8060S |
| --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 1,000 | 1.192093e-05 | 1.811981e-05 | 1.811981e-05 |
| ResNet-152 v2 | 4 | 4,000 | 1.621246e-05 | 2.193451e-05 | 2.479553e-05 |
| YOLOX-X | 1 | 714,000 | 0.0001060963 | 7.510185e-05 | 9.310246e-05 |
| YOLOX-X | 4 | 2,856,000 | 0.0001120567 | 7.629395e-05 | 6.610155e-05 |

上述摘要的超差与非有限元素数均为0。真实照片只是演示：YOLOX-X输出person框，ResNet第一预测为football helmet；实际标签与分数全部保留，不手工改正预测。下图来自本轮W7900最后一轮的真实Device I/O输出：

![W7900 的 YOLOX-X 实际输出](research/validation/round14/local/detections.png)

*NASA, via scikit-image。框由C#根据GPU实际输出绘制，置信阈值0.30、NMS IoU0.45。这是程序导出PNG，不是桌面/终端截图；语义输出目录逐轮覆盖，原始逐轮数值和日志仍全保留。另两款GPU的原图见[第十三轮](research/validation/round13/README.md)。*

## 测量边界与统计

- **共同范围**：预处理后的FP32主机NCHW输入到主机原始输出，包含相应传输、复制与同步，排除图片解码、缩放、归一化、编译、数值检查、框解码及NMS。
- **CPU**：ORT CPU Run及主机输出数组，顺序执行图，线程数取运行时默认值。
- **GPU Host I/O**：逐次创建主机参数/映射，由MIGraphX管理传输，运行、同步并读取主机数组。
- **GPU Device I/O**：预分配HIP缓冲区与Stream；逐次上传、推理、接口所需D2D输出复制、回读并同步。不宣称纯Kernel或零拷贝性能。
- **轮次**：W7900五轮，9070XT/8060S各三轮；每个模型/batch/路径每轮独立进程，先首次调用、10次预热、30次测量。三路径顺序按固定种子随机化，不剔除任何样本。
- **统计**：每轮30样本的第15、29个升序值为P50/P95；吞吐为 `batch×30×1000/耗时总和(ms)`。表中分别取全部轮次统计量中位数；各轮P50范围是观察到的最小至最大，不是置信区间。

GPU均为FP32，`fastMath=false`、`exhaustiveTune=false`。共36条件、132正式进程、3,960计时样本；本机新增60进程/1,800样本，另两款原有72进程/2,160样本全部沿用，未将三轮改称五轮。batch4批延迟不能当作单张延迟，吞吐也不等于完整应用FPS。

### 本机 W7900：五轮大模型对照

| 模型 | Batch | 路径 | P50 ms | P95 ms | 各轮 P50 范围 ms | 张/秒 |
| --- | --- | --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | ORT CPU | 36.05 | 38.00 | 35.24–38.15 | 27.76 |
| ResNet-152 v2 | 1 | GPU Host I/O | 20.63 | 21.85 | 20.46–22.34 | 48.29 |
| ResNet-152 v2 | 1 | GPU Device I/O | 13.41 | 14.50 | 11.75–14.40 | 74.40 |
| ResNet-152 v2 | 4 | ORT CPU | 110.56 | 116.50 | 108.94–111.07 | 36.34 |
| ResNet-152 v2 | 4 | GPU Host I/O | 26.85 | 28.92 | 25.39–27.30 | 150.03 |
| ResNet-152 v2 | 4 | GPU Device I/O | 13.52 | 14.01 | 12.67–14.16 | 297.70 |
| YOLOX-X | 1 | ORT CPU | 391.39 | 409.72 | 390.50–395.48 | 2.56 |
| YOLOX-X | 1 | GPU Host I/O | 37.52 | 40.62 | 37.18–37.81 | 26.63 |
| YOLOX-X | 1 | GPU Device I/O | 24.28 | 24.98 | 23.92–25.08 | 41.45 |
| YOLOX-X | 4 | ORT CPU | 1715.60 | 1799.58 | 1707.87–1765.03 | 2.33 |
| YOLOX-X | 4 | GPU Host I/O | 84.76 | 94.41 | 83.68–90.57 | 46.12 |
| YOLOX-X | 4 | GPU Device I/O | 67.62 | 68.31 | 67.35–68.08 | 59.31 |

### RX 9070 XT：USB4 外接，三轮

| 模型 | Batch | 路径 | P50 ms | P95 ms | 各轮 P50 范围 ms | 张/秒 |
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

### Strix Halo / 8060S：集成，三轮

| 模型 | Batch | 路径 | P50 ms | P95 ms | 各轮 P50 范围 ms | 张/秒 |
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

### 三款 GPU 汇总图

![相同模型和计时范围的三款 GPU 整机结果](research/validation/round14/performance-three-gpus.png)

*柱高取各自全部轮次统计量的中位数，误差线为各轮观察范围，非置信区间。CPU柱对应各自所在主机/时段。由matplotlib根据[复算JSON](research/validation/round14/recomputed.json)绘制，[CSV](research/validation/round14/summary.csv)和[绘图脚本](research/plot-three-gpus.py)均保留；不是截图或AIGC。*

## 初始化与首次推理

下面单列Device I/O从解析/加载/编译到执行对象准备的初始化，以及初始化后首次调用，均取全部轮次中位数。各行单位为“初始化秒 / 首次推理毫秒”：

| 模型 | Batch | W7900（s / ms） | 9070 XT（s / ms） | 8060S（s / ms） |
| --- | --- | --- | --- | --- |
| ResNet-152 v2 | 1 | 44.12 / 49.84 | 67.66 / 84.57 | 66.78 / 146.09 |
| ResNet-152 v2 | 4 | 48.77 / 51.39 | 74.81 / 88.48 | 68.29 / 139.08 |
| YOLOX-X | 1 | 33.90 / 42.40 | 57.44 / 84.50 | 45.56 / 82.67 |
| YOLOX-X | 4 | 41.91 / 86.43 | 72.79 / 170.94 | 65.63 / 186.99 |

未清系统/驱动或包内缓存，进程之间共享缓存，不能称为干净冷启动。所有逐轮初始化和首次执行数据都保留，较慢首轮不会被排除。长驻应用可复用编译程序；低频调用需要连同启动成本一起衡量。

## 如何读这组数据

同一张表使用统一模型与计时范围，便于观察数据路径和batch的影响；每台主机仍有自己的CPU基线。CPU使用ORT，GPU使用MIGraphX，耗时差同时包含不同引擎实现和数据路径的影响。GPU路径并非在任何单张负载上都优于CPU，不能把其中最好一项扩大为通用结论。9070XT使用USB4，W7900为本机工作站，8060S为集成GPU；没有统一CPU、驱动、PCIe链路、功耗或温度的控制变量试验。

复测使用的完整离线包由作者单独提供，获取状态与原清单核对方式见[离线包说明](portable-validation/README.md)；仓库保留原始结果ZIP与源码，未提供该大包的公开下载地址。

本轮没有重复原Nano的固定Host参数重放和HIP前后处理两个消融路径；三款GPU统一对照CPU、Host I/O、Device I/O三路径。原Nano五路径实验、合成输入、clamp和前后处理口径仍保留在[第二轮原始证据](research/validation/round2/README.md)及[历史修订说明](research/issue-2-修订说明.md)，不与新模型混算加速比。

原始ZIP与全部进程日志见[第十四轮](research/validation/round14/README.md)（本机）和[第十三轮](research/validation/round13/README.md)（返回设备）。两次返回测试和本机自动执行均不是独立人类验收；固定真实照片不评业务精度。无干净冷缓存、峰值显存、Kernel Profiler或生产验收数据。辅助枚举程序与应用的HIP版本查询差异按原记录保留，具体设备与应用加载哈希分别核对。
