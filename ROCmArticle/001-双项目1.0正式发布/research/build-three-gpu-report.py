"""Update current article tables only after the complete three-GPU audit passes."""
import json
from pathlib import Path

article = Path(__file__).resolve().parent.parent
evidence = article / 'research/validation/round14'
data = json.loads((evidence / 'recomputed.json').read_text(encoding='utf-8'))
assert data['status'] == 'PASS' and data['conditions'] == 36 and data['formalProcesses'] == 132
assert data['timingSamples'] == 3960 and data['crossDeviceModelAndInputHashesMatch']
classification = json.loads((evidence / 'local/classification.json').read_text(encoding='utf-8'))
detections = json.loads((evidence / 'local/detections.json').read_text(encoding='utf-8'))
assert classification['top5'][0]['label'].endswith('football helmet')
assert detections['boxes'] and all(x['label'] == 'person' for x in detections['boxes'])
groups = {(g['device'], g['model'], g['batch'], g['backend']): g for g in data['groups']}
devices = {d['architecture']: d for d in data['devices']}
architectures = ['gfx1100', 'gfx1201', 'gfx1151']
model_names = {'resnet152': 'ResNet-152 v2', 'yolox-x': 'YOLOX-X'}
backend_names = {'cpu': 'ORT CPU', 'gpu-host': 'GPU Host I/O', 'gpu-device': 'GPU Device I/O'}
def g(arch, model, batch, backend='gpu-device'): return groups[arch, model, batch, backend]
def fixed(value): return f'{value:.2f}'

section = '''### 三款 GPU 的大模型实测

这次统一使用 **ResNet-152 v2（约 6,000 万参数）和 YOLOX-X（约 9,900 万参数）**，补齐本机 **W7900 / gfx1100**，与 **RX 9070 XT / gfx1201、Strix Halo 内置 Radeon 8060S / gfx1151** 对照。三款 GPU 使用同一验证包、FP32、真实 NASA 照片和 batch=1/4：

- **本机 W7900**：Ryzen 9 5900XT 工作站，完成五轮正式测量。
- **9070 XT / 8060S**：同一 Ryzen AI Max+ PRO 395 / 128 GiB 主机，分别为 UGREEN CM980 USB4 显卡坞外接卡与集成 GPU；各三轮，依次运行。
- **计算与数值**：三款 GPU 的 HIP VectorAdd 均为 65,539 元素、三次最大绝对误差 0；两个模型的 Host/Device I/O 全部通过独立 ORT CPU 参考的逐元素容差检查。

下表采用显式管理 HIP 缓冲区的 **Device I/O**，分别列单张延迟与批量吞吐；数字取各自全部轮次统计量的中位数：

| 模型与指标 | W7900（本机，五轮） | RX 9070 XT（USB4，三轮） | 8060S（集成，三轮） |
| --- | --- | --- | --- |
'''
for model in model_names:
    for batch, metric, label, unit in [(1, 'p50Ms', 'batch=1 P50', 'ms'), (4, 'imagesPerSecond', 'batch=4 吞吐', '张/秒')]:
        section += f"| {model_names[model]}，{label} | " + ' | '.join(f'{g(d, model, batch)[metric]:.2f} {unit}' for d in architectures) + ' |\n'
section += '''
**本机五轮：CPU 与两条 GPU 路径怎么选？** 同机比较如下，完整 P95 和各轮范围放在配套资料中：

| 模型 | 路径 | batch=1 P50，ms | batch=4 吞吐，张/秒 |
| --- | --- | --- | --- |
'''
for model in model_names:
    for backend in backend_names:
        section += f"| {model_names[model]} | {backend_names[backend]} | {g('gfx1100', model, 1, backend)['p50Ms']:.2f} | {g('gfx1100', model, 4, backend)['imagesPerSecond']:.2f} |\n"
cpu_yolo = g('gfx1100', 'yolox-x', 1, 'cpu')['p50Ms']
device_yolo = g('gfx1100', 'yolox-x', 1)['p50Ms']
if device_yolo < cpu_yolo:
    section += f'\n以本机 YOLOX-X 为例，Device I/O 的单张 P50 从 CPU 的 **{cpu_yolo:.2f} ms** 缩短到 **{device_yolo:.2f} ms**，在这组负载下约为 **{cpu_yolo/device_yolo:.1f} 倍**加速；具体收益仍要结合批量与数据路径判断。\n'
