"""Static PE normal/delay import availability audit, not Windows loader emulation."""
import argparse
import json
import os
from pathlib import Path
import struct

parser = argparse.ArgumentParser()
parser.add_argument('kit', type=Path)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
kit = args.kit.resolve()
search = [kit / x for x in ['app', 'native', 'rocm/bin', 'rocm/lib/llvm/bin']]
system = Path(os.environ['SystemRoot']) / 'System32'


def imports(path):
    with path.open('rb') as file:
        def read(offset, count):
            file.seek(offset)
            return file.read(count)
        pe = struct.unpack('<I', read(0x3c, 4))[0]
        signature, machine, sections, _, _, _, optional_size, _ = struct.unpack('<4sHHIIIHH', read(pe, 24))
        if signature != b'PE\x00\x00': raise ValueError('Not PE: ' + str(path))
        optional = read(pe + 24, optional_size)
        magic = struct.unpack_from('<H', optional)[0]
        directory = 112 if magic == 0x20b else 96
        section_table = read(pe + 24 + optional_size, sections * 40)
        def offset(rva):
            for index in range(sections):
                vsize, va, raw_size, raw = struct.unpack_from('<IIII', section_table, index * 40 + 8)
                if va <= rva < va + max(vsize, raw_size): return raw + rva - va
            raise ValueError('Import RVA outside sections')
        def string(rva):
            return read(offset(rva), 512).split(b'\0', 1)[0].decode('ascii')
        result = []
        for directory_index, width, name_offset in [(1, 20, 12), (13, 32, 4)]:
            rva, size = struct.unpack_from('<II', optional, directory + directory_index * 8)
            if not rva: continue
            start = offset(rva)
            for pos in range(start, start + size, width):
                entry = read(pos, width)
                name_rva = struct.unpack_from('<I', entry, name_offset)[0]
                if not name_rva: break
                if directory_index == 13 and not (struct.unpack_from('<I', entry)[0] & 1): raise ValueError('Legacy delay VA import needs review')
                result.append((string(name_rva), 'delay' if directory_index == 13 else 'normal'))
        return machine, result


seeds = [p for directory in search[:3] for p in directory.glob('*.dll')]
seeds += [kit / 'app/RocmValidation.exe', kit / 'native/hip-probe.exe', kit / 'native/migraphx-hiprtc-driver.exe', kit / 'rocm/lib/llvm/bin/clang.exe']
visited, edges, missing = set(), [], []
queue = seeds.copy()
while queue:
    path = queue.pop().resolve()
    if path in visited: continue
    visited.add(path)
    machine, names = imports(path)
    for name, kind in names:
        if name.lower().startswith(('api-ms-', 'ext-ms-')):
            resolved = 'Windows API set'; target = None
        else:
            target = next((d / name for d in [path.parent] + search + [system] if (d / name).is_file()), None)
            resolved = str(target) if target else 'MISSING'
            if target and target.parent != system: queue.append(target)
        edge = {'importer': path.relative_to(kit).as_posix(), 'machine': hex(machine), 'import': name, 'kind': kind, 'resolved': resolved}
        edges.append(edge)
        if resolved == 'MISSING': missing.append(edge)
report = {'status': 'PASS' if not missing else 'FAIL', 'kit': str(kit), 'checkedFiles': len(visited), 'importEdges': len(edges), 'missing': missing, 'edges': edges, 'scope': 'Static ordinary/delay import availability in package search directories or Windows System32/API sets. Stops recursion at OS; no guarantee for dynamic plugin loading, ABI compatibility, a clean OS, or target GPUs.'}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: report[k] for k in ['status', 'checkedFiles', 'importEdges', 'missing']}, indent=2))
raise SystemExit(0 if not missing else 1)
