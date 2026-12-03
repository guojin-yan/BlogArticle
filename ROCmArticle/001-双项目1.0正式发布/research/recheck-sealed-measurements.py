"""Independently reread all 132 measured runs; never rewrite earlier evidence."""
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import zipfile

article = Path(__file__).resolve().parent.parent
evidence = article / 'research/validation'
output = evidence / 'round15'
audited = json.loads((evidence / 'round14/recomputed.json').read_text(encoding='utf-8'))
trusted = (evidence / 'round12/bundle-manifest.json').read_bytes()
payload = {x['path'].casefold(): x['sha256'] for x in json.loads(trusted)['files']}
rows = {}
checks = []
for device in audited['devices']:
    arch, rounds = device['architecture'], device['rounds']
    folder = 'round14/raw' if arch == 'gfx1100' else 'round13/received/raw'
    path = evidence / folder / (device['run'] + '.zip')
    assert hashlib.file_digest(path.open('rb'), 'sha256').hexdigest() == device['returnedZipSha256']
    count = modules = files = 0
    with zipfile.ZipFile(path) as archive:
        def read(name): return json.loads(archive.read(name).decode('utf-8-sig'))
        assert archive.read('bundle-manifest.json') == trusted
        manifest = read('result-manifest.json')['files']
        assert {x['path'] for x in manifest} == set(archive.namelist()) - {'result-manifest.json'}
        for entry in manifest:
            content = archive.read(entry['path'])
            assert len(content) == entry['bytes'] and hashlib.sha256(content).hexdigest() == entry['sha256']
            files += 1
        summary = read('summary.json')
        assert summary['status'] == 'PASS' and summary['rounds'] == rounds
        assert summary['warmups'] == 10 and summary['samples'] == 30
        assert all(x['exitCode'] == 0 and not x['timedOut'] for x in summary['children'])
        hip = read('hip.json')
        assert hip['status'] == 'PASS' and hip['count'] == 65539 and len(hip['errors']) == 3
        assert all(x['passed'] and x['maxAbs'] == 0 for x in hip['errors'])
        for name in archive.namelist():
            match = re.fullmatch(r'(resnet152|yolox-x)-b(1|4)-r([1-9]\d*)-(cpu|gpu-host|gpu-device)\.json', name)
            if not match: continue
            model, batch, round_, backend = match.groups(); batch, round_ = int(batch), int(round_)
            assert 1 <= round_ <= rounds
            value = read(name); times = value['timing']['samplesMs']
            assert value['status'] == 'PASS' and value['stage'] == 'complete'
            assert len(times) == value['completedSamples'] == 30
            assert all(math.isfinite(t) and t > 0 for t in times)
            error = value['correctness']
            assert error['passed'] and error['failedElements'] == error['nonFiniteElements'] == 0
            assert error['compared'] == value['outputElements'] == batch * (1000 if model == 'resnet152' else 714000)
            assert error['atol'] == error['rtol'] == .001
            ordered = sorted(times)
            p50, p95 = ordered[14], ordered[28]
            ips = batch * 30000 / sum(times)
            assert p50 == value['timing']['p50Ms'] and p95 == value['timing']['p95Ms']
            assert math.isclose(ips, value['timing']['imagesPerSecond'], rel_tol=1e-12)
            previous = next(x for x in audited['runs'] if x['device'] == arch and x['source'] == name)
            assert previous['p50Ms'] == p50 and previous['p95Ms'] == p95
            assert math.isclose(previous['imagesPerSecond'], ips, rel_tol=1e-12)
            assert previous['modelSha256'] == value['modelSha256']
            assert previous['inputTensorSha256'] == value['inputTensorSha256']
            rows.setdefault((arch, model, batch, backend), []).append({
                'p50Ms': p50, 'p95Ms': p95, 'imagesPerSecond': ips,
                'initializeMs': value['initializeMs'], 'firstMs': value['firstMs'],
                'modelHash': value['modelSha256'], 'inputHash': value['inputTensorSha256']})
            for module in value['modules']:
                # Bundle-root-relative lookup, independent of a machine's drive or directory.
                normalized = module['path'].replace('\\', '/').casefold()
                candidates = [key for key in payload if normalized.endswith('/' + key)]
                assert len(candidates) == 1 and payload[candidates[0]] == module['sha256']
                modules += 1
            count += 1
    assert count == 12 * rounds
    checks.append({'architecture': arch, 'rounds': rounds, 'formalProcesses': count,
                   'samples': count * 30, 'originalZipSha256': device['returnedZipSha256'],
                   'manifestFilesVerified': files, 'formalApplicationModuleRecordsVerified': modules})

report = (article / '06-9070XT与StrixHalo实测.md').read_text(encoding='utf-8')
body = (article / '03-正文.md').read_text(encoding='utf-8')
model_names = {'resnet152': 'ResNet-152 v2', 'yolox-x': 'YOLOX-X'}
backends = {'cpu': 'ORT CPU', 'gpu-host': 'GPU Host I/O', 'gpu-device': 'GPU Device I/O'}
for (arch, model, batch, backend), runs in rows.items():
    old = next(x for x in audited['groups'] if (x['device'], x['model'], x['batch'], x['backend']) == (arch, model, batch, backend))
    assert len(runs) == old['rounds']
    for metric in ['p50Ms', 'p95Ms', 'imagesPerSecond', 'initializeMs', 'firstMs']:
        assert statistics.median(x[metric] for x in runs) == old[metric]
    assert min(x['p50Ms'] for x in runs) == old['p50MinMs']
    assert max(x['p50Ms'] for x in runs) == old['p50MaxMs']
    expected_row = f"| {model_names[model]} | {batch} | {backends[backend]} | {old['p50Ms']:.2f} | {old['p95Ms']:.2f} | {old['p50MinMs']:.2f}–{old['p50MaxMs']:.2f} | {old['imagesPerSecond']:.2f} |"
    assert report.count(expected_row) == 1, expected_row
for model in model_names:
    for batch in [1, 4]:
        relevant = [x for key, values in rows.items() if key[1:3] == (model, batch) for x in values]
        assert len({x['modelHash'] for x in relevant}) == len({x['inputHash'] for x in relevant}) == 1
        label, metric, unit = ('batch=1 P50', 'p50Ms', 'ms') if batch == 1 else ('batch=4 吞吐', 'imagesPerSecond', '张/秒')
        groups = [next(x for x in audited['groups'] if (x['device'], x['model'], x['batch'], x['backend']) == (arch, model, batch, 'gpu-device')) for arch in ['gfx1100', 'gfx1201', 'gfx1151']]
        row = f'| {model_names[model]}，{label} | ' + ' | '.join(f'{x[metric]:.2f} {unit}' for x in groups) + ' |'
        assert body.count(row) == 1, row
assert len(rows) == 36 and sum(x['formalProcesses'] for x in checks) == 132
result = {'status': 'PASS', 'scope': 'Offline recheck of immutable original ZIPs, not new GPU execution.',
          'devices': checks, 'conditions': 36, 'formalProcesses': 132, 'timingSamples': 3960,
          'fullReportRowsChecked': 36, 'mainArticleDeviceRowsChecked': 4,
          'sameModelAndInputHashesAcrossAllThreeGpus': True}
(output / 'measurement-recheck.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
