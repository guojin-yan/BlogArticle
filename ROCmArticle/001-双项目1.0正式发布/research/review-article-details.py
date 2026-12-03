"""Review current reader-facing details without changing old measured evidence."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.request

article = Path(__file__).resolve().parent.parent
output = article / 'research/validation/round15'
output.mkdir(parents=True, exist_ok=True)
body = (article / '03-正文.md').read_text(encoding='utf-8')
packages = re.findall(r'www\.nuget\.org/packages/([^/`\s]+)/([0-9.]+)', body)
assert len(packages) == 7
requests = [
    {'kind': 'nuget-version', 'package': name, 'version': version,
     'url': f'https://api.nuget.org/v3-flatcontainer/{name.lower()}/index.json'}
    for name, version in packages
]
urls = set(re.findall(r"https://[^\s`<>\"']+", body))
for url in sorted(urls):
    if 'www.nuget.org/' in url or 'github.com/guojin-yan/BlogArticle/' in url:
        continue
    requests.append({'kind': 'reader-source-url', 'url': url})


def check(spec):
    result = dict(spec)
    try:
        request = urllib.request.Request(spec['url'], headers={'User-Agent': 'BlogArticle-detail-review/1'},
                                         method='GET' if spec['kind'] == 'nuget-version' else 'HEAD')
        with urllib.request.urlopen(request, timeout=25) as response:
            result.update(status=response.status, finalUrl=response.url)
            if spec['kind'] == 'nuget-version':
                content = response.read()
                result['indexSha256'] = hashlib.sha256(content).hexdigest()
                result['versionExists'] = spec['version'] in json.loads(content)['versions']
            result['passed'] = response.status == 200 and result.get('versionExists', True)
    except Exception as error:
        result.update(passed=False, error=str(error))
    return result


with ThreadPoolExecutor(max_workers=8) as pool:
    results = list(pool.map(check, requests))
snapshot = {'reviewedAt': datetime.now(timezone.utc).isoformat(),
            'scope': 'Public NuGet version indices and article source URLs only. No GPU rerun.',
            'requests': results}
(output / 'online-checks.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'requests': len(results), 'passed': sum(x['passed'] for x in results),
                  'unresolved': [x for x in results if not x['passed']]}, ensure_ascii=False, indent=2))
