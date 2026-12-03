"""Seal review artifacts and verify exact Git index bytes before commit."""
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
evidence = article / 'research/validation/round15'
manifest_path = evidence / 'manifest.json'


def record(path, base):
    content = path.read_bytes()
    return {'path': path.relative_to(base).as_posix(), 'bytes': len(content),
            'sha256': hashlib.sha256(content).hexdigest()}


if args.verify_index:
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for base, key in [(repository, 'sources'), (evidence, 'files')]:
        for entry in manifest[key]:
            target = (base / entry['path']).relative_to(repository).as_posix()
            content = subprocess.check_output(['git', 'show', ':' + target], cwd=repository)
            assert len(content) == entry['bytes'] and hashlib.sha256(content).hexdigest() == entry['sha256'], target
    assert manifest_path.read_bytes() == subprocess.check_output(['git', 'show', ':' + manifest_path.relative_to(repository).as_posix()], cwd=repository)
    print(f'PASS: {len(manifest["sources"]) + len(manifest["files"])} source/evidence files and manifest match exact staged bytes.')
else:
    checks = json.loads((evidence / 'editorial-checks.json').read_text(encoding='utf-8'))
    assert checks['status'] == 'PASS' and checks['articleVersion'] == 'v17'
    assert checks['bodySha256'] == hashlib.sha256((article / '03-正文.md').read_bytes()).hexdigest()
    sources = [article.parent / 'README.md'] + [article / name for name in [
        '00-文章规划.md', '01-事实与来源.md', '03-正文.md', '03-正文预览.html',
        '04-编辑记录.md', '05-上手与验证.md', '06-9070XT与StrixHalo实测.md',
        'examples/README.md', 'examples/MigraphxCompute/README.md', 'examples/run-round2.ps1',
        'portable-validation/README.md', 'portable-validation/import-results.py',
        'research/build-preview.py', 'research/issue-2-当前验收对照.md',
        'research/review-article-details.py', 'research/recheck-sealed-measurements.py',
        'research/check-reader-paths.ps1', 'research/check-detail-editorial.py', 'research/seal-detail-review.py',
    ]]
    manifest = {'schema': 'article-detail-review-round15/1', 'articleBaseline': 'ed1e45a',
                'createdAt': datetime.now(timezone.utc).isoformat(), 'articleVersion': 'v17',
                'scope': 'Editorial, path and controlled script checks, original measurement recheck and browser observation. No new GPU execution or saved screenshot evidence.',
                'sources': [record(p, repository) for p in sources],
                'files': [record(p, evidence) for p in sorted(evidence.rglob('*')) if p.is_file() and p != manifest_path]}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', (evidence / 'README.md').read_text(encoding='utf-8')):
        assert (evidence / link).exists(), link
    print(f'Sealed {len(manifest["sources"])} source records and {len(manifest["files"])} review artifacts.')
