"""Recompute the returned December 1 measurements without executing received code.

The received ZIPs and reports are immutable inputs. The regular importer must
also pass against round12/bundle-manifest.json before article publication.
"""
import csv
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import statistics as stats
import struct
import zipfile

article = Path(__file__).resolve().parent.parent
out = article / 'research/validation/round13'
received = out / 'received'
trusted = (article / 'research/validation/round12/bundle-manifest.json').read_bytes()
bundle_files = {x['path'].casefold(): x for x in json.loads(trusted)['files']}
rows, runs, devices = [], [], []
expected_elements = {'resnet152': 1000, 'yolox-x': 714000}
for source in sorted((received / 'raw').glob('*.zip')):
    imported = article / 'portable-validation/.tools/returned-results-20261201' / source.stem
    audit = json.loads((imported / 'import-audit.json').read_text(encoding='utf-8'))
    assert audit['eligibleForMeasuredArticleTable'] and audit['matchesKnownDeliveredBundle']
    target = out / 'audited' / source.stem
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(imported / 'import-audit.json', target / 'import-audit.json')
    with zipfile.ZipFile(source) as archive:
        def read(name):
            return json.loads(archive.read(name).decode('utf-8-sig'))
        summary = read('summary.json')
        assert archive.read('bundle-manifest.json') == trusted
        assert summary['rounds'] == 3 and summary['samples'] == 30 and summary['warmups'] == 10
        assert summary['batches'] == [1, 4] and summary['models'] == ['resnet152', 'yolox-x']
        assert all(v is None for v in summary['inheritedSettings'].values())
        hip, selected = read('hip.json'), read('logs/hip-probe-selected.stdout.txt')['devices']
        assert len(selected) == 1
        for prop in ['name', 'architecture', 'pciBus', 'pciDevice']:
            assert selected[0][prop] == summary['selectedDevice'][prop]
        arch = summary['architecture']
        assert arch in ['gfx1201', 'gfx1151'] and hip['architecture'] == arch
        assert hip['status'] == 'PASS' and hip['count'] == 65539 and hip['repetitions'] == 3
        assert len(hip['errors']) == 3 and all(e['passed'] and e['maxAbs'] == 0 and e['failedElements'] == 0 and e['nonFiniteElements'] == 0 for e in hip['errors'])
        assert len(summary['children']) == 43
        previous = None
        children = {c['name']: c for c in summary['children']}
        for child in summary['children']:
            assert child['exitCode'] == 0 and not child['timedOut']
            started, finished = map(datetime.fromisoformat, [child['started'], child['finished']])
            assert started <= finished and (previous is None or previous <= started)
            previous = finished
            assert read('logs/' + child['name'] + '.command.json') == child
        stderr = [n for n in archive.namelist() if n.endswith('.stderr.txt')]
        assert all(not archive.read(n).strip() for n in stderr)
        module_count = 0
        settings = summary['effectiveSettings']
        kit = PureWindowsPath(settings['HIP_PATH']).parent
        def modules(values):
            global module_count
            for value in values:
                relative = PureWindowsPath(value['path']).relative_to(kit).as_posix()
                assert bundle_files[relative.casefold()]['sha256'] == value['sha256'], relative
                module_count += 1
        modules(hip['modules'])
        local_runs = []
        for name in sorted(archive.namelist()):
            match = re.fullmatch(r'(resnet152|yolox-x)-b(1|4)-r([123])-(cpu|gpu-host|gpu-device)\.json', name)
            if not match: continue
            model, batch, round_, backend = match.groups(); batch, round_ = int(batch), int(round_)
            value = read(name)
            assert value['status'] == 'PASS' and value['stage'] == 'complete'
            assert value['outputElements'] == batch * expected_elements[model]
            error = value['correctness']
            assert error['compared'] == value['outputElements'] and error['passed']
            assert error['failedElements'] == error['nonFiniteElements'] == 0
            assert error['atol'] == error['rtol'] == .001
            assert value['effectiveSettings'] == settings
            modules(value['modules'])
            refbytes = archive.read(f'{model}-b{batch}-cpu-reference.f32')
            assert len(refbytes) == value['outputElements'] * 4
            reference = struct.unpack('<16f', refbytes[:64])
            assert all(abs(x-y) <= .001 + .001 * abs(x) for x, y in zip(reference, value['actualOutputFirst16']))
            samples = value['timing']['samplesMs']; assert len(samples) == 30
            ordered = sorted(samples)
            p50, p95 = ordered[14], ordered[28]
            ips = batch * 30000 / sum(samples)
            assert p50 == value['timing']['p50Ms'] and p95 == value['timing']['p95Ms']
            assert abs(ips - value['timing']['imagesPerSecond']) < 1e-10
            child = children[name[:-5]]; assert child['processId'] == value['processId']
            stdout = archive.read('logs/' + child['stdout']).decode('utf-8')
            assert 'PASS ' in stdout and (backend == 'cpu' or selected[0]['name'] in stdout)
            row = {'run': source.stem, 'device': arch, 'model': model, 'batch': batch,
                   'backend': backend, 'round': round_, 'p50Ms': p50, 'p95Ms': p95,
                   'imagesPerSecond': ips, 'initializeMs': value['initializeMs'],
                   'firstMs': value['firstMs'], 'maxAbsFinalSummary': error['maxAbs'],
                   'modelSha256': value['modelSha256'], 'inputTensorSha256': value['inputTensorSha256'],
                   'source': name, 'zipSha256': audit['returnedZipSha256']}
            local_runs.append(row); runs.append(row)
        assert len(local_runs) == 36
        for model in expected_elements:
            for batch in [1, 4]:
                peers = [r for r in local_runs if r['model'] == model and r['batch'] == batch]
                assert len({r['inputTensorSha256'] for r in peers}) == len({r['modelSha256'] for r in peers}) == 1
                for backend in ['cpu', 'gpu-host', 'gpu-device']:
                    values = [r for r in peers if r['backend'] == backend]; assert len(values) == 3
                    rows.append({'run': source.stem, 'device': arch, 'model': model,
                                 'batch': batch, 'backend': backend,
                                 **{field: stats.median(v[field] for v in values) for field in ['p50Ms', 'p95Ms', 'imagesPerSecond', 'initializeMs', 'firstMs']},
                                 'p50MinMs': min(v['p50Ms'] for v in values), 'p50MaxMs': max(v['p50Ms'] for v in values),
                                 'ipsMin': min(v['imagesPerSecond'] for v in values), 'ipsMax': max(v['imagesPerSecond'] for v in values),
                                 'maxAbsFinalSummary': max(v['maxAbsFinalSummary'] for v in values)})
        for image in ['input.png', 'detections.png', 'detections.json', 'report.html']:
            name = 'yolox-x-gpu-device/' + image
            (target / image).write_bytes(archive.read(name))
        (target / 'classification.json').write_bytes(archive.read('resnet152-gpu-device/classification.json'))
        for name in ['operator-notes.txt', 'summary.json', 'hip.json']:
            (target / name).write_bytes(archive.read(name))
        png = received / 'figures' / ('9070xt-yolox-x.png' if arch == 'gfx1201' else 'strix-halo-yolox-x.png')
        assert png.read_bytes() == archive.read('yolox-x-gpu-device/detections.png')
        inventory = read('logs/windows-inventory.stdout.txt')
        devices.append({'run': source.stem, 'architecture': arch, 'device': selected[0],
                        'inventory': inventory, 'hipApiRuntime': hip['runtime'],
                        'probeRuntimeRaw': read('logs/hip-probe-selected.stdout.txt')['runtime'],
                        'hipCompileMs': hip['compileMs'], 'moduleRecordsChecked': module_count,
                        'emptyStderrFiles': len(stderr), 'start': summary['children'][0]['started'],
                        'finish': summary['children'][-1]['finished'], 'returnedZipSha256': audit['returnedZipSha256']})
