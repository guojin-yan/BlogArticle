"""Update current navigation and evidence notes after the complete local audit."""
import json
from pathlib import Path

article = Path(__file__).resolve().parent.parent
evidence = article / 'research/validation/round14'
data = json.loads((evidence / 'recomputed.json').read_text(encoding='utf-8'))
assert data['status'] == 'PASS' and data['formalProcesses'] == 132
local = data['devices'][0]
assert local['architecture'] == 'gfx1100' and local['rounds'] == 5
launch = json.loads((evidence / 'local-launch.json').read_text(encoding='utf-8'))
assert launch['state'] == 'FINISHED' and launch['exitCode'] == 0
assert 'v16' in (article / '06-9070XT与StrixHalo实测.md').read_text(encoding='utf-8')


def replace(path, before, after):
    text = path.read_text(encoding='utf-8')
    assert text.count(before) == 1, (path, before[:80])
    path.write_text(text.replace(before, after), encoding='utf-8', newline='\n')


replace(article / 'research/build-preview.py',
        'v15，新增 9070 XT / Strix Halo 大模型实测',
        'v16，W7900 / 9070 XT / 8060S 三款 GPU 大模型实测')
replace(article / '00-文章规划.md',
        next(x for x in (article / '00-文章规划.md').read_text(encoding='utf-8').splitlines() if x.startswith('当前状态：')),
        '当前状态：正文草稿 v16。2026-12-02 用同一交付包实际补测本机 W7900：ResNet-152 v2 与 YOLOX-X、batch=1/4、CPU/Host I/O/Device I/O 五轮均通过；与 12 月 1 日回传的 9070 XT / 8060S 各三轮统一对照。正文移除旧 Nano 性能表，保留其历史证据。三款 GPU、两个主机环境及轮数差异明确标识；完整 36 条件 / 132 正式进程 / 3,960 样本、图与启动成本见 `06-9070XT与StrixHalo实测.md`，本机原始结果见 `research/validation/round14`。原标题、七章、产品介绍和 14 图保留。以下是首轮规划，实际交付以正文、编辑记录和当前验收对照为准。')
replace(article / '04-编辑记录.md',
        '当前正文为 v15，末节记录跨设备实测回传。',
        '当前正文为 v16，末节记录本机五轮与三款 GPU 的统一大模型对照。')
with (article / '04-编辑记录.md').open('a', encoding='utf-8', newline='\n') as stream:
    stream.write('''
## v16：本机五轮，三款 GPU 统一使用大模型

2026-12-02，按作者要求实际补测本机 W7900 / gfx1100，使用与两款回传设备字节一致的离线包、ResNet-152 v2 和 YOLOX-X、NASA 真实照片、FP32、batch=1/4，CPU/Host I/O/Device I/O 每项五轮、10 次预热和 30 次计时。HIP 三次 maxAbs=0；60 个正式进程 / 1,800 样本通过。独立导入、模块哈希核对与样本复算通过后，与原有 72 进程 / 2,160 样本合为 36 条件 / 132 进程 / 3,960 样本。

第六节原 Nano 五轮表替换为三卡大模型汇总及本机三路径表；全部 P95、波动、误差、初始化和首次调用由完整实测资料承接。本机五轮、9070XT/8060S 各三轮明确区分，CPU、驱动和连接方式差异也保留，不能做纯 GPU 排名。原 Nano 五路径及前后处理实验仍在历史证据，不与新三路径混算。两款远端 GPU 沿用 12 月 1 日原始回传，没有宣称本轮复跑。

其他六章与旧 14 图引用逐字保持；统计图由 matplotlib 读取复算 JSON，模型 PNG 来自本机最后一轮实际输出，均不冒充桌面截图。索引、预览、上手说明与 Issue 27+9 对照同步 v16。新证据只放 round14，round2–13 不改，三个正式源码仓库只读；根 README 与 SoftwareDeploymentArticle 不纳入，本轮不新增 Issue 评论。
''')
with (article / '01-事实与来源.md').open('a', encoding='utf-8', newline='\n') as stream:
    stream.write('''
## v16 增量事实：本机五轮与三卡统一模型（2026-12-02）

本机 Ryzen 9 5900XT / 32 GiB / Windows 11 专业版 Build26300 / W7900 gfx1100，显示驱动32.0.21030.2001，使用原交付包实际完成 ResNet-152 v2、YOLOX-X 的 batch1/4、CPU/Host/Device 三路径各五轮。每个正式进程10次预热、30次计时，60正式进程和1,800样本均通过；HIP65539元素三次maxAbs0。没有重新编译交付应用、原生DLL或模型。

与第十三轮原始复算合并，共36条件、132正式进程、3,960样本，三款GPU的模型和预处理张量SHA256一致。五轮/三轮分别取各轮统计量中位数，不删样本；CPU/驱动/连接不同，不作为纯GPU控制变量排名。当前计时从预处理后的主机NCHW到主机原始输出，含传输/复制/同步，不含图像预处理/NMS/编译；不能与历史Nano的HWC/clamp口径混算。

正文第六节改用三款GPU和两个大模型，旧Nano五路径数据仍保留在round2。本机原始ZIP、命令、日志、环境、模块与逐次计时复算见[第十四轮](research/validation/round14/README.md)，完整数值见[三款GPU实测](06-9070XT与StrixHalo实测.md)。新PNG是程序实际输出或基于真实数据的统计图，不是终端截图。多架构验证包与原发布gfx1100 Runtime分别标识；无新冷缓存、锁频功耗、峰值显存、业务精度或生产验收结论。
''')
replace(article / '05-上手与验证.md',
        '正文 v15 新增 9070 XT / Strix Halo 两个较大视觉模型的实测，回传核对见[第十三轮](research/validation/round13/README.md)，此前的包构建与本机检查见[第十二轮](research/validation/round12/README.md)。',
        '正文 v16 统一采用 ResNet-152 v2 与 YOLOX-X：本机 W7900 实际五轮，9070 XT / 8060S 沿用各三轮回传，共 132 正式进程 / 3,960 样本；本机证据见[第十四轮](research/validation/round14/README.md)，回传核对见[第十三轮](research/validation/round13/README.md)，原交付包构建见[第十二轮](research/validation/round12/README.md)。')
