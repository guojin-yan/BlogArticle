"""Audit a five-round W7900 result and combine it with immutable round13 data."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import statistics
import struct
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('local_result', type=Path)
parser.add_argument('--local-import', type=Path, required=True)
args = parser.parse_args()
article = Path(__file__).resolve().parent.parent
out = article / 'research/validation/round14'
out.mkdir(exist_ok=True, parents=True)
trusted_bytes = (article / 'research/validation/round12/bundle-manifest.json').read_bytes()
payload = {item['path'].casefold(): item for item in json.loads(trusted_bytes)['files']}
remote_path = article / 'research/validation/round13/recomputed.json'
remote = json.loads(remote_path.read_text(encoding='utf-8'))
assert remote['status'] == 'PASS' and remote['formalProcesses'] == 72
assert remote['bundleManifestSha256'] == hashlib.sha256(trusted_bytes).hexdigest()
imported = json.loads((args.local_import / 'import-audit.json').read_text(encoding='utf-8'))
assert imported['eligibleForMeasuredArticleTable'] and imported['matchesKnownDeliveredBundle']
assert imported['actualWorkloadRuns'] == imported['expectedWorkloadRuns'] == 60
assert imported['returnedZipSha256'] == hashlib.file_digest(args.local_result.open('rb'), 'sha256').hexdigest()
with zipfile.ZipFile(args.local_result) as archive:
    def read(name): return json.loads(archive.read(name).decode('utf-8-sig'))
    summary = read('summary.json')
    assert archive.read('bundle-manifest.json') == trusted_bytes
    assert summary['rounds'] == 5 and summary['samples'] == 30 and summary['warmups'] == 10
    assert summary['models'] == ['resnet152', 'yolox-x'] and summary['batches'] == [1, 4]
    assert summary['status'] == 'PASS' and summary['architecture'] == 'gfx1100'
    assert all(v is None for v in summary['inheritedSettings'].values())
    assert 'W7900' in summary['selectedDevice']['name']
    selected = read('logs/hip-probe-selected.stdout.txt')['devices']
    assert len(selected) == 1
    for prop in ['name', 'architecture', 'pciBus', 'pciDevice']:
        assert selected[0][prop] == summary['selectedDevice'][prop]
    children = {c['name']: c for c in summary['children']}
    assert len(children) == 67
    finished = None
    for child in summary['children']:
        assert child['exitCode'] == 0 and not child['timedOut']
        start, end = map(datetime.fromisoformat, [child['started'], child['finished']])
        assert start <= end and (finished is None or finished <= start)
        finished = end
        assert read('logs/' + child['name'] + '.command.json') == child
    inventory_command = read('logs/windows-inventory.command.json')
    assert inventory_command['exitCode'] == 0 and not inventory_command['timedOut']
    hip = read('hip.json')
    assert hip['status'] == 'PASS' and hip['architecture'] == 'gfx1100'
    assert hip['count'] == 65539 and hip['repetitions'] == 3
    assert len(hip['errors']) == 3 and all(x['passed'] and x['maxAbs'] == 0 and x['failedElements'] == x['nonFiniteElements'] == 0 for x in hip['errors'])
    kit = PureWindowsPath(summary['effectiveSettings']['HIP_PATH']).parent
    modules_checked = 0
    def modules(values):
        global modules_checked
        for value in values:
            relative = PureWindowsPath(value['path']).relative_to(kit).as_posix()
            assert payload[relative.casefold()]['sha256'] == value['sha256'], relative
            modules_checked += 1
    modules(hip['modules'])
    for model in ['resnet152', 'yolox-x']:
        for batch in [1, 4]:
            reference_name = f'{model}-b{batch}-reference'
            reference_run = read(reference_name + '.json')
            assert reference_run['status'] == 'PASS' and reference_run['stage'] == 'complete'
            assert reference_run['backend'] == 'cpu' and reference_run['warmups'] == 0
            assert reference_run['completedSamples'] == reference_run['requestedSamples'] == 1
            assert reference_run['correctness']['passed'] and reference_run['correctness']['maxAbs'] == 0
            assert reference_run['processId'] == children[reference_name]['processId']
            modules(reference_run['modules'])
    runs, groups = [], []
    for name in sorted(archive.namelist()):
        match = re.fullmatch(r'(resnet152|yolox-x)-b(1|4)-r([1-5])-(cpu|gpu-host|gpu-device)\.json', name)
        if not match: continue
        model, batch, round_, backend = match.groups(); batch, round_ = int(batch), int(round_)
        value = read(name); error = value['correctness']
        assert value['status'] == 'PASS' and value['stage'] == 'complete'
        assert value['outputElements'] == batch * (1000 if model == 'resnet152' else 714000)
        assert error['passed'] and error['failedElements'] == error['nonFiniteElements'] == 0
        assert error['compared'] == value['outputElements'] and error['atol'] == error['rtol'] == .001
        assert value['effectiveSettings'] == summary['effectiveSettings']
        modules(value['modules'])
        reference_run = read(f'{model}-b{batch}-reference.json')
        assert reference_run['modelSha256'] == value['modelSha256']
        assert reference_run['inputTensorSha256'] == value['inputTensorSha256']
        samples = value['timing']['samplesMs']
        assert len(samples) == 30 and all(math.isfinite(t) and t > 0 for t in samples)
        ordered = sorted(samples); p50, p95 = ordered[14], ordered[28]
        ips = batch * 30000 / sum(samples)
        assert p50 == value['timing']['p50Ms'] and p95 == value['timing']['p95Ms']
        assert math.isclose(ips, value['timing']['imagesPerSecond'], rel_tol=1e-12)
        reference = archive.read(f'{model}-b{batch}-cpu-reference.f32')
        assert len(reference) == value['outputElements'] * 4
        assert all(abs(x-y) <= .001 + .001 * abs(x) for x, y in zip(struct.unpack('<16f', reference[:64]), value['actualOutputFirst16']))
        child = children[name[:-5]]; assert child['processId'] == value['processId']
        stdout = archive.read('logs/' + child['stdout']).decode('utf-8')
        assert 'PASS ' in stdout and (backend == 'cpu' or selected[0]['name'] in stdout)
        runs.append({'run': args.local_result.stem, 'device': 'gfx1100', 'model': model, 'batch': batch,
                     'backend': backend, 'round': round_, 'p50Ms': p50, 'p95Ms': p95, 'imagesPerSecond': ips,
                     'initializeMs': value['initializeMs'], 'firstMs': value['firstMs'],
                     'maxAbsFinalSummary': error['maxAbs'], 'modelSha256': value['modelSha256'],
                     'inputTensorSha256': value['inputTensorSha256'], 'source': name,
                     'zipSha256': imported['returnedZipSha256']})
    assert len(runs) == 60
    for model in ['resnet152', 'yolox-x']:
        for batch in [1, 4]:
            peers = [r for r in runs if r['model'] == model and r['batch'] == batch]
            remote_peers = [r for r in remote['runs'] if r['model'] == model and r['batch'] == batch]
            assert len({r['modelSha256'] for r in peers + remote_peers}) == 1
            assert len({r['inputTensorSha256'] for r in peers + remote_peers}) == 1
            for backend in ['cpu', 'gpu-host', 'gpu-device']:
                values = [r for r in peers if r['backend'] == backend]; assert len(values) == 5
                groups.append({'run': args.local_result.stem, 'device': 'gfx1100', 'model': model, 'batch': batch,
                               'backend': backend, 'rounds': 5,
                               **{field: statistics.median(v[field] for v in values) for field in ['p50Ms', 'p95Ms', 'imagesPerSecond', 'initializeMs', 'firstMs']},
                               'p50MinMs': min(v['p50Ms'] for v in values), 'p50MaxMs': max(v['p50Ms'] for v in values),
                               'ipsMin': min(v['imagesPerSecond'] for v in values), 'ipsMax': max(v['imagesPerSecond'] for v in values),
                               'maxAbsFinalSummary': max(v['maxAbsFinalSummary'] for v in values)})
    stderr = {n: archive.read(n).decode('utf-8', errors='replace') for n in archive.namelist() if n.endswith('.stderr.txt') and archive.read(n).strip()}
    # Keep upstream diagnostics exactly; a passing result is not a claim of empty stderr.
    (out / 'stderr-index.json').write_text(json.dumps({'nonemptyFiles': len(stderr), 'contents': stderr}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    local_dir = out / 'local'
    local_dir.mkdir(exist_ok=True)
    for name in ['summary.json', 'hip.json', 'operator-notes.txt', 'yolox-x-gpu-device/detections.json', 'yolox-x-gpu-device/detections.png', 'resnet152-gpu-device/classification.json']:
        target = local_dir / Path(name).name; target.write_bytes(archive.read(name))
    (local_dir / 'import-audit.json').write_bytes((args.local_import / 'import-audit.json').read_bytes())
    local_device = {'run': args.local_result.stem, 'architecture': 'gfx1100', 'rounds': 5,
                    'device': selected[0], 'inventory': read('logs/windows-inventory.stdout.txt'),
                    'hipApiRuntime': hip['runtime'], 'probeRuntimeRaw': read('logs/hip-probe-selected.stdout.txt')['runtime'],
                    'hipCompileMs': hip['compileMs'], 'moduleRecordsChecked': modules_checked,
                    'nonemptyStderrFiles': len(stderr), 'start': summary['children'][0]['started'],
                    'finish': summary['children'][-1]['finished'], 'returnedZipSha256': imported['returnedZipSha256']}
result = {'status': 'PASS', 'scope': 'Actual local five-round W7900 measurement combined with independently audited returned three-round GPU results.',
          'bundleManifestSha256': hashlib.sha256(trusted_bytes).hexdigest(),
          'priorAuditedDataSha256': hashlib.file_digest(remote_path.open('rb'), 'sha256').hexdigest(),
          'conditions': 36, 'formalProcesses': 132, 'timingSamples': 3960,
          'devices': [local_device] + [{**d, 'rounds': 3} for d in remote['devices']],
          'groups': groups + [{**g, 'rounds': 3} for g in remote['groups']], 'runs': runs + remote['runs'],
          'crossDeviceModelAndInputHashesMatch': True,
          'limits': ['W7900: Ryzen 9 5900XT workstation, five rounds; RX9070XT/8060S: Ryzen AI Max+ PRO395 host, three rounds',
                     'Different CPUs/drivers and USB4 external versus workstation PCIe/integrated paths; not a controlled GPU-only comparison',
                     'Same bundle, FP32, model/input hashes, batch and host-tensor to host-output boundary; fixed real photo repeated',
                     'Final-output error summaries are not maxima over every invocation; preserved semantic image is the last round',
                     'Existing caches retained; no clock/power control, clean cold start, peak VRAM or business-accuracy evaluation']}
(out / 'recomputed.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
with (out / 'summary.csv').open('w', newline='', encoding='utf-8') as stream:
    writer = csv.DictWriter(stream, fieldnames=list(result['groups'][0])); writer.writeheader(); writer.writerows(result['groups'])
print(json.dumps({k: result[k] for k in ['status', 'conditions', 'formalProcesses', 'timingSamples']}, indent=2))
