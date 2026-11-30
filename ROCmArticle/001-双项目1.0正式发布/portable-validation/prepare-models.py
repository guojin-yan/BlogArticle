"""Create explicit batch=4 ONNX variants without changing learned weights.

YOLOX's official export has three constant [1,85,-1] reshape targets; update
those together with graph I/O. Validate CPU per-image equivalence before release.
Requires onnx only on the packaging host, never on the target machine.
"""
import hashlib
import json
import math
import sys
from pathlib import Path
import onnx
from onnx import numpy_helper

root = Path(__file__).resolve().parent
cache = root / '.tools/downloads'
records = []
for filename in (sys.argv[1:] or ['resnet152-v2-7.onnx', 'yolox_x.onnx']):
    path = cache / filename
    model = onnx.load(path)
    original = hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()
    inputs = [{'name': x.name, 'shape': [d.dim_value or d.dim_param for d in x.type.tensor_type.shape.dim]} for x in model.graph.input if x.name not in {t.name for t in model.graph.initializer}]
    outputs = [{'name': x.name, 'shape': [d.dim_value or d.dim_param for d in x.type.tensor_type.shape.dim]} for x in model.graph.output]
    if len(inputs) != 1: raise ValueError('Expected single input')
    changes = []
    removed_intermediate_shapes = 0
    for item in list(model.graph.input) + list(model.graph.output):
        if item.name in {t.name for t in model.graph.initializer}: continue
        dim = item.type.tensor_type.shape.dim[0]
        dim.ClearField('dim_param'); dim.dim_value = 4
    if filename == 'yolox_x.onnx':
        names = {node.input[1] for node in model.graph.node if node.op_type == 'Reshape'}
        for index, tensor in enumerate(model.graph.initializer):
            if tensor.name in names:
                shape = numpy_helper.to_array(tensor).copy()
                if list(shape) != [1, 85, -1]: raise ValueError('Upstream reshape export changed')
                shape[0] = 4
                model.graph.initializer[index].CopyFrom(numpy_helper.from_array(shape, tensor.name))
                changes.append(tensor.name)
        if len(changes) != 3: raise ValueError('Expected exactly 3 YOLOX raw-grid reshape constants')
        # Traced intermediate value_info still describes batch=1. Leaving it in
        # a batch=4 graph makes ORT infer contradictory shapes (e.g. 2100/8400).
        # Remove only redundant shape metadata; nodes and learned weights stay.
        removed_intermediate_shapes = len(model.graph.value_info)
        del model.graph.value_info[:]
    else:
        initializers = {t.name: numpy_helper.to_array(t) for t in model.graph.initializer}
        for node in model.graph.node:
            if node.op_type == 'Reshape' and list(initializers.get(node.input[1], [])) != [0, -1]:
                raise ValueError('Unrecognized ResNet reshape; expected [0,-1] which preserves incoming batch')
    onnx.checker.check_model(model, full_check=True)
    derived = path.with_name(path.stem + '-b4.onnx')
    onnx.save(model, derived)
    records.append({'file': filename, 'originalSha256': original, 'originalBytes': path.stat().st_size, 'initializerElements': sum(math.prod(t.dims) for t in model.graph.initializer), 'inputs': inputs, 'outputs': outputs, 'batch4File': derived.name, 'batch4Sha256': hashlib.file_digest(derived.open('rb'), 'sha256').hexdigest(), 'batch4ChangedIntegerReshapeNames': changes, 'batch4RemovedStaleIntermediateShapeRecords': removed_intermediate_shapes, 'learnedWeightsChanged': False, 'batch4Qualification': 'Shape adaptation; CPU batch4 vs four batch1 outputs must be checked on packaging host; target GPU correctness checked independently during run.'})
(cache / 'models.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
print(json.dumps(records, indent=2))
