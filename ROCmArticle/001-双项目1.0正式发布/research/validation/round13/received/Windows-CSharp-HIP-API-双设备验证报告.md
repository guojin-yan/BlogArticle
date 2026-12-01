# Windows C# HIP API 实机验证

2026 年 12 月 1 日 · Win64 离线验证包（11 月 30 日版）

**Radeon RX 9070 XT 和 Strix Halo 内置 Radeon 8060S 均通过 Windows 验证。**

- **HIP 内核**　C# 调用 HIPRTC 编译向量加法内核。每款 GPU 对 65,539 个 FP32 元素计算三次，最大绝对误差均为 0。
- **模型推理**　ResNet-152 v2 分类和 YOLOX-X 检测均覆盖 batch 1、4。两款 GPU 的 Host I/O 和 Device I/O 输出均在规定容差内与 ONNX Runtime CPU 参考结果一致。

## FP32 推理性能（Device I/O）

| 模型与指标 | RX 9070 XT（USB4 外接） | Radeon 8060S（集成） |
|---|---:|---:|
| ResNet-152 v2 · batch 1 P50 延迟 | 24.01 ms | 17.45 ms |
| ResNet-152 v2 · batch 4 吞吐 | 127.60 张/秒 | 107.08 张/秒 |
| YOLOX-X · batch 1 P50 延迟 | 48.06 ms | 49.13 ms |
| YOLOX-X · batch 4 吞吐 | 30.10 张/秒 | 25.16 张/秒 |

从预处理后的主机输入计时，直到主机取得输出，含传输与同步。每项测三轮，每轮预热 10 次、计时 30 次，表中取三轮中位数。

## 实测配置

**主机**　Ryzen AI Max+ PRO 395，集成 Radeon 8060S（gfx1151）。同机通过 UGREEN CM980 USB4 显卡坞连接 RX 9070 XT（gfx1201）。

**系统**　Windows 11 Pro（Build 26300），AMD 显示驱动 32.0.32029.2010。

**运行库**　.NET 10.0.15，C# HIP / MIGraphX 绑定 1.0.0，随包 ROCm 用户态组件 10.1.0、定制 MIGraphX 2.18，ONNX Runtime CPU 1.23.2。
