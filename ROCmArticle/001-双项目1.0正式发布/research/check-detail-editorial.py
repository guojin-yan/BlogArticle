"""Check v17 details and record fresh results in round15 only."""
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

article = Path(__file__).resolve().parent.parent
repository = article.parents[1]
evidence = article / 'research/validation/round15'
relative = article.relative_to(repository).as_posix()
baseline = subprocess.check_output(['git', 'show', 'ed1e45a:' + relative + '/03-正文.md'], cwd=repository).decode('utf-8')
body = (article / '03-正文.md').read_text(encoding='utf-8')
assert body.splitlines()[0] == baseline.splitlines()[0]
assert re.findall(r'^## .+$', body, re.M) == re.findall(r'^## .+$', baseline, re.M)
images = re.findall(r'!\[[^\]]*\]\(([^)]+)\)', body)
assert len(images) == 14 and images == re.findall(r'!\[[^\]]*\]\(([^)]+)\)', baseline)
for image in images:
    old = subprocess.check_output(['git', 'show', 'ed1e45a:' + relative + '/' + image], cwd=repository)
    assert (article / image).read_bytes() == old
for title in ['一、', '二、', '七、']:
    pattern = '^## ' + title + r'.*?(?=^## |\Z)'
    assert re.search(pattern, body, re.M | re.S).group() == re.search(pattern, baseline, re.M | re.S).group()
intro_start, intro_end = '### HIP CSharp API：', '两个库的托管目标覆盖'
assert body[body.index(intro_start):body.index(intro_end)] == baseline[baseline.index(intro_start):baseline.index(intro_end)]
assert len(re.findall(r'www\.nuget\.org/packages/', body)) == 7
assert 'ORT CPU 的 **391.39 ms**' in body and '**16.1 倍**' in body
assert '两种推理引擎与数据路径的整体比较' in body
assert '五轮' in body and '三轮' in body and '3,960' in body
issue = (article / 'research/issue-2-当前验收对照.md').read_text(encoding='utf-8')
assert len(re.findall(r'^\| P[012]-\S+ ', issue, re.M)) == 27
assert len(re.findall(r'^\| DOD-\d+ ', issue, re.M)) == 9
assert 'v17，2026-12-03' in issue

class Preview(HTMLParser):
    def __init__(self): super().__init__(); self.links = []; self.images = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a': self.links.append(attrs.get('href', ''))
        if tag == 'img': self.images.append(attrs['src'])

preview = Preview()
html = (article / '03-正文预览.html').read_text(encoding='utf-8')
preview.feed(html)
assert '2026-12-03 · v17' in html and preview.images == images
assert not any(x.startswith(('http://', 'https://')) for x in preview.links)
deferred = {(evidence / name).resolve() for name in ['editorial-checks.json', 'manifest.json']}
navigation = own_urls = 0
for path in [article / name for name in ['03-正文.md', '05-上手与验证.md', '06-9070XT与StrixHalo实测.md',
                                         'examples/README.md', 'examples/MigraphxCompute/README.md',
                                         'portable-validation/README.md', 'research/issue-2-当前验收对照.md']] + [evidence / 'README.md']:
    text = path.read_text(encoding='utf-8')
    prose = re.sub(r'```.*?```|`[^`\n]*`', '', text, flags=re.S)
    assert not re.search(r'\]\(https?://', prose), path
    assert not re.search(r'[A-Z]:[\\/]', prose), path
    for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', text):
        if '://' in link or link.startswith('#'): continue
        target = (path.parent / unquote(link.split('#')[0])).resolve()
        assert target in deferred or target.exists(), (path, link)
        navigation += 1
for link in re.findall(r"https://github\.com/guojin-yan/BlogArticle/(?:blob|tree)/main/([^\s`<>\"']+)", body):
    assert (repository / unquote(link)).exists(), link
    own_urls += 1
for filename, key in [('reader-command-checks.json', 'status'), ('measurement-recheck.json', 'status')]:
    assert json.loads((evidence / filename).read_text(encoding='utf-8-sig'))[key] == 'PASS'
online = json.loads((evidence / 'online-checks.json').read_text(encoding='utf-8'))
assert len(online['requests']) == 25 and all(x['passed'] for x in online['requests'])
assert json.loads((evidence / 'explicit-manifest-import.json').read_text(encoding='utf-8'))['eligibleForMeasuredArticleTable']
prior = [relative + f'/research/validation/round{i}' for i in range(2, 15)]
assert not subprocess.check_output(['git', 'diff', 'ed1e45a', '--name-only', '--', *prior], cwd=repository)
result = {'status': 'PASS', 'articleVersion': 'v17', 'sections': 7, 'packages': 7,
          'preservedImageFilesAndReferences': 14, 'unchangedSections': [1, 2, 7],
          'bothProductIntroductionsUnchanged': True,
          'localNavigationChecked': navigation, 'ownRepositoryCodeUrlsResolvedLocally': own_urls,
          'externalWebsiteAnchorsInPreview': 0, 'issueTaskRows': 27, 'issueAcceptanceRows': 9,
          'onlineRequestsPassed': 25, 'priorRounds2Through14Unchanged': True,
          'deferredSelfAndManifestLinksCheckedWhenSealing': True,
          'bodySha256': hashlib.sha256((article / '03-正文.md').read_bytes()).hexdigest()}
(evidence / 'editorial-checks.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