replace(article / '05-上手与验证.md',
        '这两台 Windows 11 设备使用独立的', '这两款 GPU 的 Windows 11 验证使用独立的')
replace(article / '05-上手与验证.md',
        '完整 CPU/Host/Device 对照和计时范围见[双设备实测](06-9070XT与StrixHalo实测.md)，原始 ZIP 与核对见[第十三轮](research/validation/round13/README.md)。',
        '2026-12-02 另用同一包完成本机 W7900 五轮、60 正式进程 / 1,800 样本；没有将原两款 GPU 的三轮写成五轮。完整三款 GPU 的 CPU/Host/Device 对照和计时范围见[统一大模型实测](06-9070XT与StrixHalo实测.md)，本机原始 ZIP 与命令见[第十四轮](research/validation/round14/README.md)，回传原始结果见[第十三轮](research/validation/round13/README.md)。不同 CPU、驱动与连接方式保留，反映各自整机部署效果。')
replace(article / 'portable-validation/README.md',
        '完整条件与成绩见[实测资料](../06-9070XT与StrixHalo实测.md)。这不改变原发布 Runtime 的支持声明。',
        '2026-12-02 又用同一交付包完成本机 W7900 五轮大模型正式测量；另外两款仍为回传的各三轮。完整三卡条件与成绩见[实测资料](../06-9070XT与StrixHalo实测.md)，本机原始证据见[第十四轮](../research/validation/round14/README.md)。此处文档更新未重建原交付 ZIP 或替换其固定清单，也不改变原发布 Runtime 的支持声明。')

index = article.parent / 'README.md'
replace(index, '草稿 v15：新增 9070 XT / Strix Halo 大模型实测；保留产品解释与真实截图',
        '草稿 v16：W7900 / 9070 XT / 8060S 统一大模型对照，本机实际五轮')
replace(index, '[双设备实测](001-双项目1.0正式发布/06-9070XT与StrixHalo实测.md)',
        '[三款 GPU 实测](001-双项目1.0正式发布/06-9070XT与StrixHalo实测.md)')
replace(index, '[本轮核对记录](001-双项目1.0正式发布/research/validation/round13/README.md)',
        '[本轮核对记录](001-双项目1.0正式发布/research/validation/round14/README.md)')
replace(index, '## 9070 XT / Strix Halo 补充验证', '## W7900 / 9070 XT / Strix Halo 统一大模型验证')
replace(index, 'Windows 11 双设备原始结果已回传核对：',
        '本机 W7900 已在 2026-12-02 用同一包实际完成 ResNet-152 v2、YOLOX-X 的五轮正式测量，与回传设备各三轮组成三款 GPU 的统一对照，见[第十四轮](001-双项目1.0正式发布/research/validation/round14/README.md)。Windows 11 双设备原始结果已回传核对：')