section += '''
这组数据把**模型规模、批量和数据路径**放到一起比较。CPU 对照来自各自所在主机；W7900 的 5900XT 与另外两款 GPU 的 Max+ PRO 395 不同，驱动和连接方式也不同，因此三列反映具体整机部署效果，不能把差值全归为 GPU 算力。

**测法与范围**：W7900 实测于 2026-12-02，另外两款为 2026-12-01。每项每轮独立进程、预热 10 次、测量 30 次，共 **132 个正式进程、3,960 个样本**。计时从预处理后的主机 NCHW 张量到主机原始输出，**包含传输、接口所需复制与同步，不含图像预处理、NMS 和编译**；batch 内重复同图，不评业务精度。

'''
startup = [x['initializeMs'] / 1000 for x in data['groups'] if x['backend'] == 'gpu-device']
section += f"**启动成本另计**：Device I/O 初始化的各组中位数为 **{min(startup):.1f}–{max(startup):.1f} 秒**，各轮首次调用与更慢的首轮也完整保留；未清系统/驱动缓存。长驻应用应复用已编译程序，低频调用要把初始化纳入总成本。\n\n"
section += '''本次使用 **MIGraphX 2.18 多架构验证包**，设备库包含 `gfx1100/gfx1151/gfx1201`，结合 ROCm 10.1 计算库与 C# API 1.0.0。它与原 `gfx1100` 发布 Runtime 分别标识；36 项完整对照、实际输出和原始 ZIP 见配套资料。

```text
三款 GPU 大模型实测
https://github.com/guojin-yan/BlogArticle/blob/main/ROCmArticle/001-双项目1.0正式发布/06-9070XT与StrixHalo实测.md
```

'''
body_path = article / '03-正文.md'
body = body_path.read_text(encoding='utf-8')
start = body.index('### 9070 XT / Strix Halo：两个较大视觉模型')
end = body.index('### 接入前留意', start)
body = body[:start] + section + body[end:]
body = body.replace('以下发布检查的 GPU 基线：**W7900 / gfx1100、ROCm 10.1、MIGraphX 2.18**；新增两款 GPU 的实测另列在下方。', '以下发布检查的 GPU 基线：**W7900 / gfx1100、ROCm 10.1、MIGraphX 2.18**；下方另用统一大模型对照三款 GPU。')
body = body.replace('2026-12-01 的跨设备实测使用下面单独说明的验证包。', '2026-12-01/02 的三款 GPU 大模型实测使用下面单独说明的验证包。')
body_path.write_text(body, encoding='utf-8', newline='\n')

text = '''# W7900、RX 9070 XT 与 Strix Halo：三款 GPU 的大模型实测

实测日期：**2026-12-01（9070 XT / 8060S）和 2026-12-02（W7900）**。本页沿用原双设备资料文件名，新增本机五轮，原始双设备记录仍按当时日期保存。正文 v16 的性能对照统一采用两个较大视觉模型。

## 三款 GPU、两个主机环境

使用同一份2026-11-30离线验证包、C# API1.0.0、ROCm10.1计算库、MIGraphX2.18多架构设备DLL、ORT CPU1.23.2、自包含.NET10.0.15。模型、输入与全部固定文件清单一致，独立核对见[第十四轮](research/validation/round14/README.md)。

| GPU | 主机 / 连接 | 轮次 | 系统 / 显示驱动 |
| --- | --- | --- | --- |
'''
for arch, name, host in [('gfx1100', 'Radeon PRO W7900 / gfx1100', 'Ryzen 9 5900XT / 32 GiB 本机工作站 / PCIe，链路宽度与速率未测'), ('gfx1201', 'RX 9070 XT / gfx1201', 'Ryzen AI Max+ PRO 395 / 128 GiB / UGREEN CM980 USB4 显卡坞'), ('gfx1151', 'Radeon 8060S / gfx1151', '同一 Max+ PRO 395 / 128 GiB / Strix Halo 集成 GPU')]:
    dev = devices[arch]; inv = dev['inventory']
    driver = next(x['DriverVersion'] for x in inv['gpu'] if ('W7900' if arch == 'gfx1100' else '9070' if arch == 'gfx1201' else '8060S') in x['Name'])
    text += f"| {name} | {host} | {dev['rounds']} | {inv['os']['Caption']} Build {inv['os']['BuildNumber']} / {driver} |\n"
text += '''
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
'''
for arch, name in [('gfx1100', 'W7900'), ('gfx1201', '9070 XT'), ('gfx1151', '8060S')]:
    text += f"| {name} | {arch} | {devices[arch]['hipCompileMs']:.2f} | 0 / 0 / 0 |\n"
