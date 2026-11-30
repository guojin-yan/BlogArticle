"""Validate a returned result ZIP and preserve it without overwriting previous runs."""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path, PurePosixPath
import statistics
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('zip', type=Path)
parser.add_argument('--output', type=Path)
parser.add_argument('--bundle-manifest', type=Path, help='Manifest from the exact delivered kit; defaults to the local assembled kit')
args = parser.parse_args()
raw_hash = hashlib.file_digest(args.zip.open('rb'), 'sha256').hexdigest()
root = Path(__file__).resolve().parent
trusted_manifest = args.bundle_manifest or root / '.tools/dist/ROCm-DeviceValidation-Win64/bundle-manifest.json'
target = args.output or root.parent / 'research/validation/device-returns' / (args.zip.stem + '-' + raw_hash[:8])
if target.exists(): raise SystemExit('Output already exists; previous evidence will not be overwritten: ' + str(target))
with zipfile.ZipFile(args.zip) as archive:
    names = archive.namelist()
    if len(names) != len({n.casefold() for n in names}): raise ValueError('Duplicate ZIP paths (including Windows case aliases)')
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if path.is_absolute() or '..' in path.parts or '\\' in info.filename or ':' in info.filename: raise ValueError('Unsafe ZIP path')
        canonical = path.as_posix() + ('/' if info.is_dir() else '')
        if canonical != info.filename or any(p.endswith(('.', ' ')) or any(c in p for c in '<>"|?*') or p.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))} for p in path.parts): raise ValueError('Unsafe or ambiguous Windows ZIP path')
        if info.file_size > 2 * 1024**3: raise ValueError('Unexpected oversized result file')
    if sum(x.file_size for x in archive.infolist()) > 4 * 1024**3: raise ValueError('Unexpected result ZIP size')
    if names == ['bootstrap.json']:
        failure = json.loads(archive.read('bootstrap.json').decode('utf-8-sig'))
        if failure.get('status') != 'FAILED_TO_START': raise ValueError('Invalid bootstrap failure')
        target.mkdir(parents=True)
        archive.extractall(target)
        (target / 'import-audit.json').write_text(json.dumps({'returnedZipSha256': raw_hash, 'eligibleForMeasuredArticleTable': False, 'status': 'FAILED_TO_START', 'allReturnedFileHashesVerified': False, 'meaning': 'Bootstrap diagnostic only; no workload ran.'}, indent=2) + '\n')
        print('Imported bootstrap failure; no benchmark results: ' + str(target))
        raise SystemExit(0)
    manifest = json.loads(archive.read('result-manifest.json'))
    summary = json.loads(archive.read('summary.json'))
    listed = {item['path'] for item in manifest['files']}
    if len(listed) != len(manifest['files']): raise ValueError('Duplicate manifest paths')
    if listed != {n for n in names if not n.endswith('/') and n != 'result-manifest.json'}: raise ValueError('Manifest does not cover every returned file')
    for item in manifest['files']:
        data = archive.read(item['path'])
        if len(data) != item['bytes'] or hashlib.sha256(data).hexdigest() != item['sha256']: raise ValueError('Result hash mismatch: ' + item['path'])
    bundle = archive.read('bundle-manifest.json') if 'bundle-manifest.json' in names else None
    if bundle is not None and hashlib.sha256(bundle).hexdigest() != summary['bundleManifestSha256']: raise ValueError('Bundle identity mismatch')
    bundle_trusted = bundle is not None and trusted_manifest.is_file() and trusted_manifest.read_bytes() == bundle
    expected_files = {x['path']: x for x in json.loads(bundle)['files']} if bundle else {}
    children = {x['name']: x for x in summary['children']}
    if len(children) != len(summary['children']): raise ValueError('Duplicate child process names')
    workload = []
    for name in names:
        if '/' in name or not name.endswith('.json') or not re.search(r'-r\d+-', name): continue
        value = json.loads(archive.read(name))
        if 'backend' not in value: continue
        match = re.fullmatch(r'(resnet152|yolox-x)-b(1|4)-r([1-9]\d*)-(cpu|gpu-host|gpu-device)\.json', name)
        if not match: raise ValueError('Unrecognized workload identity: ' + name)
        model, batch, round_number, backend = match.groups()
        if value['model'] != model or value['batch'] != int(batch) or value['backend'] != backend or int(round_number) > summary['rounds']: raise ValueError('Workload metadata/name mismatch: ' + name)
        if model not in summary['models'] or int(batch) not in summary['batches']: raise ValueError('Unexpected workload: ' + name)
        model_file = 'yolox_x' if model == 'yolox-x' else 'resnet152-v2-7'
        model_file = 'models/' + model_file + ('-b4' if batch == '4' else '') + '.onnx'
        if value['modelSha256'] != expected_files.get(model_file, {}).get('sha256') or value['inputImageSha256'] != expected_files.get('inputs/astronaut.png', {}).get('sha256'): raise ValueError('Workload asset identity differs from bundle: ' + name)
        samples = value.get('timing', {}).get('samplesMs', []) if value.get('timing') else []
        if samples:
            if any(not math.isfinite(s) or s <= 0 for s in samples): raise ValueError('Invalid timing sample: ' + name)
            ordered = sorted(samples)
            if value['timing']['p50Ms'] != ordered[math.ceil(.5 * len(samples)) - 1] or value['timing']['p95Ms'] != ordered[math.ceil(.95 * len(samples)) - 1]: raise ValueError('Quantile mismatch: ' + name)
        correctness = value.get('correctness') or {}
        child = children.get(name[:-5], {})
        passed = value['status'] == 'PASS' and correctness.get('passed') is True and value.get('completedSamples') == summary['samples'] and len(samples) == summary['samples'] and child.get('exitCode') == 0 and child.get('timedOut') is False and value['warmups'] == summary['warmups']
        if passed and (value['correctness']['failedElements'] or value['correctness']['nonFiniteElements']): raise ValueError('Contradictory correctness status: ' + name)
        if passed and (correctness['atol'] != .001 or correctness['rtol'] != .001 or correctness['compared'] != value['outputElements']): raise ValueError('Unexpected numerical criterion: ' + name)
        if samples and not math.isclose(value['timing']['imagesPerSecond'], int(batch) * 1000 * len(samples) / sum(samples), rel_tol=1e-12): raise ValueError('Throughput mismatch: ' + name)
        workload.append({'file': name, 'model': value['model'], 'batch': value['batch'], 'backend': value['backend'], 'passed': passed, 'p50Ms': value['timing']['p50Ms'] if samples else None, 'p95Ms': value['timing']['p95Ms'] if samples else None, 'imagesPerSecond': value['timing']['imagesPerSecond'] if samples else None, 'initializeMs': value['initializeMs'], 'inputTensorSha256': value['inputTensorSha256'], 'modelSha256': value['modelSha256']})
    expected = len(summary['models']) * len(summary['batches']) * summary['rounds'] * 3
    group = []
    for model in summary['models']:
        for batch in summary['batches']:
            peers = [w for w in workload if w['model'] == model and w['batch'] == batch]
            if len({x['inputTensorSha256'] for x in peers}) > 1 or len({x['modelSha256'] for x in peers}) > 1: raise ValueError('CPU/GPU model or input identity differs')
            for backend in ['cpu', 'gpu-host', 'gpu-device']:
                rows = [w for w in peers if w['backend'] == backend]
                valid = len(rows) == summary['rounds'] and all(w['passed'] for w in rows)
                group.append({'model': model, 'batch': batch, 'backend': backend, 'status': 'PASS' if valid else 'INCOMPLETE_OR_FAILED', 'rounds': len(rows), 'medianRoundP50Ms': statistics.median(w['p50Ms'] for w in rows) if valid else None, 'medianRoundImagesPerSecond': statistics.median(w['imagesPerSecond'] for w in rows) if valid else None})
    hip_passed = 'hip.json' in names and json.loads(archive.read('hip.json')).get('status') == 'PASS'
    children_passed = bool(children) and all(c['exitCode'] == 0 and not c['timedOut'] for c in children.values())
    eligible = bundle_trusted and hip_passed and children_passed and summary['publicationEligible'] and summary['status'] == 'PASS' and len(workload) == expected and all(w['passed'] for w in workload) and all(g['status'] == 'PASS' for g in group) and summary['rounds'] >= 3 and summary['samples'] >= 30 and summary['warmups'] >= 10
    target.mkdir(parents=True)
    archive.extractall(target)
