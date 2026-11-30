"""Exercise result integrity checks using a real smoke ZIP and labelled mutations.

Mutations are importer fixtures only, never device execution evidence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('result', type=Path)
parser.add_argument('--bundle-manifest', required=True, type=Path)
parser.add_argument('--report', required=True, type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parent
with zipfile.ZipFile(args.result) as archive:
    original = {n: archive.read(n) for n in archive.namelist()}
workload = sorted(n for n in original if '-r1-' in n and n.endswith('.json') and '/' not in n)[0]


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def reseal(files):
    files['result-manifest.json'] = encode({'files': [
        {'path': n, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        for n, data in files.items() if n != 'result-manifest.json']})


records = []
with tempfile.TemporaryDirectory(prefix='import-fixtures-', dir=root / '.tools') as directory:
    temporary = Path(directory)

    def check(name, files, accepted, eligible=False, seal=False, duplicate=False, incomplete_group=False):
        if seal: reseal(files)
        path = temporary / (name + '.zip')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
            for n, data in files.items(): archive.writestr(n, data)
            if duplicate: archive.writestr('summary.json', files['summary.json'])
        target = temporary / name
        process = subprocess.run([sys.executable, str(root / 'import-results.py'), str(path), '--output', str(target), '--bundle-manifest', str(args.bundle_manifest)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1'})
        passed = (process.returncode == 0) == accepted
        if accepted and process.returncode == 0:
            audit = json.loads((target / 'import-audit.json').read_text(encoding='utf-8'))
            passed &= audit['eligibleForMeasuredArticleTable'] == eligible
            if incomplete_group: passed &= any(g['status'] == 'INCOMPLETE_OR_FAILED' for g in audit['groups'])
        records.append({'case': name, 'passed': passed, 'expectedAccepted': accepted, 'exitCode': process.returncode, 'stdout': process.stdout, 'stderr': process.stderr})
        print(('PASS ' if passed else 'FAIL ') + name, flush=True)

    check('real-smoke', original.copy(), True)
    files = original.copy(); files[workload] += b'changed'
    check('changed-file-with-old-hash', files, False)
    files = original.copy(); files['../outside.txt'] = b'fixture'
    check('unsafe-path', files, False)
    files = original.copy(); files['Summary.json'] = files['summary.json']
    check('windows-case-alias', files, False)
    files = original.copy(); files['logs/../alias.txt'] = b'fixture'
    check('noncanonical-path', files, False)
    check('duplicate-zip-name', original.copy(), False, duplicate=True)
    files = original.copy(); del files[workload]
    check('missing-workload-with-valid-manifest', files, True, seal=True, incomplete_group=True)
    files = original.copy(); value = json.loads(files[workload]); value.update(status='RUNNING', stage='compile', correctness=None, timing=None, completedSamples=0)
    files[workload] = encode(value)
    summary = json.loads(files['summary.json'])
    for child in summary['children']:
        if child['name'] == workload[:-5]: child.update(exitCode=-1073741819, timedOut=False)
    files['summary.json'] = encode(summary)
    check('native-crash-checkpoint', files, True, seal=True, incomplete_group=True)
    files = original.copy(); value = json.loads(files[workload]); value['backend'] = 'wrong-backend'; files[workload] = encode(value)
    check('metadata-name-mismatch', files, False, seal=True)
    files = original.copy(); value = json.loads(files[workload]); value['modelSha256'] = '0' * 64; files[workload] = encode(value)
    check('wrong-model-identity', files, False, seal=True)
    files = original.copy(); summary = json.loads(files['summary.json']); summary['publicationEligible'] = True; files['summary.json'] = encode(summary)
    check('quick-flag-cannot-promote-to-formal', files, True, seal=True)
args.report.parent.mkdir(parents=True, exist_ok=True)
args.report.write_text(json.dumps({'scope': 'Importer fixtures derived from real smoke ZIP; no mutated file is device evidence.', 'sourceZipSha256': hashlib.file_digest(args.result.open('rb'), 'sha256').hexdigest(), 'passed': all(r['passed'] for r in records), 'cases': records}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
raise SystemExit(0 if all(r['passed'] for r in records) else 1)
