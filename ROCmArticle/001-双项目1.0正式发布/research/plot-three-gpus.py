"""Render audited three-GPU data; not a screenshot or GPU-only benchmark."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

root = Path(__file__).resolve().parent / 'validation/round14'
data = json.loads((root / 'recomputed.json').read_text(encoding='utf-8'))
assert data['status'] == 'PASS' and data['formalProcesses'] == 132
groups = {(g['device'], g['model'], g['batch'], g['backend']): g for g in data['groups']}
devices = ['gfx1100', 'gfx1201', 'gfx1151']
names = ['W7900 / PCIe\n5900XT; 5 rounds', '9070 XT / USB4\nMax+ PRO 395; 3 rounds', '8060S / integrated\nMax+ PRO 395; 3 rounds']
backends = ['cpu', 'gpu-host', 'gpu-device']
colors = ['#788493', '#00897b', '#4e5ca8']
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False})
fig, axes = plt.subplots(2, 2, figsize=(15, 9.0))
for column, (model, title) in enumerate([('resnet152', 'ResNet-152 v2'), ('yolox-x', 'YOLOX-X')]):
    for row, batch, metric, low, high, ylabel in [(0, 1, 'p50Ms', 'p50MinMs', 'p50MaxMs', 'Batch 1 P50 latency (ms)'), (1, 4, 'imagesPerSecond', 'ipsMin', 'ipsMax', 'Batch 4 throughput (images/s)')]:
        ax = axes[row, column]; maximum = 0
        for d, device in enumerate(devices):
            for b, backend in enumerate(backends):
                group = groups[device, model, batch, backend]
                x, value = d + (b - 1) * .24, group[metric]
                ax.bar(x, value, width=.21, color=colors[b], zorder=3)
                ax.errorbar(x, value, yerr=[[value - group[low]], [group[high] - value]], color='#263445', capsize=3, lw=1.1, zorder=4)
                ax.annotate(f'{value:.1f}', (x, group[high]), xytext=(0, 5), textcoords='offset points', ha='center', fontsize=9)
                maximum = max(maximum, group[high])
        ax.set_ylim(0, maximum * 1.22)
        ax.set_xticks(range(3), names, fontsize=9)
        ax.set_ylabel(ylabel); ax.grid(axis='y', alpha=.18, zorder=0)
        if row == 0: ax.set_title(title, weight='bold', pad=12)
fig.suptitle('C# FP32 large-model inference: three measured GPU systems', fontsize=21, weight='bold', y=.99)
fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors, ['ORT CPU (respective host)', 'MIGraphX Host I/O', 'MIGraphX Device I/O'])], loc='lower center', bbox_to_anchor=(.5, .075), ncol=3, frameon=False)
fig.text(.5, .025, 'Bars = median round statistic; whiskers = observed round min/max, not confidence intervals.\nSame bundle, model/input, FP32 and host-tensor to host-output boundary; 10 warmups + 30 samples per process.\nDifferent CPUs/drivers and connection paths; not a controlled GPU-only comparison. Compile/preprocessing/NMS excluded.', ha='center', fontsize=9, color='#41506a')
fig.subplots_adjust(top=.91, bottom=.21, hspace=.42, wspace=.25, left=.065, right=.99)
fig.savefig(root / 'performance-three-gpus.png', dpi=170, facecolor='white')
plt.close(fig)
print('Saved performance-three-gpus.png from audited measurements.')
