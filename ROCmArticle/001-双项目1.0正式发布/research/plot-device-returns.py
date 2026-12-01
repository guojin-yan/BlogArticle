"""Plot audited raw-sample summaries with matplotlib; never used as a screenshot."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

root = Path(__file__).resolve().parent / 'validation/round13'
data = json.loads((root / 'recomputed.json').read_text(encoding='utf-8'))
assert data['status'] == 'PASS' and data['formalProcesses'] == 72
groups = {(g['device'], g['model'], g['batch'], g['backend']): g for g in data['groups']}
backends = ['cpu', 'gpu-host', 'gpu-device']
colors = ['#747d8c', '#00897b', '#4e5ca8']
labels = ['ORT CPU', 'MIGraphX Host I/O', 'MIGraphX Device I/O']
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 12, 'axes.spines.top': False, 'axes.spines.right': False})
fig, axes = plt.subplots(2, 2, figsize=(13, 8.4), constrained_layout=False)
for column, (model, title) in enumerate([('resnet152', 'ResNet-152 v2'), ('yolox-x', 'YOLOX-X')]):
    for row, batch, metric, low, high, ylabel in [(0, 1, 'p50Ms', 'p50MinMs', 'p50MaxMs', 'Batch 1 P50 latency (ms)'), (1, 4, 'imagesPerSecond', 'ipsMin', 'ipsMax', 'Batch 4 throughput (images/s)')]:
        ax = axes[row, column]
        maximum = 0
        for d, device in enumerate(['gfx1201', 'gfx1151']):
            for b, backend in enumerate(backends):
                group = groups[device, model, batch, backend]
                x = d + (b - 1) * .24; value = group[metric]
                ax.bar(x, value, .21, color=colors[b], zorder=3)
                ax.errorbar(x, value, yerr=[[value - group[low]], [group[high] - value]], color='#263445', capsize=3, lw=1.2, zorder=4)
                ax.annotate(f'{value:.1f}', (x, group[high]), xytext=(0, 5), textcoords='offset points', ha='center', fontsize=10)
                maximum = max(maximum, group[high])
        ax.set_ylim(0, maximum * 1.20)
        ax.set_xticks([0, 1], ['RX 9070 XT\nUSB4 eGPU', 'Radeon 8060S\nintegrated'])
        ax.set_ylabel(ylabel); ax.grid(axis='y', alpha=.18, zorder=0)
        if row == 0: ax.set_title(title, weight='bold', pad=12)
fig.suptitle('C# FP32 inference on Windows 11', fontsize=22, weight='bold', y=.99)
fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors, labels)], loc='lower center', bbox_to_anchor=(.5, .07), ncol=3, frameon=False)
fig.text(.5, .024, 'Median of 3 processes; whiskers = observed min/max, not confidence intervals.\nHost tensor to host output, including transfers/synchronization; excludes compile, image preprocessing and NMS.\nSame Ryzen AI Max+ PRO 395 host; 10 warmups + 30 samples/process; NASA photo repeated.', ha='center', fontsize=9, color='#41506a')
fig.subplots_adjust(top=.91, bottom=.20, hspace=.43, wspace=.28, left=.08, right=.985)
fig.savefig(root / 'performance.png', dpi=170, facecolor='white')
plt.close(fig)
print('Saved audited performance.png')
