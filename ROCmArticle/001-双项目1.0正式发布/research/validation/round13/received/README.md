# Windows C# HIP API 实测资料

2026-12-01 · Radeon RX 9070 XT（USB4 外接）与 Strix Halo 内置 Radeon 8060S

先读根目录的《双设备详细测试结果》。第 6 节给出全部 24 个条件的性能数据，第 7 节提供中英文正文与图注。另一份 Markdown 是一页概览。

| 目录 | 内容及用法 |
|---|---|
| figures | 推理性能图和两款 GPU 各自的 YOLOX-X Device I/O 检测图，PNG 可直接取用。检测照片署名 **NASA, via scikit-image**。 |
| data | summary.csv 按 24 个条件汇总，measurements.csv 按 72 个正式进程列出实测值。每个条件三轮，每轮 30 个计时样本。 |
| raw | 两份设备运行产生的原始结果 ZIP。解开相应 ZIP 可查看 report.html、hip.json、每轮工作 JSON、原始计时样本、模型输出和运行日志。 |
| audit | 每款设备单独生成的导入审计。两份审计均确认文件哈希匹配，满足正式文章数据条件。 |

CSV 中的 run 对应 raw 目录下同名 ZIP 的文件名（去掉 .zip）。measurements.csv 的 source 是该 ZIP 内的原始文件名，zip_sha256 为该 ZIP 的 SHA-256。summary.csv 的 audit 是相对于本资料包根目录的审计文件位置。

详细报告末尾列出三份 ZIP 的哈希。ROCm-DeviceValidation-Win64-20261130.zip 是作者提供的运行程序和模型，用其哈希标识测试版本。本资料包收录实验产生的两份结果 ZIP，均保留原始字节与文件名。
