"""Rebuild only MIGraphX's six-source device DLL for three architectures.

All inputs are read-only. Outputs and copied build headers stay in ROCmArticle/.tools.
Host engine DLLs remain the original 2.18 project build; this is a separately identified
validation build, not an expansion of the published runtime package's support claims.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--source', default='D:/安装包/AMD驱动/mgx-src')
parser.add_argument('--original-build', default='D:/安装包/AMD驱动/mgx-build/engine-ascii')
parser.add_argument('--deps', default='D:/安装包/AMD驱动/mgx-build/deps')
parser.add_argument('--hip', default='D:/AMD/ROCm/10.1.0/HIP')
args = parser.parse_args()
root = Path(__file__).resolve().parent
work = root.parents[1] / '.tools/portable-native'
work.mkdir(parents=True, exist_ok=True)
src, original, deps, hip = map(Path, [args.source, args.original_build, args.deps, args.hip])
shutil.copytree(src / 'src', work / 'src', dirs_exist_ok=True)
shutil.copytree(original / 'src/include', work / 'generated', dirs_exist_ok=True)
shutil.copytree(original / 'src/targets/gpu/include', work / 'generated', dirs_exist_ok=True)
targets = work / 'generated/migraphx/gpu/device/targets.hpp'
targets.write_text(targets.read_text().replace('"gfx1100"', '"gfx1100;gfx1151;gfx1201"'), encoding='utf-8')
setup = work / 'vsenv.cmd'
setup.write_text('@echo off\ncall "C:\\Program Files\\Microsoft Visual Studio\\18\\Community\\Common7\\Tools\\VsDevCmd.bat" -arch=x64 -host_arch=x64 >nul\nset\n', encoding='ascii')
env = os.environ.copy()
for line in subprocess.check_output(['cmd.exe', '/d', '/c', str(setup)], encoding='utf-8', errors='replace').splitlines():
    if '=' in line and not line.startswith('='):
        key, value = line.split('=', 1)
        env[key] = value
env['PATH'] = str(hip / 'bin') + ';' + env['PATH']
env['HIP_PATH'] = env['ROCM_PATH'] = str(hip)
env['HIP_DEVICE_LIB_PATH'] = str(hip / 'lib/llvm/amdgcn/bitcode')
compiler = str(hip / 'lib/llvm/bin/clang++.exe')
includes = ['generated', 'src/targets/gpu/include', 'src/targets/gpu/device/include', 'src/include', 'src/op/builder/include', str(deps / 'include'), str(hip / 'include')]
flags = ['-O3', '-DNDEBUG', '-D_DLL', '-D_MT', '-Xclang', '--dependent-lib=msvcrt', '-std=c++17', '-DMIGRAPHX_HAS_EXECUTORS=1', '-DMIGRAPHX_USE_EIGEN=0', '-DMIGRAPHX_USE_TYPE_ERASED_MATCHERS=1', '-D__HIP_PLATFORM_AMD__=1', '-Dmigraphx_device_EXPORTS', '-D_CRT_SECURE_NO_WARNINGS', '-Wno-ignored-attributes', '-fno-gpu-rdc', '-Wno-cuda-compat', '-Xclang', '-fnative-half-arguments-and-returns', '-x', 'hip', '--hip-path=' + hip.as_posix(), '--offload-arch=gfx1100', '--offload-arch=gfx1151', '--offload-arch=gfx1201']
records, objects = [], []
with (work / 'build.log').open('w', encoding='utf-8') as log:
    for source in sorted((work / 'src/targets/gpu/device').glob('*.cpp')):
        obj = source.stem + '.obj'
        command = [compiler, *flags, *['-I' + p for p in includes], '-c', source.relative_to(work).as_posix(), '-o', obj]
        print('Compiling multiarch ' + source.name, flush=True)
        subprocess.run(command, env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=True)
        records.append({'command': command, 'sourceSha256': hashlib.sha256(source.read_bytes()).hexdigest()})
        objects.append(obj)
    command = [compiler, '-shared', *objects, str(original / 'lib/migraphx.lib'), str(hip / 'lib/amdhip64.lib'), '-o', 'migraphx_device.dll', '-Wl,/IMPLIB:migraphx_device.lib']
    subprocess.run(command, env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=True)
    records.append({'command': command})
out = root / '.tools/native'
out.mkdir(parents=True, exist_ok=True)
shutil.copy2(work / 'migraphx_device.dll', out)
shutil.copy2(root / 'probe.cpp', work / 'probe.cpp')
probe_command = [compiler, '-std=c++17', '-O2', '-D_DLL', '-D_MT', '-Xclang', '--dependent-lib=msvcrt', '-D__HIP_PLATFORM_AMD__=1', '-I' + str(hip / 'include'), 'probe.cpp', str(hip / 'lib/amdhip64.lib'), '-o', 'hip-probe.exe']
subprocess.run(probe_command, env=env, cwd=work, check=True)
shutil.copy2(work / 'hip-probe.exe', out)
subprocess.run([str(hip / 'lib/llvm/bin/llvm-objcopy.exe'), '--dump-section=.hip_fat=fatbin.bin', 'migraphx_device.dll'], env=env, cwd=work, check=True)
arch_list = subprocess.check_output([str(hip / 'lib/llvm/bin/clang-offload-bundler.exe'), '--type=o', '--input=fatbin.bin', '--list'], env=env, cwd=work).decode()
assert all(arch in arch_list for arch in ['gfx1100', 'gfx1151', 'gfx1201']), arch_list
notes = {}
for arch in ['gfx1100', 'gfx1151', 'gfx1201']:
    subprocess.run([str(hip / 'lib/llvm/bin/clang-offload-bundler.exe'), '--unbundle', '--type=o', '--input=fatbin.bin', '--output=' + arch + '.o', '--targets=hipv4-amdgcn-amd-amdhsa--' + arch], env=env, cwd=work, check=True)
    metadata = subprocess.check_output([str(hip / 'lib/llvm/bin/llvm-readobj.exe'), '--notes', arch + '.o'], env=env, cwd=work).decode()
    notes[arch] = [line.strip() for line in metadata.splitlines() if 'amdhsa.target:' in line]
    assert any(arch in line for line in notes[arch]), (arch, notes[arch])
value = {'builtAt': dt.datetime.now(dt.timezone.utc).isoformat(), 'architectures': ['gfx1100', 'gfx1151', 'gfx1201'], 'fatbinListing': arch_list, 'nativeEngine': 'MIGraphX 2.18 ROCm10.1; project Windows patched source; six-source device library rebuild', 'targetDeviceExecution': 'NOT RUN: no gfx1151/gfx1201 connected', 'commands': records, 'probeCommand': probe_command, 'dllSha256': hashlib.sha256((out / 'migraphx_device.dll').read_bytes()).hexdigest(), 'generatedTargetsSha256': hashlib.sha256(targets.read_bytes()).hexdigest()}
value['actualCompiledTargetNotes'] = notes
(out / 'build.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
print('Built ' + str(out), flush=True)
