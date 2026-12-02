# 第十四轮：本机五轮与三款 GPU 的统一大模型对照

实际执行与编辑：**2026-12-02（Asia/Shanghai）**。正文 v16；[完整实测](../../../06-9070XT与StrixHalo实测.md)统一采用 ResNet-152 v2、YOLOX-X，不再在当前性能表混用 Nano。其他六章和旧14图保持。

## 本机实际执行

同一离线交付包，未重建应用/原生DLL/模型。固定清单SHA256：

```text
c8c363d1d7f9e4c6fe39e9d45c9cf3a93f0f802b5ea2c4861bf29fd2cf83d741
```

[启动记录](local-launch.json)保留完整命令、环境隔离与进程身份，[完整日志](local-five-rounds.log)直接记录真实执行输出。父PowerShell PID 55256，执行时间 2026-12-02T08:06:55.3468543+08:00 至 2026-12-02T08:46:32.4024736+08:00；应用及子进程PID见[summary](local/summary.json)，不存在回放历史日志或绘制假终端。

```powershell
# 在完整解压包根目录执行；与本轮参数相同
.\Start-Validation.ps1 -Label w7900-large-five-rounds -ExpectedArch gfx1100 -Rounds 5 -Warmups 10 -Samples 30 -Batches 1,4 -Models resnet152,yolox-x
```

- Ryzen 9 5900XT，16核32线程，32GiB RAM；W7900/gfx1100，Windows11专业版Build26300，显示驱动32.0.21030.2001。PCIe工作站，链路宽度和速率未测；平衡电源方案、桌面后台仍运行，未锁时钟或功耗。
- 启动清理本机HIP/ROCm/.NET路径变量与PATH，仅当前子进程生效；包自行配置固定依赖。保留现有驱动、系统及程序缓存，不称干净冷启动。未设置线程覆盖，CPU取ORT默认值。
- 两模型、FP32、batch1/4、CPU/Host I/O/Device I/O各五个独立进程。顺序按包内固定种子随机化，GPU测试不并发。每进程先首次调用，再10次预热/30次计时，不删除任何样本。
- HIP 65,539元素三次maxAbs0。60正式进程/1,800计时样本全部通过，首次、预热与测量的输出均由应用逐元素核对。

## 原始结果和独立核对

[本机原始 ZIP](raw/w7900-large-five-rounds-20261202-080612-069029.zip)保留原字节，SHA256：

```text
52432487660fa13e47120430eea4730ebd913517eb66ffdb2565cc78b3681f94
```

使用既有 `portable-validation/import-results.py` 和第十二轮可信交付清单重新导入；[import-audit](local/import-audit.json)为eligible=true、固定包匹配。再运行[audit-three-gpus.py](../../audit-three-gpus.py)，核对67个子进程均exit0、无超时、顺序不重叠、command/PID/stdout一致；4个独立CPU参考与60正式进程完整。全部结果文件哈希由原导入器验证。

本机共有 **894条**应用模块路径/哈希记录匹配交付包；HIP应用版本查询为 `7.16.26385`，辅助探针原始值为 `71626385`，本机这两个版本数值对应。辅助探针没有模块路径记录，不能据此确认其DLL路径；远端版本查询差异仍按第十三轮原记录保留。实际模型与HIP应用模块身份已分别核对。

[stderr-index.json](stderr-index.json)原样收录 **0个**非空stderr文件，原ZIP保留所有空/非空文件；数值PASS不等于所有原生诊断都不存在。每个模型/batch的模型SHA256和预处理输入张量SHA256与两款回传GPU全部一致。参考张量完整长度、前16值、容差、输出元素及最终误差摘要均经核对；JSON的误差摘要仅代表每个进程末次执行，不能扩大为全程误差最大值。

## 合并范围与读图

沿用[第十三轮](../round13/README.md)封存的9070XT/8060S各三轮，不重跑、不改原记录。本机五轮+远端各三轮共 **36条件 / 132正式进程 / 3,960样本**；[recomputed.json](recomputed.json)保留每个进程， [summary.csv](summary.csv)为各组全部轮次统计量的中位数、P50/吞吐观察范围和误差。

本机5900XT工作站与远端Max+ PRO395/128GiB主机不同；9070XT经USB4外接、8060S集成。驱动、CPU和连接方式不统一，反映整机部署结果，不能作为纯GPU控制变量排名。计时从预处理FP32主机NCHW到主机原始输出，含传输/复制/同步，排除图像前处理/NMS/编译/正确性检查。batch4重复固定真实照片，不评业务精度。

[performance-three-gpus.png](performance-three-gpus.png)由[matplotlib脚本](../../plot-three-gpus.py)生成；误差线是五轮/三轮观察最小至最大，非置信区间。[detections.png](local/detections.png)、[检测JSON](local/detections.json)、[分类JSON](local/classification.json)是本机最后一轮实际模型输出。它们分别是统计图和程序导出图，均不是桌面/终端截图，本轮没有新采集截图。语义目录逐轮覆盖，逐轮数值与日志仍全保留。

新三卡实验统一三条路径，未重跑旧Nano固定Host参数重放和HIP前后处理两条消融路径；旧五路径、合成输入和HWC/clamp计时保留[第二轮历史](../round2/README.md)，不与新模型混算。多架构验证DLL与原已发布gfx1100 Runtime分别标识，不能扩张原发布包支持范围。无新冷缓存、峰值显存、Profiler或生产验收。

## 编辑与交付检查

[文稿检查](editorial-checks.json)记录表格与复算一致、其他六章不变、七章/14图保持、预览无网站跳转、本地资料链接有效和round2–13未改。[本轮清单](manifest.json)记录本轮原始资料与当前文稿/脚本字节哈希。网站继续代码展示，当前Issue对照保持27+9结构，本轮不新增评论；原有回复仍保留。

三个正式源码仓库只读；所有新文件均在ROCmArticle中，根README及SoftwareDeploymentArticle为用户工作，不纳入本轮。
