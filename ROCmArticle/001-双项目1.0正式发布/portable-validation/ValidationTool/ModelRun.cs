using System.Diagnostics;
using JYPPX.ROCm.HipSharp;
using JYPPX.ROCm.MIGraphXSharp;
using JYPPX.ROCm.MIGraphX.CSharp.API.HIP.Interop;
using Microsoft.ML.OnnxRuntime;
using Microsoft.ML.OnnxRuntime.Tensors;
using StbImageSharp;

static class ModelRun
{
    public static int Run(Dictionary<string, string> args, string kit)
    {
        string id = args["model"], backend = args["backend"], output = args["output"];
        int batch = int.Parse(args["batch"]), samples = int.Parse(args["samples"]), warmups = int.Parse(args["warmups"]);
        var spec = id == "yolox-x" ? new Spec("yolox_x.onnx", 640, "images") : new Spec("resnet152-v2-7.onnx", 224, "data");
        string model = Path.Combine(kit, "models", batch == 4 ? spec.File.Replace(".onnx", "-b4.onnx") : spec.File), imagePath = Path.Combine(kit, "inputs/astronaut.png");
        var stage = "initializing"; var times = new List<double>();
        var input = Prepare(imagePath, spec.Size, batch, id == "yolox-x");
        string inputHash = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(Data.Bytes(input))).ToLowerInvariant();
        string modelHash = Data.Hash(model), imageHash = Data.Hash(imagePath);
        object[] modules = Array.Empty<object>();
        double initializeMs = 0, firstMs = 0; float[]? first = null; Data.Error? error = null;
        bool referenceExists = File.Exists(args["reference"]);
        var dims = new[] { batch, 3, spec.Size, spec.Size };
        void Save(string status, string? message = null)
        {
            Data.Write(output, new { status, stage, message, date = DateTimeOffset.Now, model = id, modelSha256 = modelHash, inputImageSha256 = imageHash, inputTensorSha256 = inputHash, inputShape = dims, backend, batch, initializeMs, firstMs, requestedSamples = samples, warmups, completedSamples = times.Count, timing = times.Count > 0 ? Data.Timing(times, batch) : null, correctness = error, outputElements = first?.Length, actualOutputFirst16 = first?.Take(16), modules, processId = Environment.ProcessId,
                effectiveSettings = new[] { "HIP_PATH", "HIP_DEVICE_LIB_PATH", "ROCBLAS_TENSILE_LIBPATH", "HIPBLASLT_TENSILE_LIBPATH", "MIOPEN_CUSTOM_CACHE_DIR", "MIOPEN_USER_DB_PATH", "HIP_VISIBLE_DEVICES" }.ToDictionary(k => k, Environment.GetEnvironmentVariable),
                precision = "FP32; fastMath=false; exhaustiveTune=false", cpuPolicy = "ORT CPU only; intra/inter-op threads=0 (runtime default), sequential graph",
                boundary = "Preprocessed host float NCHW tensor to host float output; CPU: ORT Run and output materialization; GPU Host: argument/map creation, implicit transfers, Run, sync, ToArray; GPU Device: H2D, RunDeviceIntoAsync (includes required D2D output copy), D2H, sync and host array; reusable buffers excluded. Decode/resize/normalization/semantic decode/NMS/compile excluded.",
                repeatedInput = "Same real NASA photo repeated within batch; throughput workload, not an accuracy dataset", cacheCold = "NOT TESTED", memoryScope = "No process peak VRAM measurement; no inference that UMA allocation equals dedicated VRAM" });
        }
        Save("RUNNING");
        try
        {
            Func<float[]> invoke;
            using var cleanup = new Cleanup();
            var clock = Stopwatch.StartNew();
            if (backend == "cpu")
            {
                var options = cleanup.Own(new SessionOptions { ExecutionMode = ExecutionMode.ORT_SEQUENTIAL, IntraOpNumThreads = 0, InterOpNumThreads = 0 });
                var cpu = cleanup.Own(new InferenceSession(model, options));
                string inputName = cpu.InputMetadata.Keys.Single();
                var inputs = new[] { NamedOnnxValue.CreateFromTensor(inputName, new DenseTensor<float>(input, dims)) };
                invoke = () => { using var values = cpu.Run(inputs); return values.Single().AsTensor<float>().ToArray(); };
            }
            else
            {
                var hip = cleanup.Own(new HipRuntime()); hip.Initialize(); hip.GetDevice(0).MakeCurrent();
                string native = Path.Combine(kit, "native/migraphx_c.dll");
                var onnx = cleanup.Own(new MIGraphXOnnxOptions(native)); onnx.SetInputParameterShape(spec.Input, dims.Select(x => (long)x).ToArray());
                var program = cleanup.Own(MIGraphXProgram.ParseOnnxBuffer(File.ReadAllBytes(model), onnx));
                var inputName = program.GetParameterShapes().Keys.Single();
                var shape = program.GetParameterShapes()[inputName];
                var target = cleanup.Own(new MIGraphXTarget(native, "gpu"));
                var compile = cleanup.Own(new MIGraphXCompileOptions(native, offloadCopy: backend == "gpu-host", fastMath: false, exhaustiveTune: false));
                stage = "compile"; Save("RUNNING");
                Console.WriteLine($"Compiling {id} batch={batch} {backend} on {hip.GetDevices().First()}");
                program.Compile(target, compile);
                if (backend == "gpu-host")
                {
                    invoke = () => { using var arg = MIGraphXArgument.Create(native, shape, input); using var map = new MIGraphXParameterMap(native); map.Add(inputName, arg); using var values = program.Run(map); hip.Synchronize(); return values[0].ToArray<float>(); };
                }
                else
                {
                    var stream = cleanup.Own(hip.CreateStream());
                    var inputBytes = Data.Bytes(input);
                    var deviceInput = cleanup.Own(hip.Allocate((ulong)inputBytes.Length));
                    var outputShape = program.GetOutputShapes().Single();
                    var deviceOutput = cleanup.Own(hip.Allocate((ulong)outputShape.ByteCount));
                    var outputBytes = new byte[checked((int)outputShape.ByteCount)];
                    var bindings = new List<MIGraphXHipDeviceInput> { new(inputName, shape, deviceInput) };
                    foreach (var parameter in program.GetParameterShapes().Where(p => p.Key != inputName))
                    {
                        var buffer = cleanup.Own(hip.Allocate((ulong)parameter.Value.ByteCount)); bindings.Add(new(parameter.Key, parameter.Value, buffer));
                    }
                    invoke = () =>
                    {
                        deviceInput.CopyFromAsync(inputBytes, stream);
                        using var run = program.RunDeviceIntoAsync(bindings, new[] { deviceOutput }, stream);
                        deviceOutput.CopyToAsync(outputBytes, stream); run.Synchronize();
                        return Data.Floats(outputBytes);
                    };
                }
            }
            initializeMs = clock.Elapsed.TotalMilliseconds;
            stage = "first-execution"; Save("RUNNING"); clock.Restart(); first = invoke(); firstMs = clock.Elapsed.TotalMilliseconds;
            modules = Data.Modules();
            if (backend == "cpu" && !referenceExists) File.WriteAllBytes(args["reference"], Data.Bytes(first));
            if (!File.Exists(args["reference"])) throw new InvalidOperationException("Missing independent CPU output; GPU result must not be accepted without reference.");
            var reference = Data.Floats(File.ReadAllBytes(args["reference"]));
            error = Data.Compare(reference, first);
            if (!error.Passed) { stage = "correctness"; Save("FAIL", "First output exceeds predeclared tolerance"); return 1; }
            stage = "warmup"; Save("RUNNING");
            for (int i = 0; i < warmups; i++)
            {
                error = Data.Compare(reference, invoke()); if (!error.Passed) { Save("FAIL", "Warmup numerical mismatch"); return 1; }
            }
            stage = "measurement"; Save("RUNNING");
            for (int i = 0; i < samples; i++)
            {
                clock.Restart(); var actual = invoke(); double elapsed = clock.Elapsed.TotalMilliseconds;
                error = Data.Compare(reference, actual); times.Add(elapsed);
                Save(error.Passed ? "RUNNING" : "FAIL", error.Passed ? null : "Measured output numerical mismatch");
                if (!error.Passed) return 1;
            }
            stage = "complete";
            if (batch == 1 && backend != "cpu") Demo.Write(kit, id, first!, imagePath, Path.Combine(Path.GetDirectoryName(output)!, id + "-" + backend));
            Save("PASS"); Console.WriteLine($"PASS {id} b{batch} {backend}: {samples} samples, {first.Length} outputs, maxAbs={error.MaxAbs:G6}"); return 0;
        }
        catch (Exception ex) { Save("FAIL", ex.ToString()); Console.Error.WriteLine(ex); return 1; }
    }

    record Spec(string File, int Size, string Input);
    static float[] Prepare(string path, int size, int batch, bool yolo)
    {
        using var stream = File.OpenRead(path); var image = ImageResult.FromStream(stream, ColorComponents.RedGreenBlue);
        var single = yolo ? Enumerable.Repeat(114f, 3 * size * size).ToArray() : new float[3 * size * size];
        int width = size, height = size;
        if (yolo) { double ratio = Math.Min((double)size / image.Width, (double)size / image.Height); width = (int)(image.Width * ratio); height = (int)(image.Height * ratio); }
        // ResNet: shorter side 256 then center crop 224. Square NASA input => exact 256x256 resize.
        double resize = 256.0 / Math.Min(image.Width, image.Height);
        int rw = (int)Math.Round(image.Width * resize), rh = (int)Math.Round(image.Height * resize);
        for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) for (int c = 0; c < 3; c++)
        {
            double sx = yolo ? (x + .5) * image.Width / width - .5 : (x + (rw - size) / 2 + .5) * image.Width / rw - .5;
            double sy = yolo ? (y + .5) * image.Height / height - .5 : (y + (rh - size) / 2 + .5) * image.Height / rh - .5;
            sx = Math.Clamp(sx, 0, image.Width - 1); sy = Math.Clamp(sy, 0, image.Height - 1);
            int x0 = (int)sx, y0 = (int)sy, x1 = Math.Min(x0 + 1, image.Width - 1), y1 = Math.Min(y0 + 1, image.Height - 1), channel = yolo ? 2 - c : c;
            double wx = sx - x0, wy = sy - y0;
            double top = image.Data[(y0 * image.Width + x0) * 3 + channel] * (1 - wx) + image.Data[(y0 * image.Width + x1) * 3 + channel] * wx;
            double bottom = image.Data[(y1 * image.Width + x0) * 3 + channel] * (1 - wx) + image.Data[(y1 * image.Width + x1) * 3 + channel] * wx;
            double value = top * (1 - wy) + bottom * wy;
            single[c * size * size + y * size + x] = yolo ? (float)Math.Round(value) : (float)((value / 255 - new[] { .485, .456, .406 }[c]) / new[] { .229, .224, .225 }[c]);
        }
        var result = new float[single.Length * batch]; for (int i = 0; i < batch; i++) single.CopyTo(result, i * single.Length); return result;
    }
    sealed class Cleanup : IDisposable
    {
        readonly List<IDisposable> values = new();
        public T Own<T>(T value) where T : IDisposable { values.Add(value); return value; }
        public void Dispose() { for (int i = values.Count - 1; i >= 0; i--) values[i].Dispose(); }
    }
}
