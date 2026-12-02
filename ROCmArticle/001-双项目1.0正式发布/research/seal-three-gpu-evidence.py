"""Hash current three-GPU evidence, or verify its exact staged Git bytes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--verify-index', action='store_true')
args = parser.parse_args()
article = Path(__file__).resolve().parent.parent
repository = article.parents[1]
evidence = article / 'research/validation/round14'


def record(path, relative_to):
    content = path.read_bytes()
    return {'path': path.relative_to(relative_to).as_posix(), 'bytes': len(content),
            'sha256': hashlib.sha256(content).hexdigest()}


if args.verify_index:
    manifest = json.loads((evidence / 'manifest.json').read_text(encoding='utf-8'))
    for base, key in [(repository, 'sources'), (evidence, 'files')]:
        for entry in manifest[key]:
            relative = (base / entry['path']).relative_to(repository).as_posix()
            content = subprocess.check_output(['git', 'show', ':' + relative], cwd=repository)
            assert len(content) == entry['bytes'], relative
            assert hashlib.sha256(content).hexdigest() == entry['sha256'], relative
    current = (evidence / 'manifest.json').read_bytes()
    staged = subprocess.check_output(['git', 'show', ':' + (evidence / 'manifest.json').relative_to(repository).as_posix()], cwd=repository)
    assert current == staged
    print(f'PASS: {len(manifest["sources"]) + len(manifest["files"])} staged files match exact evidence/source byte hashes; manifest also matches.')
else:
    data = json.loads((evidence / 'recomputed.json').read_text(encoding='utf-8'))
    checks = json.loads((evidence / 'editorial-checks.json').read_text(encoding='utf-8'))
    launch = json.loads((evidence / 'local-launch.json').read_text(encoding='utf-8'))
    assert data['status'] == checks['status'] == 'PASS'
    assert launch['state'] == 'FINISHED' and launch['exitCode'] == 0
    assert hashlib.file_digest((evidence / 'local-five-rounds.log').open('rb'), 'sha256').hexdigest() == launch['logSha256']
    assert not subprocess.check_output(['git', 'diff', '5648329', '--name-only', '--',
                                       *[(article.relative_to(repository) / f'research/validation/round{i}').as_posix() for i in range(2, 14)]], cwd=repository)
    sources = [article.parent / 'README.md'] + [article / name for name in [
        '00-文章规划.md', '01-事实与来源.md', '03-正文.md', '03-正文预览.html',
        '04-编辑记录.md', '05-上手与验证.md', '06-9070XT与StrixHalo实测.md',
        'portable-validation/README.md', 'portable-validation/import-results.py',
        'research/build-preview.py', 'research/issue-2-当前验收对照.md',
        'research/run-local-large-models.py', 'research/audit-three-gpus.py',
        'research/build-three-gpu-report.py', 'research/finalize-three-gpu-docs.py',
        'research/plot-three-gpus.py', 'research/check-three-gpu-editorial.py',
        'research/seal-three-gpu-evidence.py',
    ]]
    manifest = {
        'schema': 'article-validation-round14/1', 'createdAt': datetime.now(timezone.utc).isoformat(),
        'localBenchmarkDate': '2026-12-02', 'returnedBenchmarkDate': '2026-12-01',
        'articleVersion': 'v16', 'articleBaseline': '5648329',
        'scope': 'Actual local W7900 five-round large-model execution; remote GPU three-round evidence reused without re-execution. No new screenshots.',
        'bundleManifestSha256': data['bundleManifestSha256'],
        'priorAuditedDataSha256': data['priorAuditedDataSha256'],
        'localResultZipSha256': data['devices'][0]['returnedZipSha256'],
        'conditions': 36, 'formalProcesses': 132, 'timingSamples': 3960,
        'sources': [record(p, repository) for p in sources],
        'files': [record(p, evidence) for p in sorted(evidence.rglob('*')) if p.is_file() and p.name != 'manifest.json'],
    }
    (evidence / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for source in [evidence / 'README.md', article / '03-正文.md', article / '06-9070XT与StrixHalo实测.md', article / '05-上手与验证.md']:
        for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', source.read_text(encoding='utf-8')):
            if '://' in link or link.startswith('#'): continue
            assert (source.parent / link.split('#')[0]).exists(), (source, link)
    print(f'Sealed {len(manifest["sources"])} source records and {len(manifest["files"])} round14 files.')
