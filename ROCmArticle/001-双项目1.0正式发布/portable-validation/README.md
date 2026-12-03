# 9070 XT / Strix Halo：Windows 离线验证包

本页用于作者单独提供的 `ROCm-DeviceValidation-Win64-20261130.zip`。约 2.9 GB 的完整包尚未放到公开下载地址；克隆文章仓库得到的是源码、说明和结果证据。需要原包复测时请向作者索取，包身份见[交付记录](../research/validation/round12/delivery.json)。

把**完整 ZIP 解压**到目标机的英文短目录，例如 `C:\RocmCheck`。模型、真实照片、.NET 10 运行时、C# 接口、MIGraphX、ROCm 计算库、三种架构设备数据与应用本地 VC CRT 均随包提供；不需要联网还原 NuGet，不需要安装 Python、Visual Studio 或 .NET SDK。目标机仍须已安装支持其 GPU 的 AMD 驱动。

建议预留至少 **15 GB 磁盘空间**。完整模型和设备库使文件较大，使用 NTFS/exFAT 的 U 盘传递；完整解压后再启动。

## 怎么运行

1. 确认电脑接电，关闭其他重负载 GPU 程序；在包根目录的 `operator-notes.txt` 填写设备型号、性能模式和操作者。Strix Halo 再填写系统内存、BIOS UMA 分配与 TDP/功耗模式。这份备注会自动进入结果 ZIP。
2. 9070 XT 双击 `Start-9070XT.cmd`，Strix Halo 双击 `Start-StrixHalo.cmd`。首次模型编译可能持续数分钟，每个阶段会打印进度。**正式测量默认 3 个独立进程轮次、每路预热 10 次、测量 30 次，两个模型均测 batch=1 和 batch=4。**
3. 结束后把 `results` 中本次运行的 **ZIP 文件**带回。无需复制整个模型包。失败也返回 ZIP，其中会保留错误码、超时、日志和已有的逐次样本。

`Quick-Check.cmd` 仅用于先确认能运行：1 轮、预热 1 次、3 个样本、batch=1，结果会标记不满足正式性能发表条件。快速检查也会编译两个模型，不代表免编译。

结果目录中的 `operator-notes.txt` 请填写设备/UMA/功耗信息。若运行结束后再填写，直接把该文本与结果 ZIP 一起带回，避免修改已封存 ZIP 中的清单。程序不会自动上传结果或更改系统驱动、全局 PATH、功耗计划与注册表。

## 有多张显卡时

两个设备专用启动文件会自动选择对应真实架构；通用入口会选择唯一受测架构设备。结果中的 `logs/hip-probe-all.stdout.txt` 列出全部设备与序号。有多张匹配的卡或需要指定其他卡时，在解压目录打开命令行：

```bat
Start-Validation.cmd -Label 9070xt -Device 1
```

程序再次核对选择后的真实设备名与 `gfx`。9070 XT 预期 `gfx1201`，Strix Halo 预期 `gfx1151`，以硬件查询为准；不会用架构伪装环境变量绕过检查。也包含 `gfx1100`，便于用 W7900 对同一包作基线验证。

## 两个较大模型

| 模型 | 任务 | 模型规模 | 输入 | 测量目的 |
| --- | --- | --- | --- | --- |
| ResNet-152 v2 | ImageNet 图像分类 | 约 6,000 万参数，约 242 MB FP32 ONNX | `N×3×224×224` | 深层卷积计算与 batch 吞吐 |
| YOLOX-X | COCO 目标检测 | 约 9,900 万参数，约 396 MB FP32 ONNX | `N×3×640×640` | 更高分辨率、多尺度特征与较大计算负载 |

模型采用公开训练好的权重，真实输入为 scikit-image 收录的 NASA Eileen Collins 公有领域照片。batch 内重复同一照片，固定负载以便跨设备对照；这不是精度数据集，不据此报告 mAP、Top-1 准确率或生产验收。输出保留实际分类 Top-5、检测框 PNG 与 JSON；不手工调整模型预测。

原始 ONNX 与 batch=4 形状适配副本分别保留并记录哈希。YOLOX-X 官方导出的三个固定 batch reshape 常量随输入/输出形状一同调整，并清除仍描述 batch=1 的中间形状元数据，训练权重不变；封包前用 CPU 核对 batch=4 与四次 batch=1 的逐图输出，目标机再做 GPU/CPU 数值对照。

公开来源（均可复制）：

