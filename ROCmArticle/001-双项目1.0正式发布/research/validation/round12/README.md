# 第十二轮：9070 XT / Strix Halo 离线验证包

日期：2026-11-30（Asia/Shanghai）。正文仍为 v14；本轮新增 Windows 11 跨设备测试包、构建与本机检查，不填写目标设备成绩。

## 交付与操作

完整包 `ROCm-DeviceValidation-Win64-20261130.zip` 约 2.9 GB，解压后的固定文件约 5.88 GB；大包保留在 `portable-validation/.tools/dist`，不进入 Git。源码、运行说明和小型实测证据入库。包身份见 [delivery.json](delivery.json)，每文件清单见 [bundle-manifest.json](bundle-manifest.json)。

```text
ZIP SHA256
9de9ca7b549609945a2050be99ab1c1b60089eb14def9277a3421b825016f74b
```

目标机完整解压到英文短目录，建议预留 15 GB；在包根目录填写 `operator-notes.txt`，9070 XT 双击 `Start-9070XT.cmd`，Strix Halo 双击 `Start-StrixHalo.cmd`。结束后带回 `results` 中本次 ZIP；故障也保留日志与返回文件。正式默认两个模型、batch=1/4、3 轮、10 次预热、30 次测量。完整参数和口径见[运行说明](../../../portable-validation/README.md)。

## 两个真实开源视觉模型

| 模型 | 规模与任务 | 原始输入 | batch=4 处理 |
| --- | --- | --- | --- |
| ResNet-152 v2 | 约 6,000 万参数；ImageNet 分类 | 动态 N，3×224×224 | 固定 I/O batch=4；`[0,-1]` reshape 自动保留输入 batch |
| YOLOX-X | 约 9,900 万参数；COCO 检测 | 1×3×640×640 | 调整 I/O 及三个 `[1,85,-1]` reshape 常量；删除 515 条过时中间形状元数据 |

训练权重不变，原始模型与适配副本分别保留；最终图通过 ONNX full check。ResNet 原模型 SHA256 与上游 Git LFS 指针一致。模型、来源和哈希分别见 [models.json](models.json)、[downloads.json](downloads.json)。输入为 NASA Eileen Collins 公有领域真实照片，batch 内重复该照片，不能作为分类准确率或检测 mAP 评测。实际分类预测全部保留，不按照片内容手改标签。

## 原生组合的范围

已发布 Windows MIGraphX Runtime 的设备代码只有 `gfx1100`。本包从只读 Windows 补丁源码重新编译六个设备源码单元，嵌入 `gfx1100/gfx1151/gfx1201`；通过 fatbin 列表、解包及 `amdhsa.target` notes 核验实际架构，不只查看命令参数。其他引擎沿用 MIGraphX 2.18 项目构建；ROCm 10.1 系统库与官方两架构设备数据随包提供。构建命令和输入哈希见 [native-build.json](native-build.json)。

这是单独标识的验证组合，不能扩大已发布 Runtime 的支持声明。托管 API 为 1.0.0；自包含 .NET、VC CRT、模型及计算库均随包提供，目标机需已有兼容 AMD 驱动。

## 本机实际验证

测试硬件为同一台 Windows / Radeon PRO W7900（gfx1100），不是新系统或两台目标设备。移到新的英文目录，PATH 只保留 Windows，移除本机 SDK/.NET 路径后，经随包 PowerShell 入口实际运行。此处每路仅 **1 轮、1 次预热、3 次测量**，`publicationEligible=false`；只验功能，不新增可发表性能表。

[路径规范化后的完整结果](normalized-paths/result.zip)覆盖两个模型 × 两个 batch × 三条路径，共 12 组全部通过。最终交付只再改变 YOLOX batch=4 的冗余形状元数据，以及说明/源码资料；可执行程序、原生库和其他模型的哈希未变，见 [差异核对](final-bundle-delta.json)。从最终 ZIP 完整解压后，重新验证全部 5,596 个固定文件哈希，并对最终 batch=4 再跑 CPU、GPU Host、GPU Device 三条路径，[结果](final-batch4/result.zip)均通过，旧形状告警消除。

| 模型 | Batch | CPU | GPU Host 最大绝对误差 | GPU Device 最大绝对误差 |
| --- | --- | --- | --- | --- |
| resnet152 | 1 | PASS | 1.1920929e-05 | 1.1920929e-05 |
| resnet152 | 4 | PASS | 1.62124634e-05 | 1.62124634e-05 |
| yolox-x | 1 | PASS | 0.000106096268 | 0.000106096268 |
| yolox-x | 4 | PASS | 0.000112056732 | 0.000112056732 |

每次完整输出均按 `abs(GPU-CPU) <= 0.001 + 0.001×abs(CPU)` 检查，超差及非有限值均为 0。最终两个 batch=4 模型的四个逐图 CPU 输出，与对应原始 batch=1 输出均 maxAbs=0，见 [batch-equivalence.json](batch-equivalence.json)。实际语义输出与 PNG 是程序导出，不是终端截图；本轮没有新增桌面截图。

静态依赖检查覆盖 263 个 PE、880 条普通/延迟导入边，无缺失；动态模块记录另核对 215 项，均来自各自测试包，见 [package-audit.json](package-audit.json) 和 [native-import-audit.json](native-import-audit.json)。静态检查不保证所有动态加载路径、ABI 或干净系统兼容性。

## 失败和修正均保留

[首次完整运行](path-failure/result.zip)的 ResNet 四条 GPU 路径在 Compile 原生访问冲突，整体 `COMPLETED_WITH_FAILURES`，子进程退出码和 compile 阶段检查点保留，未改成 PASS。自动环境配置的混合斜杠路径与此前 Windows hipBLASLt 路径问题一致；统一用 Windows 规范化绝对路径后复验通过。此为本机触发条件与有效修正，未宣称已定位上游源码级根因。

YOLOX 初版 batch=4 仍有旧中间形状信息，实际数值通过但 ORT 出现 2100/8400 等形状告警；最终副本仅清理该元数据后重跑，未隐藏旧日志。历史运行的 MIOpen stderr 诊断也原样保留，不宣称所有上游日志问题已解决。

缺少应用程序的受控启动测试也成功生成故障 ZIP，并按 `FAILED_TO_START` 导入，见 [bootstrap-test.json](bootstrap-test.json)。它是故障流程测试，不是设备推理结果。

## 回传核对与后续文章

导入器核对每文件清单、已知交付包身份、模型/输入身份、进程退出码、样本数、P50/P95、吞吐与数值状态。11 项[完整性测试](import-integrity-tests.json)通过，覆盖真实 ZIP、篡改、越界/歧义路径、重复文件、缺失测量、原生崩溃检查点、元数据错配和快速结果伪标正式；变造样本仅为导入器夹具，不是实测证据。哈希不能替代对操作者和真实运行情况的确认。

**9070 XT（gfx1201）与 Strix Halo（gfx1151）均 NOT RUN，等待实际回传 ZIP。** 结果返回后再记录具体设备、内存/UMA、驱动和功耗模式，核对同批量/FP32/计时范围后补正文。计时覆盖预处理后的主机张量到主机原始输出及相应传输/同步；编译、图片处理、NMS 排除，未测干净冷缓存、峰值显存或生产精度。

round2–11 原始证据与正文图片不改，三个正式源码仓库只读，根 README 和 SoftwareDeploymentArticle 不纳入本轮；未新增 Issue 评论。
