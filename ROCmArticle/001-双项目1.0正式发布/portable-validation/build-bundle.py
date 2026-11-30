"""Assemble an offline Windows x64 kit; only writes inside this article directory."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

root = Path(__file__).resolve().parent
article = root.parent
parser = argparse.ArgumentParser()
parser.add_argument('--hip', default='D:/AMD/ROCm/10.1.0/HIP')
parser.add_argument('--engine', default='D:/AMD/ROCm/10.1.0/MIGraphX')
parser.add_argument('--no-zip', action='store_true')
args = parser.parse_args()
hip, engine = Path(args.hip), Path(args.engine)
kit = root / '.tools/dist/ROCm-DeviceValidation-Win64'
kit.mkdir(parents=True, exist_ok=True)
downloads = root / '.tools/downloads'


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or source.stat().st_size != target.stat().st_size or source.stat().st_mtime_ns > target.stat().st_mtime_ns:
        shutil.copy2(source, target)


print('Publishing self-contained .NET application', flush=True)
subprocess.run(['dotnet', 'publish', str(root / 'ValidationTool'), '-c', 'Release', '-r', 'win-x64', '--self-contained', 'true', '-o', str(kit / 'app'), '--nologo'], check=True)
for rel in ['bin', 'include', 'lib/llvm/amdgcn/bitcode', 'share']:
    # Keep a coherent SDK family. No compiler, SDK or driver installation occurs on the target.
    print('Copying ROCm ' + rel, flush=True)
    for source in (hip / rel).rglob('*'):
        if source.is_file(): copy(source, kit / 'rocm' / source.relative_to(hip))
# ROCm RTC uses COMGR/bitcode; retain compiler binaries as well for runtime paths
# that choose an external compiler. Target users never need VS, Python or an SDK.
for source in (hip / 'lib/llvm/bin').glob('*'):
    if source.is_file(): copy(source, kit / 'rocm/lib/llvm/bin' / source.name)
for source in (hip / '.kpack').glob('*'):
    if source.is_file(): copy(source, kit / 'rocm/.kpack' / source.name)
for arch in ['gfx1151', 'gfx1201']:
    print('Adding official ' + arch + ' device data', flush=True)
    with zipfile.ZipFile(downloads / (arch + '.whl')) as archive:
        for item in archive.infolist():
            prefix = '_rocm_sdk_libraries/'
            if item.filename.startswith(prefix) and not item.is_dir():
                relative = item.filename[len(prefix):]
                if relative == '__init__.py' or relative.startswith('.devel_links/'): continue
                target = kit / 'rocm' / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists() or target.stat().st_size != item.file_size:
                    with archive.open(item) as source, target.open('wb') as dest: shutil.copyfileobj(source, dest)
        for item in archive.infolist():
            if item.filename.endswith('/METADATA'):
                target = kit / 'licenses' / (arch + '-wheel-METADATA.txt'); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(archive.read(item))
for name in ['migraphx.dll', 'migraphx_c.dll', 'migraphx_gpu.dll', 'migraphx_onnx.dll', 'migraphx_ref.dll', 'migraphx-hiprtc-driver.exe']:
    copy(engine / 'bin' / name, kit / 'native' / name)
for name in ['migraphx_device.dll', 'hip-probe.exe', 'build.json']:
    copy(root / '.tools/native' / name, kit / 'native' / name)
copy(engine / 'share/doc/migraphx/LICENSE', kit / 'licenses/MIGraphX-LICENSE')
copy(article / 'examples/MigraphxCompute/affine-relu.onnx', kit / 'models/affine-relu.onnx')
for name in ['yolox_x.onnx', 'resnet152-v2-7.onnx', 'yolox_x-b4.onnx', 'resnet152-v2-7-b4.onnx', 'models.json']: copy(downloads / name, kit / 'models' / name)
copy(article / 'research/validation/round2/inputs/astronaut.png', kit / 'inputs/astronaut.png')
copy(downloads / 'imagenet-synset.txt', kit / 'inputs/imagenet-synset.txt')
for name in ['YOLOX-LICENSE', 'ONNX-MODELS-LICENSE', 'RESNET-MODEL-README.md', 'resnet-lfs-pointer.txt', 'downloads.json']:
    copy(downloads / name, kit / 'licenses' / name)
copy(article / 'research/validation/round2/inputs/README.md', kit / 'licenses/input-original-provenance.md')
for name in ['photo-source.json', 'scikit-image-LICENSE.txt', 'skimage-data-README.txt', 'skimage-fetchers.py', 'StbImageSharp-README.md', 'StbImageWriteSharp-README.md']:
    copy(article / 'research/validation/round2/inputs' / name, kit / 'licenses' / name)
for name in ['Start-Validation.cmd', 'Start-9070XT.cmd', 'Start-StrixHalo.cmd', 'Quick-Check.cmd', 'Start-Validation.ps1', 'README.md', 'operator-notes.txt']:
    copy(root / name, kit / name)
for source in (root / 'ValidationTool').glob('*.cs'): copy(source, kit / 'source/ValidationTool' / source.name)
copy(root / 'ValidationTool/ValidationTool.csproj', kit / 'source/ValidationTool/ValidationTool.csproj')
for name in ['build-native-device.py', 'probe.cpp', 'fetch-assets.py', 'prepare-models.py', 'build-bundle.py', 'import-results.py', 'test-import-results.py', 'audit-native-imports.py']:
    copy(root / name, kit / 'source' / name)
# Application-local VC CRT files from Microsoft's redistributable directory.
redists = list(Path('C:/Program Files/Microsoft Visual Studio/18/Community/VC/Redist/MSVC').glob('*/x64/Microsoft.VC*.CRT'))
if not redists: raise RuntimeError('VC CRT redistributable directory not found')
for source in sorted(redists)[-1].glob('*.dll'):
    for relative in ['app', 'native', 'rocm/bin']: copy(source, kit / relative / source.name)
copy(Path('C:/Program Files/Microsoft Visual Studio/18/Community/Licenses/2052/Redist.txt'), kit / 'licenses/Microsoft-Redist.txt')
for package in ['jyppx.rocm.hip.csharp.api/1.0.0', 'jyppx.rocm.migraphx.csharp.api/1.0.0', 'jyppx.rocm.migraphx.csharp.api.hip.interop/1.0.0', 'microsoft.ml.onnxruntime/1.23.2', 'stbimagesharp/2.30.15', 'stbimagewritesharp/1.16.7']:
    cache = Path(os.environ['USERPROFILE']) / '.nuget/packages' / package
    for source in cache.glob('*'):
        if source.is_file() and ('license' in source.name.lower() or source.suffix == '.nuspec'):
            copy(source, kit / 'licenses/nuget' / package.replace('/', '-') / source.name)
sources = {str(p.relative_to(kit)).replace('\\', '/'): hashlib.file_digest(p.open('rb'), 'sha256').hexdigest() for p in (kit / 'source').rglob('*') if p.is_file()}
manifest = {'schema': 'rocm-portable-bundle/1', 'createdAt': dt.datetime.now(dt.timezone.utc).isoformat(), 'articleBaselineCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=article).decode().strip(), 'architectures': ['gfx1100', 'gfx1151', 'gfx1201'], 'native': 'MIGraphX 2.18 host binaries + locally rebuilt multiarch device DLL; ROCm 10.1; managed APIs 1.0.0; ORT CPU 1.23.2', 'targetValidation': {'9070XT': 'NOT RUN; await returned results', 'StrixHalo': 'NOT RUN; await returned results'}, 'sourceHashes': sources, 'files': []}
for path in sorted(kit.rglob('*')):
    if not path.is_file() or path.name in ['bundle-manifest.json', 'operator-notes.txt'] or path.relative_to(kit).parts[0] in ['results', 'cache']: continue
    manifest['files'].append({'path': path.relative_to(kit).as_posix(), 'bytes': path.stat().st_size, 'sha256': hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()})
(kit / 'bundle-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('Bundle ready: ' + str(kit), flush=True)
if not args.no_zip:
    target = kit.with_suffix('.zip')
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as archive:
        for item in manifest['files'] + [{'path': 'bundle-manifest.json'}, {'path': 'operator-notes.txt'}]:
            path = kit / item['path']; archive.write(path, kit.name + '/' + item['path'])
    (target.parent / (target.name + '.sha256')).write_text(hashlib.file_digest(target.open('rb'), 'sha256').hexdigest() + '  ' + target.name + '\n')
    print(f'ZIP: {target} ({target.stat().st_size:,} bytes)', flush=True)
