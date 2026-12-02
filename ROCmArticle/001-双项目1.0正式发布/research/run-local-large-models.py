"""Run five real local rounds using the unchanged delivered offline kit."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--kit', type=Path, required=True)
parser.add_argument('--evidence', type=Path, required=True)
args = parser.parse_args()
kit, evidence = args.kit.resolve(), args.evidence.resolve()
article = Path(__file__).resolve().parent.parent
trusted = (article / 'research/validation/round12/bundle-manifest.json').read_bytes()
assert (kit / 'bundle-manifest.json').read_bytes() == trusted
assert str(kit).isascii(), 'Use an ASCII kit directory for the Windows native toolchain.'
evidence.mkdir(parents=True, exist_ok=True)
log_path = evidence / 'local-five-rounds.log'
if log_path.exists(): raise SystemExit('Do not overwrite earlier benchmark evidence.')
(kit / 'operator-notes.txt').write_text(
    'Device exact model: AMD Radeon PRO W7900 / gfx1100; verify against actual HIP probe.\n'
    'Host: local Windows workstation, Ryzen 9 5900XT; inventory is collected by the kit.\n'
    'Connection: local PCIe workstation GPU; no external dock. Link width/speed not measured.\n'
    'Power/TDP/performance mode: active Windows power plan collected; clocks/temperature/TDP not locked.\n'
    'Other apps: existing desktop/background processes left running; no idle or isolated host claim.\n'
    'Operator: Codex actual local run at the user request; no independent human acceptance.\n'
    'Method: five rounds, 10 warmups and 30 samples per backend; both models and batch=1,4.\n'
    'Caches: existing kit/driver caches retained; not a clean cold start.\n', encoding='utf-8')
env = os.environ.copy()
removed = ['HIP_PATH', 'ROCM_PATH', 'HIP_DEVICE_LIB_PATH', 'ROCBLAS_TENSILE_LIBPATH', 'HIPBLASLT_TENSILE_LIBPATH', 'DOTNET_ROOT', 'DOTNET_ROOT_X64']
for name in removed: env.pop(name, None)
windows = Path(os.environ['SystemRoot'])
env['PATH'] = ';'.join(map(str, [windows / 'System32', windows, windows / 'System32/WindowsPowerShell/v1.0']))
command = [str(windows / 'System32/WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(kit / 'Start-Validation.ps1'), '-Label', 'w7900-large-five-rounds', '-ExpectedArch', 'gfx1100', '-Rounds', '5', '-Warmups', '10', '-Samples', '30', '-Batches', '1,4', '-Models', 'resnet152,yolox-x']
started = datetime.now().astimezone().isoformat()
record = {'started': started, 'command': command, 'kitManifestSha256': hashlib.sha256(trusted).hexdigest(), 'path': env['PATH'], 'removedHostRuntimeVariables': removed, 'inheritedThreadSettings': {n: os.environ.get(n) for n in ['OMP_NUM_THREADS', 'OMP_WAIT_POLICY', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS']}, 'state': 'RUNNING'}
record_path = evidence / 'local-launch.json'
with log_path.open('w', encoding='utf-8') as log:
    process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    record['processId'] = process.pid
    record_path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print('Started actual five-round benchmark. PID:', process.pid, 'Log:', log_path, flush=True)
    result = process.wait()
record.update(state='FINISHED', finished=datetime.now().astimezone().isoformat(), exitCode=result, logSha256=hashlib.file_digest(log_path.open('rb'), 'sha256').hexdigest())
record_path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('Actual benchmark exit:', result, flush=True)
print(log_path.read_text(encoding='utf-8')[-2200:], flush=True)
raise SystemExit(result)
