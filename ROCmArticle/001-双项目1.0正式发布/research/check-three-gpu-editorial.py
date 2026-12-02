"""Verify current prose against audited measurements and preserve prior evidence."""
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import subprocess

article = Path(__file__).resolve().parent.parent
repository = article.parents[1]
relative_article = article.relative_to(repository).as_posix()
evidence = article / 'research/validation/round14'
data = json.loads((evidence / 'recomputed.json').read_text(encoding='utf-8'))
assert data['status'] == 'PASS' and data['formalProcesses'] == 132 and data['timingSamples'] == 3960
body = (article / '03-正文.md').read_text(encoding='utf-8')
report = (article / '06-9070XT与StrixHalo实测.md').read_text(encoding='utf-8')
issue = (article / 'research/issue-2-当前验收对照.md').read_text(encoding='utf-8')
assert len(re.findall(r'^\| P[012]-\S+ ', issue, re.M)) == 27
assert len(re.findall(r'^\| DOD-\d+ ', issue, re.M)) == 9
baseline = subprocess.check_output(['git', 'show', '5648329:' + relative_article + '/03-正文.md'], cwd=repository).decode('utf-8')
assert re.findall(r'^## .+$', body, re.M) == re.findall(r'^## .+$', baseline, re.M)
for title in ['一、', '二、', '三、', '四、', '五、', '七、']:
    pattern = r'^## ' + title + r'.*?(?=^## |\Z)'
    assert re.search(pattern, body, re.M | re.S).group() == re.search(pattern, baseline, re.M | re.S).group(), title
images = re.findall(r'!\[[^\]]*\]\(([^)]+)\)', body)
assert images == re.findall(r'!\[[^\]]*\]\(([^)]+)\)', baseline)
assert '### 五轮实际模型测量\n' not in body
assert '14.773' not in body and '5.228' not in body and '合成 RGB 输入' not in body
assert '五轮' in body and '三轮' in body and '3,960' in body
assert 'USB4' in body and '5900XT' in body and 'PRO 395' in body
for group in data['groups']:
    if group['backend'] == 'gpu-device':
        metric = group['p50Ms'] if group['batch'] == 1 else group['imagesPerSecond']
        assert f'{metric:.2f}' in body, group
    for metric in ['p50Ms', 'p95Ms', 'imagesPerSecond']:
        assert f'{group[metric]:.2f}' in report, group
class Preview(HTMLParser):
    def __init__(self): super().__init__(); self.external = []; self.images = []
    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == 'a' and values.get('href', '').startswith(('https://', 'http://')): self.external.append(values['href'])
        if tag == 'img': self.images.append(values['src'])
preview = Preview(); preview.feed((article / '03-正文预览.html').read_text(encoding='utf-8'))
assert not preview.external and preview.images == images
assert 'v16，W7900 / 9070 XT / 8060S' in (article / '03-正文预览.html').read_text(encoding='utf-8')
navigation = 0
deferred = [evidence / 'editorial-checks.json', evidence / 'manifest.json']
for path in [article / '03-正文.md', article / '06-9070XT与StrixHalo实测.md', article / '05-上手与验证.md', evidence / 'README.md']:
    text = path.read_text(encoding='utf-8')
    stripped = re.sub(r'```.*?```|`[^`\n]*`', '', text, flags=re.S)
    assert not re.search(r'\]\(https?://', stripped), path
    assert not re.search(r'[A-Z]:[\\/]', stripped), path
    for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', text):
        if '://' in link or link.startswith('#'): continue
        target = (path.parent / link.split('#')[0]).resolve()
        assert target in deferred or target.exists(), (path, link)
        navigation += 1
old = [relative_article + f'/research/validation/round{i}' for i in range(2, 14)]
assert not subprocess.check_output(['git', 'diff', '5648329', '--name-only', '--', *old], cwd=repository)
result = {'status': 'PASS', 'articleVersion': 'v16', 'sections': 7, 'preservedImageReferences': len(images),
          'issueTaskRows': 27, 'issueAcceptanceRows': 9,
          'otherSixSectionsUnchanged': True, 'oldNanoPerformanceRowsRemovedFromCurrentArticle': True,
          'threeGpuAndLocalFiveRoundNumbersMatchAuditedData': True,
          'externalWebsiteAnchorsInPreview': 0, 'localNavigationChecked': navigation,
          'generatedManifestAndThisCheckLinksDeferredToFinalSealing': True,
          'priorRounds2Through13Unchanged': True,
          'currentBodySha256': hashlib.file_digest((article / '03-正文.md').open('rb'), 'sha256').hexdigest()}
(evidence / 'editorial-checks.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
