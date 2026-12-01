# 第十三轮：接收 9070 XT / Strix Halo 实测结果

实测：**2026-12-01**；离线接收核对及编辑：**2026-12-02（Asia/Shanghai）**。本窗口未重连目标设备运行。正文更新 v15，完整可读结果见[双设备实测](../../../06-9070XT与StrixHalo实测.md)。

## 收到什么

用户提供 `Windows-CSharp-HIP-API-双设备测试资料-20261201.zip`，原包 SHA256：

```text
174dd994128dd2942d56e2ea7c46622ff5bfea1f0c47137494a6ae457f4ab79f
```

[received](received/README.md) 保留全部12个归档条目的原始字节，包括报告、配图、CSV、两份原始结果ZIP和操作者先前生成的审计；[接收清单](received-manifest.json)记录其大小与哈希。原外层ZIP留在本地ignored目录，内层ZIP已入库；路径安全与全部CRC通过。原报告中的网站超链接是接收原文，不改写原始证据；新编辑文稿继续代码展示网站。

- [9070 XT 原始 ZIP](received/raw/9070xt-20261201-172501-ff2973.zip)：`8ca17f5560aba992079d0113d29dd4d2fe7ec6e2612d26d8af913bef12a44629`。
- [Strix Halo 原始 ZIP](received/raw/strix-halo-20261201-180354-18e186.zip)：`1d8defb100c109eb23acf37f3a2a640ccc97bcdc6a5452d1ef93ed8ebcdad7bc`。

## 独立核对

先用原有 `portable-validation/import-results.py`，以第十二轮存档的交付清单为可信输入，分别重新导入。两份结果均 `PASS`、`eligibleForMeasuredArticleTable=true`、`matchesKnownDeliveredBundle=true`，各36个正式进程；没有执行返回包中的程序或把其报告结论直接当核对结果。

随后运行[复算脚本](../../audit-device-returns.py)，输出[recomputed.json](recomputed.json)及[summary.csv](summary.csv)：

- 24条件、72正式进程、2,160样本的P50/P95和吞吐逐项复算，与提供的两份CSV完全一致；不剔除样本或择优。
- 每个模型/batch的CPU/GPU模型及输入身份一致，参考张量长度、前16个输出与容差一致；全部最终摘要超差及非有限数为0。代码会每次校验完整输出，返回JSON只保留末次误差摘要，不能称为全部执行的最大误差。
- 两份HIP检查各65,539元素、三次maxAbs0；真实选择探针、编译stdout、架构及PCI标识一致。两组共86个子进程均正常退出且无超时，与command记录一致；每组内按顺序执行。
- 应用记录的1,044条模块路径及SHA256均匹配交付包。两组各44个stderr文件均空；只陈述这两份封存结果，不推导历史错误全部消除。
- 提供的两张YOLOX-X PNG分别与原ZIP中最后一轮Device输出字节一致；已提取的图、分类和检测JSON另放在 `audited` 中。语义输出目录会逐轮覆盖，因此该图不代表每一轮独立留图，更不是终端截图。

两份本次独立审计与环境摘录：

| 设备 | 本次审计 | HIP与环境 | 实际输出 |
| --- | --- | --- | --- |
| 9070 XT | [import-audit.json](audited/9070xt-20261201-172501-ff2973/import-audit.json) | [summary](audited/9070xt-20261201-172501-ff2973/summary.json) · [hip](audited/9070xt-20261201-172501-ff2973/hip.json) | [检测](audited/9070xt-20261201-172501-ff2973/detections.json) · [分类](audited/9070xt-20261201-172501-ff2973/classification.json) |
| 8060S | [import-audit.json](audited/strix-halo-20261201-180354-18e186/import-audit.json) | [summary](audited/strix-halo-20261201-180354-18e186/summary.json) · [hip](audited/strix-halo-20261201-180354-18e186/hip.json) | [检测](audited/strix-halo-20261201-180354-18e186/detections.json) · [分类](audited/strix-halo-20261201-180354-18e186/classification.json) |

## 配置与版本范围

实际为同一 Ryzen AI Max+ PRO 395 / 128GiB / Windows11 Build26300 主机，9070XT经UGREEN CM980 USB4显卡坞外接，8060S集成于Strix Halo。驱动32.0.32029.2010、交流电、平衡方案；BIOS UMA和TDP档位未知。两次测试先后进行，没有直插显卡参考，不是两台独立主机的对比。操作者备注为按用户要求的Codex自动运行，不是独立人类试用。

应用加载的HIP DLL文件版本10.0.3684.0，C#查询7.16.26385；辅助枚举进程输出原值71726434。辅助进程没有模块路径记录，无法仅凭该输出确定其所加载的库位置；不把它与应用查询合并成一个版本。模型及HIP计算应用的模块哈希已匹配，设备标识与实际GPU编译记录也已匹配；差异保留在原始日志及本次复核中。

通过范围仅是11月30日独立交付的MIGraphX2.18多架构组合，ROCm10.1、managedAPI1.0.0、FP32两个模型和HIP示例。原已发布gfx1100 Runtime没有被替换或扩张。重复真实照片不评业务精度；无冷缓存、锁频/功耗、峰值显存、内核Profiler或生产验收。

## 文章变更与绘图

正文前五节产品定位、用法和案例保持；第三节发布包描述补一句与新验证包的区别。第六节新增两模型介绍、HIP/数值结论、四行Device性能表、USB4/同机/计时口径，完整对照放配套文章。正文全部网站仍是代码，原标题、七章、七包和旧14张图片引用保留，预览同步v15。

[performance.png](performance.png)由matplotlib根据复算数据生成，保留[绘图源码](../../plot-device-returns.py)，明确误差线为三轮观察范围、非置信区间；用户提供的原性能图单独原样保留在received，不冒充可复现源码。本轮没有新增桌面截图，不重绘任何终端或模型结果。

round2–12原始证据不改；三个正式源码仓库只读，根README与SoftwareDeploymentArticle不纳入。第十一轮Issue回复保留，本轮不新增评论或关闭Issue。