issue = article / 'research/issue-2-当前验收对照.md'
replace(issue, '对应正文 **v15，2026-12-02**。', '对应正文 **v16，2026-12-02**。')
replace(issue,
        '本轮接收 2026-12-01 的 9070 XT / Strix Halo 原始结果，独立复算后补入第六节，见[第十三轮](validation/round13/README.md)；没有在本窗口重跑目标设备或新增终端截图。',
        '本轮用原交付包实际完成本机 W7900 两大模型五轮，与 2026-12-01 回传的 9070 XT / 8060S 各三轮统一对照；新增证据见[第十四轮](validation/round14/README.md)。没有重跑远端 GPU 或新增终端截图。')
rows = {
    'P0-A-1': ('正文当前为预处理主机NCHW到主机原始输出，含传输/复制/同步，不含图像预处理/NMS/编译。历史Nano的HWC/clamp边界保留在round2，不混比。', '[03-正文.md](../03-正文.md)、[三款GPU实测](../06-9070XT与StrixHalo实测.md)'),
    'P0-A-2': ('历史Nano五路消融及固定Host重放限制继续保留。当前三款GPU统一比较CPU/Host I/O/Device I/O三路，未重跑固定Host重放和HIP前后处理两路，不暗示大模型已有五路结果。', '[Round2Tools.cs](../examples/MigraphxCompute/Round2Tools.cs)、[三款GPU实测](../06-9070XT与StrixHalo实测.md)'),
    'P0-A-3': ('本机两大模型五轮/60进程/1800样本，另两卡各三轮/合计72进程/2160样本；每路10预热30样本、进程路径随机化、全部样本留存，共3960。历史Nano750样本仍保留。', '[recomputed.json](validation/round14/recomputed.json)、[本轮证据](validation/round14/README.md)、[Nano历史](validation/round2/round2-benchmark.json)'),
    'P0-A-4': ('新三卡记录Windows/驱动/CPU/实际gfx/模型/包/运行时/线程和连接方式，说明五轮/三轮、两个主机、缓存保留与未锁功耗；原环境记录不改。', '[三款GPU实测](../06-9070XT与StrixHalo实测.md)、[本机summary](validation/round14/local/summary.json)、[历史环境](validation/round2/environment.json)'),
    'P0-B-1': ('正文单列当前大模型Device初始化范围，配套表列各模型/batch的初始化与首次调用中位数，全部逐轮数值保留；旧Nano启动成本保留历史。', '[03-正文.md](../03-正文.md)、[完整启动成本](../06-9070XT与StrixHalo实测.md)、[recomputed.json](validation/round14/recomputed.json)'),
    'P1-D-3': ('三款GPU配套图由matplotlib按3960个真实样本复算；柱为各自全部轮次统计量中位数，误差线为五轮/三轮观察范围、非置信区间，保留JSON/CSV/脚本。', '[三款GPU实测](../06-9070XT与StrixHalo实测.md)、[plot-three-gpus.py](plot-three-gpus.py)、[recomputed.json](validation/round14/recomputed.json)'),
    'P2-2': ('正文大模型表明确不含图像预处理/NMS/编译，只比较统一主机张量到输出范围，五轮/三轮全部样本统计，不选单轮最低值；真实语义结果另列。', '[03-正文.md](../03-正文.md)、[三款GPU实测](../06-9070XT与StrixHalo实测.md)'),
    'DOD-2': ('正文与配套资料已呈现统一大模型计时范围、初始化与首次调用；CPU/驱动/连接不同，不能全归因纯GPU算子。', '[03-正文.md](../03-正文.md)、[三款GPU实测](../06-9070XT与StrixHalo实测.md)'),
    'DOD-3': ('新大模型本机五轮、另两卡各三轮，全部3960样本、随机顺序、环境与误差保留；历史Nano五轮750样本与固定Host限制不覆盖。', '[recomputed.json](validation/round14/recomputed.json)、[本轮原始证据](validation/round14/README.md)、[Nano历史](validation/round2/round2-benchmark.json)'),
    'DOD-8': ('第七/八轮Quickstart与截图、第十四轮本机大模型均按实际日期引用；远端三轮沿用12月1日结果，264测试与四案例不称本轮复跑。冷缓存、未覆盖硬件与动态兼容性继续明示。', '[本轮证据](validation/round14/README.md)、[第七轮](validation/round7/README.md)、[05-上手与验证.md](../05-上手与验证.md)'),
}
lines = issue.read_text(encoding='utf-8').splitlines()
seen = set()
for i, line in enumerate(lines):
    for key, (description, links) in rows.items():
        if line.startswith('| ' + key + ' '):
            cells = line.split('|')
            lines[i] = f'| {cells[1].strip()} | {cells[2].strip()} | {description} | {links} |'
            seen.add(key)