report = {'importedAt': dt.datetime.now(dt.timezone.utc).isoformat(), 'returnedZipSha256': raw_hash, 'hardwareArchitecture': summary['architecture'], 'selectedDevice': summary['selectedDevice'], 'declaredStatus': summary['status'], 'eligibleForMeasuredArticleTable': eligible, 'allReturnedFileHashesVerified': True, 'matchesKnownDeliveredBundle': bundle_trusted, 'expectedWorkloadRuns': expected, 'actualWorkloadRuns': len(workload), 'groups': group, 'runs': workload, 'meaning': 'Numerical agreement and measurements are scoped to this returned run; no independent accuracy or production acceptance. File hashes detect changes; they do not authenticate an operator or prove execution independently.'}
(target / 'import-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
lines = ['# 设备回传核对', '', f"设备架构：`{summary['architecture']}`；原始状态：`{summary['status']}`；满足正式测量条件：`{eligible}`。", '', '| 模型 | Batch | 路径 | 状态 | 各轮 P50 中位数 ms | 图片/秒中位数 |', '| --- | --- | --- | --- | --- | --- |']
for item in group:
    lines.append(f"| {item['model']} | {item['batch']} | {item['backend']} | {item['status']} | {item['medianRoundP50Ms']} | {item['medianRoundImagesPerSecond']} |")
lines += ['', '全部原始文件与失败保留；模型/输入身份一致及数值判据是比较前提。仅在同批量、同精度与同计时边界下比较，不能据此报告业务精度或纯 Kernel 加速比。']
(target / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('Imported and verified: ' + str(target))
print('Eligible for measured article table: ' + str(eligible))