```text
YOLOX 上游模型与 Apache-2.0 许可
https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0

ResNet-152 v2，ONNX Model Zoo 与 Apache-2.0 许可
https://github.com/onnx/models/tree/main/validated/vision/classification/resnet

真实图片来源与许可说明
https://github.com/scikit-image/scikit-image/tree/v0.19.3/skimage/data

AMD ROCm 10.1 官方设备数据源
https://stable.repo.amd.com/rocm/whl-next/
```

## 正确性与性能口径

- **统一 FP32**，GPU `fastMath=false`、`exhaustiveTune=false`。每个模型/batch 先由独立 ONNX Runtime CPU 进程生成参考，再测试 CPU、GPU Host I/O、GPU Device I/O；每一轮三条路径顺序固定种子随机化，每条路径启动独立进程。
- **每次输出都核对**：`abs(GPU-CPU) <= 0.001 + 0.001×abs(CPU)`，记录超差/非有限值和原始最大绝对/相对误差，不用 clamp 隐藏误差。失败不改容差、不选最快成功样本替代。
- **热态计时**从已预处理的主机 NCHW float 到主机模型输出，包含相应传输/参数创建/输出复制/同步，不含图片解码、缩放、归一化、语义解析、NMS 与模型编译。Device 路径预分配缓冲区，每次上传输入，包含接口所需 D2D 输出复制；不宣称零拷贝或纯 Kernel 性能。
- **启动成本单列**：创建/解析/编译与本进程首次调用分别记录。未清系统/驱动缓存，`cache-cold NOT TESTED`。同包缓存保留在 `cache`，跨进程共享；不能将首次调用写成干净冷启动。
- 保留全部逐次样本和 P50/P95、串行图片/秒。batch=4 衡量批量吞吐，不能与 batch=1 单张延迟直接相比。各轮 CPU/GPU 不是同时执行，也未锁定时钟与温度。
- Strix Halo 是统一内存设备；HIP 报告的可用内存、Windows 的 AdapterRAM、系统内存与 BIOS UMA 分配含义不同，不将它们等同“独立显存峰值”。该包不测进程峰值显存。

## 可选参数

```bat
rem 增加到五轮，仅测 batch=1
Start-Validation.cmd -Label strix-halo -Rounds 5 -Batches 1

rem 仅测试 YOLOX-X
Start-Validation.cmd -Label 9070xt -Models yolox-x
```

每个子进程最多 30 分钟。原生访问冲突或超时保留独立退出码；主进程继续其他任务，最终 ZIP 标记 `COMPLETED_WITH_FAILURES`，不能作为全通过。中途断电/强行关窗后，可以把对应未压缩结果目录带回，已有样本与阶段状态仍保留。

## 包的身份与返回结果

`bundle-manifest.json` 记录程序、模型、原生库和设备数据的 SHA256，运行前自动核对。可填写的 `operator-notes.txt` 和生成的 `cache/results` 不纳入固定包文件校验；备注进入结果包后也受 `result-manifest.json` 校验。附带应用源码与构建脚本，在本机 `.tools` 下组装，正式项目源码未修改。

这是**专门用于跨设备验证的原生组合**：MIGraphX 2.18 的 Windows 项目构建，设备库重新编入 `gfx1100/gfx1151/gfx1201`；ROCm 计算库与官方设备数据均为 10.1.0。它与只针对 `gfx1100` 的已发布 Runtime 包身份不同。2026-12-01 已收到两款 GPU 的完整结果，并于 2026-12-02 完成原始样本复核；两模型和 HIP 检查均通过。9070 XT 为同一 Strix Halo 主机上的 USB4 外接卡，2026-12-02 又用同一交付包完成本机 W7900 五轮大模型正式测量；另外两款仍为回传的各三轮。完整三卡条件与成绩见[实测资料](../06-9070XT与StrixHalo实测.md)，本机原始证据见[第十四轮](../research/validation/round14/README.md)。此处文档更新未重建原交付 ZIP 或替换其固定清单，也不改变原发布 Runtime 的支持声明。

收到结果后可在文章工作区运行：

```powershell
python ./ROCmArticle/001-双项目1.0正式发布/portable-validation/import-results.py '返回的结果.zip' --bundle-manifest './ROCmArticle/001-双项目1.0正式发布/research/validation/round12/bundle-manifest.json'
```

以上从文章仓库根目录执行，需要 Python 3.11 或更新版本。导入器核对清单、样本分位数、正确性和子进程退出状态，并与仓库内保存的原交付清单比对，生成文章汇总并保留全部原文件；无需本机存在大包的组装目录。其他版本的包应改用其对应清单。哈希用于发现文件变化，不能替代对操作者和运行情况的确认。