# Supplied tables are checked as secondary reports, never used as calculation inputs.
supplied_rows = list(csv.DictReader(io.StringIO((received / 'data/summary.csv').read_text(encoding='utf-8-sig'))))
supplied_runs = list(csv.DictReader(io.StringIO((received / 'data/measurements.csv').read_text(encoding='utf-8-sig'))))
assert len(supplied_rows) == 24 and len(supplied_runs) == 72
for row in rows:
    supplied = [r for r in supplied_rows if r['run'] == row['run'] and r['model'] == row['model'] and int(r['batch']) == row['batch'] and r['backend'] == row['backend']]
    assert len(supplied) == 1
    for key, other in [('p50Ms', 'median_round_p50_ms'), ('p95Ms', 'median_round_p95_ms'), ('imagesPerSecond', 'median_round_images_per_second'), ('p50MinMs', 'min_round_p50_ms'), ('p50MaxMs', 'max_round_p50_ms')]:
        assert abs(row[key] - float(supplied[0][other])) < 1e-9
for row in runs:
    supplied = [r for r in supplied_runs if r['run'] == row['run'] and r['source'] == row['source']]
    assert len(supplied) == 1 and supplied[0]['zip_sha256'] == row['zipSha256']
    for key, other in [('p50Ms', 'p50_ms'), ('p95Ms', 'p95_ms'), ('imagesPerSecond', 'images_per_second'), ('initializeMs', 'initialize_ms'), ('firstMs', 'first_ms'), ('maxAbsFinalSummary', 'max_abs')]:
        assert abs(row[key] - float(supplied[0][other])) < 1e-9
result = {'status': 'PASS', 'scope': 'Independent offline verification of returned evidence, not a local rerun on target devices.',
          'bundleManifestSha256': hashlib.sha256(trusted).hexdigest(), 'conditions': len(rows), 'formalProcesses': len(runs),
          'timingSamples': len(runs) * 30, 'devices': devices, 'groups': rows, 'runs': runs,
          'checks': ['Both regular imports eligible and match the original delivery manifest', '72 work JSON statistics independently recomputed from 2160 raw samples', 'All 86 children match command records; no overlap within each run; all exit zero', 'HIP actual target, selected probe identity and compiler stdout agree', 'All recorded application module paths and hashes match the delivered payload', 'Final numerical summaries and first16 outputs agree with independent CPU references', 'Both supplied CSV tables exactly reproduce the raw JSON statistics', 'Both supplied detection PNGs equal the sealed Device I/O output bytes'],
          'limits': ['No target run was performed in this chat; results were returned by the operator', 'Probe reports raw 71726434, application HIP API reports 7.16.26385; the probe has no module trace, so its loaded library location cannot be established from this evidence', 'Error fields are final-output summaries, not recorded maxima across all executions', 'Each batch1 semantic demo folder is overwritten by later rounds; preserved output corresponds to the last completed round', 'Same physical host, USB4 external GPU, serial sessions, unlocked power/clock, unknown UMA reservation/TDP; no direct PCIe-slot reference', 'Repeated real NASA image tests fixed load and numerical agreement, not ImageNet/COCO accuracy']}
(out / 'recomputed.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
with (out / 'summary.csv').open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
print(json.dumps({k: result[k] for k in ['status', 'conditions', 'formalProcesses', 'timingSamples']}, indent=2))
