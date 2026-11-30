"""Fetch pinned public model/device assets into .tools; nothing is installed."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
import urllib.request

root = Path(__file__).resolve().parent
cache = root / '.tools/downloads'
cache.mkdir(parents=True, exist_ok=True)
assets = {
    'gfx1201.whl': 'https://stable.repo.amd.com/rocm/whl-next/rocm-sdk-device-gfx1201/rocm_sdk_device_gfx1201-10.1.0-py3-none-win_amd64.whl',
    'gfx1151.whl': 'https://stable.repo.amd.com/rocm/whl-next/rocm-sdk-device-gfx1151/rocm_sdk_device_gfx1151-10.1.0-py3-none-win_amd64.whl',
    'yolox_x.onnx': 'https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_x.onnx',
    'resnet152-v2-7.onnx': 'https://media.githubusercontent.com/media/onnx/models/refs/heads/main/validated/vision/classification/resnet/model/resnet152-v2-7.onnx',
    'imagenet-synset.txt': 'https://raw.githubusercontent.com/onnx/models/main/validated/vision/classification/synset.txt',
    'YOLOX-LICENSE': 'https://raw.githubusercontent.com/Megvii-BaseDetection/YOLOX/0.1.1rc0/LICENSE',
    'ONNX-MODELS-LICENSE': 'https://raw.githubusercontent.com/onnx/models/main/LICENSE',
    'RESNET-MODEL-README.md': 'https://raw.githubusercontent.com/onnx/models/main/validated/vision/classification/resnet/README.md',
    'resnet-lfs-pointer.txt': 'https://raw.githubusercontent.com/onnx/models/main/validated/vision/classification/resnet/model/resnet152-v2-7.onnx',
}
sizes = {'yolox_x.onnx': 396142663, 'resnet152-v2-7.onnx': 241503848}
expected_hashes = {
    'resnet152-v2-7.onnx': '40fb3f6dd313ba786a2c8077a0ef7d7b4afeda5d037365400d3a7fbc2b1bee64',
    'yolox_x.onnx': 'c892d7aaf1c4746d8a4d675bec669a4db4f434b4ee1efb654bc9b353379c7c55',
    'gfx1151.whl': 'fae4c7c597a632dbc73ad6f986c0554fce951e4d85900ff7c61102004a06fcda',
    'gfx1201.whl': '56085e8f865b6b96c230fe8d1731074103553d0d958a31be13907d01e558fd0e',
}


def ranged(name, url):
    directory = cache / (name + '.chunks')
    directory.mkdir(exist_ok=True)
    size = sizes[name]
    chunk_size = 2 * 1024 * 1024
    def get(index):
        start = index * chunk_size
        end = min(size - 1, start + chunk_size - 1)
        path = directory / str(index)
        if path.exists() and path.stat().st_size == end - start + 1:
            return
        for attempt in range(8):
            try:
                request = urllib.request.Request(url + ('&' if '?' in url else '?') + f'chunk={start}', headers={'Range': f'bytes={start}-{end}', 'User-Agent': 'ROCmArticle-validation-kit', 'Accept-Encoding': 'identity'})
                with urllib.request.urlopen(request, timeout=90) as response:
                    if response.status != 206 or not response.headers.get('Content-Range', '').startswith(f'bytes {start}-'):
                        raise ValueError('Server did not return the requested byte range')
                    raw = response.read()
                if len(raw) != end - start + 1:
                    raise ValueError('Incomplete range')
                path.write_bytes(raw)
                if index % 20 == 0: print(f'{name}: chunk {index}', flush=True)
                return
            except Exception:
                if attempt == 7: raise
                time.sleep(2)
    count = (size + chunk_size - 1) // chunk_size
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(get, range(count)))
    with (cache / name).open('wb') as stream:
        for index in range(count): stream.write((directory / str(index)).read_bytes())


def download(item):
    name, url = item
    final = cache / name
    if not final.exists() and name in sizes:
        ranged(name, url)
    if not final.exists():
        part = final.with_suffix(final.suffix + '.part')
        for attempt in range(6):
            try:
                start = part.stat().st_size if part.exists() else 0
                request = urllib.request.Request(url, headers={'User-Agent': 'ROCmArticle-validation-kit', **({'Range': f'bytes={start}-'} if start else {})})
                with urllib.request.urlopen(request, timeout=60) as response:
                    append = start > 0 and response.status == 206
                    with part.open('ab' if append else 'wb') as stream:
                        while chunk := response.read(4 * 1024 * 1024):
                            stream.write(chunk)
                part.replace(final)
                break
            except Exception as error:
                print(f'{name}: retry {attempt + 1}: {error}', flush=True)
                if attempt == 5:
                    raise
                time.sleep(2)
    sha = hashlib.file_digest(final.open('rb'), 'sha256').hexdigest()
    if name in expected_hashes and sha != expected_hashes[name]: raise ValueError('Pinned asset hash mismatch: ' + name)
    print(f'{name}: {final.stat().st_size:,} bytes, sha256={sha}', flush=True)
    return {'name': name, 'url': url, 'bytes': final.stat().st_size, 'sha256': sha}


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(download, assets.items()))
    (cache / 'downloads.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