assert seen == set(rows)
issue.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
replace(issue, '双设备增量见[第十三轮](validation/round13/README.md)，',
        '三款GPU大模型增量见[第十四轮](validation/round14/README.md)，双设备原始回传见[第十三轮](validation/round13/README.md)，')
replace(issue, '五轮性能仍是第二轮数据，264项测试仍是第三轮，',
        '当前大模型五轮为第十四轮本机实跑、远端各三轮为第十三轮回传，旧Nano五轮保留第二轮，264项测试仍是第三轮，')

readme = f'''# 第十四轮：本机五轮与三款 GPU 的统一大模型对照

实际执行与编辑：**2026-12-02（Asia/Shanghai）**。正文 v16；[完整实测](../../../06-9070XT与StrixHalo实测.md)统一采用 ResNet-152 v2、YOLOX-X，不再在当前性能表混用 Nano。其他六章和旧14图保持。

## 本机实际执行

同一离线交付包，未重建应用/原生DLL/模型。固定清单SHA256：

```text
{data['bundleManifestSha256']}
```

[启动记录](local-launch.json)保留完整命令、环境隔离与进程身份，[完整日志](local-five-rounds.log)直接记录真实执行输出。父PowerShell PID {launch['processId']}，执行时间 {local['start']} 至 {local['finish']}；应用及子进程PID见[summary](local/summary.json)，不存在回放历史日志或绘制假终端。

```powershell
# 在完整解压包根目录执行；与本轮参数相同
.\\Start-Validation.ps1 -Label w7900-large-five-rounds -ExpectedArch gfx1100 -Rounds 5 -Warmups 10 -Samples 30 -Batches 1,4 -Models resnet152,yolox-x
```

- Ryzen 9 5900XT，16核32线程，32GiB RAM；W7900/gfx1100，Windows11专业版Build26300，显示驱动32.0.21030.2001。PCIe工作站，链路宽度和速率未测；平衡电源方案、桌面后台仍运行，未锁时钟或功耗。
- 启动清理本机HIP/ROCm/.NET路径变量与PATH，仅当前子进程生效；包自行配置固定依赖。保留现有驱动、系统及程序缓存，不称干净冷启动。未设置线程覆盖，CPU取ORT默认值。
- 两模型、FP32、batch1/4、CPU/Host I/O/Device I/O各五个独立进程。顺序按包内固定种子随机化，GPU测试不并发。每进程先首次调用，再10次预热/30次计时，不删除任何样本。
- HIP 65,539元素三次maxAbs0。60正式进程/1,800计时样本全部通过，首次、预热与测量的输出均由应用逐元素核对。

## 原始结果和独立核对

[本机原始 ZIP](raw/{local['run']}.zip)保留原字节，SHA256：

```text
{local['returnedZipSha256']}
```

使用既有 `portable-validation/import-results.py` 和第十二轮可信交付清单重新导入；[import-audit](local/import-audit.json)为eligible=true、固定包匹配。再运行[audit-three-gpus.py](../../audit-three-gpus.py)，核对67个子进程均exit0、无超时、顺序不重叠、command/PID/stdout一致；4个独立CPU参考与60正式进程完整。全部结果文件哈希由原导入器验证。

本机共有 **{local['moduleRecordsChecked']}条**应用模块路径/哈希记录匹配交付包；HIP应用版本查询为 `{local['hipApiRuntime']}`，辅助探针原始值为 `{local['probeRuntimeRaw']}`，本机这两个版本数值对应。辅助探针没有模块路径记录，不能据此确认其DLL路径；远端版本查询差异仍按第十三轮原记录保留。实际模型与HIP应用模块身份已分别核对。

[stderr-index.json](stderr-index.json)原样收录 **{local['nonemptyStderrFiles']}个**非空stderr文件，原ZIP保留所有空/非空文件；数值PASS不等于所有原生诊断都不存在。每个模型/batch的模型SHA256和预处理输入张量SHA256与两款回传GPU全部一致。参考张量完整长度、前16值、容差、输出元素及最终误差摘要均经核对；JSON的误差摘要仅代表每个进程末次执行，不能扩大为全程误差最大值。

## 合并范围与读图

沿用[第十三轮](../round13/README.md)封存的9070XT/8060S各三轮，不重跑、不改原记录。本机五轮+远端各三轮共 **36条件 / 132正式进程 / 3,960样本**；[recomputed.json](recomputed.json)保留每个进程， [summary.csv](summary.csv)为各组全部轮次统计量的中位数、P50/吞吐观察范围和误差。

本机5900XT工作站与远端Max+ PRO395/128GiB主机不同；9070XT经USB4外接、8060S集成。驱动、CPU和连接方式不统一，反映整机部署结果，不能作为纯GPU控制变量排名。计时从预处理FP32主机NCHW到主机原始输出，含传输/复制/同步，排除图像前处理/NMS/编译/正确性检查。batch4重复固定真实照片，不评业务精度。

[performance-three-gpus.png](performance-three-gpus.png)由[matplotlib脚本](../../plot-three-gpus.py)生成；误差线是五轮/三轮观察最小至最大，非置信区间。[detections.png](local/detections.png)、[检测JSON](local/detections.json)、[分类JSON](local/classification.json)是本机最后一轮实际模型输出。它们分别是统计图和程序导出图，均不是桌面/终端截图，本轮没有新采集截图。语义目录逐轮覆盖，逐轮数值与日志仍全保留。

新三卡实验统一三条路径，未重跑旧Nano固定Host参数重放和HIP前后处理两条消融路径；旧五路径、合成输入和HWC/clamp计时保留[第二轮历史](../round2/README.md)，不与新模型混算。多架构验证DLL与原已发布gfx1100 Runtime分别标识，不能扩张原发布包支持范围。无新冷缓存、峰值显存、Profiler或生产验收。

## 编辑与交付检查

[文稿检查](editorial-checks.json)记录表格与复算一致、其他六章不变、七章/14图保持、预览无网站跳转、本地资料链接有效和round2–13未改。[本轮清单](manifest.json)记录本轮原始资料与当前文稿/脚本字节哈希。网站继续代码展示，当前Issue对照保持27+9结构，本轮不新增评论；原有回复仍保留。

三个正式源码仓库只读；所有新文件均在ROCmArticle中，根README及SoftwareDeploymentArticle为用户工作，不纳入本轮。
'''
(evidence / 'README.md').write_text(readme, encoding='utf-8', newline='\n')
agents = article.parent / 'AGENTS.md'
guidance = agents.read_text(encoding='utf-8')
heading, rest = guidance.split('\n', 1)
agents.write_text(heading + '''

## 2026-12-02 第十四轮补充（最新）

- 作者要求本机也用大参数视觉模型，与9070XT和Strix Halo共三款GPU统一比较。原交付包实际在W7900/gfx1100、5900XT/32GiB、Win11 Build26300、驱动32.0.21030.2001执行ResNet-152 v2和YOLOX-X、batch1/4、CPU/Host/Device各五轮，10预热30样本。HIP65539元素三次maxAbs0；本机60正式进程/1800样本全部通过。
- 同一5596文件固定包/模型/预处理张量身份核对。远端仍沿用12月1日各三轮，不称本轮复跑或五轮。合计36条件/132正式进程/3960样本；两个主机CPU/驱动/连接不同，不能作纯GPU控制变量排名。新三路径与旧Nano五路径/HWC-clamp口径分开，旧数据不覆盖。
- 正文v16第六节统一大模型三卡表和本机三路径表，其他六章、原标题、七章/七包/14图保持。完整结果沿用06-9070XT与StrixHalo实测.md文件名，新证据仅round14。统计图由matplotlib与真实数据绘制，检测PNG为本机末轮真实导出，均非新终端截图。
- 原多架构验证包与gfx1100发布Runtime身份分开；缓存未清、未锁功耗/时钟、无Profiler/峰值显存/业务精度。round2–13不改，三个源码只读；根README/SoftwareDeploymentArticle不暂存，不新增Issue评论。网站继续代码展示。
''' + rest, encoding='utf-8', newline='\n')
print('Updated current v16 documentation and round14 evidence notes after PASS.')