text += '''
模型每个batch先以独立ORT CPU进程生成参考，首次执行、预热和每次测量均按 `abs(actual-reference) <= 0.001 + 0.001×abs(reference)` 核对完整输出；全部正式进程通过。JSON保存每个进程最后一次输出的误差摘要，不是全部执行的误差最大值。下表取各组全部GPU轮次最后摘要的最大绝对误差：

| 模型 | Batch | 每次输出元素 | W7900 | 9070 XT | 8060S |
| --- | --- | --- | --- | --- | --- |
'''
for model in model_names:
    for batch in [1, 4]:
        errors = [max(g(arch, model, batch, backend)['maxAbsFinalSummary'] for backend in ['gpu-host', 'gpu-device']) for arch in architectures]
        elements = batch * (1000 if model == 'resnet152' else 714000)
        text += f"| {model_names[model]} | {batch} | {elements:,} | " + ' | '.join(f'{v:.7g}' for v in errors) + ' |\n'
text += '''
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
'''
for arch, title in [('gfx1100', '本机 W7900：五轮大模型对照'), ('gfx1201', 'RX 9070 XT：USB4 外接，三轮'), ('gfx1151', 'Strix Halo / 8060S：集成，三轮')]:
    text += f'\n### {title}\n\n| 模型 | Batch | 路径 | P50 ms | P95 ms | 各轮 P50 范围 ms | 张/秒 |\n| --- | --- | --- | --- | --- | --- | --- |\n'
    for model in model_names:
        for batch in [1, 4]:
            for backend in backend_names:
                x = g(arch, model, batch, backend)
                text += f"| {model_names[model]} | {batch} | {backend_names[backend]} | {x['p50Ms']:.2f} | {x['p95Ms']:.2f} | {x['p50MinMs']:.2f}–{x['p50MaxMs']:.2f} | {x['imagesPerSecond']:.2f} |\n"
text += '''
### 三款 GPU 汇总图

![相同模型和计时范围的三款 GPU 整机结果](research/validation/round14/performance-three-gpus.png)

*柱高取各自全部轮次统计量的中位数，误差线为各轮观察范围，非置信区间。CPU柱对应各自所在主机/时段。由matplotlib根据[复算JSON](research/validation/round14/recomputed.json)绘制，[CSV](research/validation/round14/summary.csv)和[绘图脚本](research/plot-three-gpus.py)均保留；不是截图或AIGC。*

## 初始化与首次推理

下面单列Device I/O从解析/加载/编译到执行对象准备的初始化，以及初始化后首次调用，均取全部轮次中位数。各行单位为“初始化秒 / 首次推理毫秒”：

| 模型 | Batch | W7900（s / ms） | 9070 XT（s / ms） | 8060S（s / ms） |
| --- | --- | --- | --- | --- |
'''
for model in model_names:
    for batch in [1, 4]:
        text += f"| {model_names[model]} | {batch} | " + ' | '.join(f"{g(d, model, batch)['initializeMs']/1000:.2f} / {g(d, model, batch)['firstMs']:.2f}" for d in architectures) + ' |\n'
text += '''
未清系统/驱动或包内缓存，进程之间共享缓存，不能称为干净冷启动。所有逐轮初始化和首次执行数据都保留，较慢首轮不会被排除。长驻应用可复用编译程序；低频调用需要连同启动成本一起衡量。

## 如何读这组数据

同一张表使用统一模型与计时范围，便于观察数据路径和batch的影响；每台主机仍有自己的CPU基线。GPU路径并非在任何单张负载上都优于CPU，不能把其中最好一项扩大为通用结论。9070XT使用USB4，W7900为本机工作站，8060S为集成GPU；没有统一CPU、驱动、PCIe链路、功耗或温度的控制变量试验。

本轮没有重复原Nano的固定Host参数重放和HIP前后处理两个消融路径；三款GPU统一对照CPU、Host I/O、Device I/O三路径。原Nano五路径实验、合成输入、clamp和前后处理口径仍保留在[第二轮原始证据](research/validation/round2/README.md)及[历史修订说明](research/issue-2-修订说明.md)，不与新模型混算加速比。

原始ZIP与全部进程日志见[第十四轮](research/validation/round14/README.md)（本机）和[第十三轮](research/validation/round13/README.md)（返回设备）。两次返回测试和本机自动执行均不是独立人类验收；固定真实照片不评业务精度。无干净冷缓存、峰值显存、Kernel Profiler或生产验收数据。辅助枚举程序与应用的HIP版本查询差异按原记录保留，具体设备与应用加载哈希分别核对。
'''
(article / '06-9070XT与StrixHalo实测.md').write_text(text, encoding='utf-8', newline='\n')
print('Updated article large-model comparison and complete three-GPU report.')
