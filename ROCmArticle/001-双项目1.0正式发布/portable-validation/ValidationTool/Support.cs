using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;
using JYPPX.ROCm.HipSharp;
using JYPPX.ROCm.HipSharp.Modules;
using JYPPX.ROCm.HipSharp.Rtc;

static class Data
{
    public static readonly JsonSerializerOptions Options = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase, NumberHandling = JsonNumberHandling.AllowNamedFloatingPointLiterals };
    public static void Write(string path, object value)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        File.WriteAllText(path + ".tmp", JsonSerializer.Serialize(value, Options));
        File.Move(path + ".tmp", path, true);
    }
    public static string Hash(string path) { using var file = File.OpenRead(path); return Convert.ToHexString(SHA256.HashData(file)).ToLowerInvariant(); }
    public static byte[] Bytes(float[] values) { var bytes = new byte[checked(values.Length * 4)]; Buffer.BlockCopy(values, 0, bytes, 0, bytes.Length); return bytes; }
    public static float[] Floats(byte[] values) { var output = new float[values.Length / 4]; Buffer.BlockCopy(values, 0, output, 0, values.Length); return output; }
    public static object Timing(List<double> samples, int batch)
    {
        var ordered = samples.Order().ToArray();
        return new { samplesMs = samples, p50Ms = ordered[(int)Math.Ceiling(.5 * ordered.Length) - 1], p95Ms = ordered[(int)Math.Ceiling(.95 * ordered.Length) - 1], imagesPerSecond = batch * 1000.0 * samples.Count / samples.Sum(), quantile = "nearest rank; no outlier removal" };
    }
    public static Error Compare(float[] expected, float[] actual)
    {
        if (expected.Length != actual.Length) throw new InvalidOperationException($"Output length mismatch: {expected.Length} vs {actual.Length}");
        double maxAbs = 0, maxRel = 0; int failed = 0, nonFinite = 0;
        for (int i = 0; i < expected.Length; i++)
        {
            if (!float.IsFinite(expected[i]) || !float.IsFinite(actual[i])) { nonFinite++; failed++; continue; }
            double abs = Math.Abs((double)expected[i] - actual[i]);
            maxAbs = Math.Max(maxAbs, abs); maxRel = Math.Max(maxRel, abs / Math.Max(1e-12, Math.Abs(expected[i])));
            if (abs > .001 + .001 * Math.Abs(expected[i])) failed++;
        }
        return new(expected.Length, maxAbs, maxRel, failed, nonFinite, .001, .001, failed == 0);
    }
    public record Error(int Compared, double MaxAbs, double MaxRelative, int FailedElements, int NonFiniteElements, double Atol, double Rtol, bool Passed);
    public record Child(string Name, string[] Arguments, DateTimeOffset Started, DateTimeOffset Finished, int ProcessId, int ExitCode, bool TimedOut, string Stdout, string Stderr);
    public static async Task<Child> Run(string name, string exe, IEnumerable<string> arguments, string directory, int seconds = 1800)
    {
        Directory.CreateDirectory(directory);
        string stdout = Path.Combine(directory, name + ".stdout.txt"), stderr = Path.Combine(directory, name + ".stderr.txt");
        var psi = new ProcessStartInfo(exe) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, WorkingDirectory = AppContext.BaseDirectory };
        var argv = arguments.ToArray(); foreach (var arg in argv) psi.ArgumentList.Add(arg);
        var start = DateTimeOffset.Now;
        using var process = Process.Start(psi) ?? throw new InvalidOperationException("Cannot launch " + exe);
        async Task Copy(StreamReader reader, string path, bool error)
        {
            using var writer = new StreamWriter(path, false, new System.Text.UTF8Encoding(false)) { AutoFlush = true };
            while (await reader.ReadLineAsync() is { } line) { await writer.WriteLineAsync(line); Console.WriteLine((error ? "  ! " : "  ") + line); }
        }
        var tasks = new[] { Copy(process.StandardOutput, stdout, false), Copy(process.StandardError, stderr, true) };
        bool timedOut = false;
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(seconds));
        try { await process.WaitForExitAsync(timeout.Token); }
        catch (OperationCanceledException) { timedOut = true; process.Kill(true); await process.WaitForExitAsync(); }
        await Task.WhenAll(tasks);
        var result = new Child(name, argv, start, DateTimeOffset.Now, process.Id, process.ExitCode, timedOut, Path.GetFileName(stdout), Path.GetFileName(stderr));
        Write(Path.Combine(directory, name + ".command.json"), result);
        return result;
    }
    public static object[] Modules() => Process.GetCurrentProcess().Modules.Cast<ProcessModule>()
        .Where(m => new[] { "migraphx", "hip", "comgr", "miopen", "rocblas", "onnxruntime", "vcruntime" }.Any(x => m.ModuleName.Contains(x, StringComparison.OrdinalIgnoreCase)))
        .Select(m => (object)new { name = m.ModuleName, path = m.FileName, version = m.FileVersionInfo.FileVersion, sha256 = Hash(m.FileName) }).ToArray();
}

static class HipCheck
{
    public static void Run(string architecture, string output)
    {
        using var hip = new HipRuntime(); hip.Initialize(); hip.GetDevice(0).MakeCurrent();
        const int count = 65539;
        var a = Enumerable.Range(0, count).Select(i => (i % 97 - 48) * .25f).ToArray();
        var b = Enumerable.Range(0, count).Select(i => (i % 31 - 15) * .5f).ToArray();
        var expected = a.Zip(b).Select(p => p.First + p.Second).ToArray();
        using var da = hip.Allocate(count * 4UL); using var db = hip.Allocate(count * 4UL); using var dc = hip.Allocate(count * 4UL);
        var rtc = new HipRtc();
        using var program = rtc.CreateProgram("extern \"C\" __global__ void Add(const float*a,const float*b,float*c,int n){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)c[i]=a[i]+b[i];}", "portable-vector-add.hip");
        var timer = Stopwatch.StartNew(); var code = program.Compile(new[] { "--offload-arch=" + architecture, "-O2" });
        double compileMs = timer.Elapsed.TotalMilliseconds;
        using var module = hip.LoadModule(code.GetCodeObject()); var kernel = module.GetKernel("Add");
        da.CopyFrom(Data.Bytes(a)); db.CopyFrom(Data.Bytes(b));
        var errors = new List<Data.Error>();
        for (int repetition = 0; repetition < 3; repetition++)
        {
            dc.CopyFrom(Data.Bytes(Enumerable.Repeat(float.NaN, count).ToArray()));
            kernel.Launch(new HipLaunchDimensions((uint)((count + 255) / 256)), new HipLaunchDimensions(256), new[] { HipKernelArgument.DevicePointer(da), HipKernelArgument.DevicePointer(db), HipKernelArgument.DevicePointer(dc), HipKernelArgument.Scalar32(count) });
            hip.Synchronize(); var actual = new byte[count * 4]; dc.CopyTo(actual); errors.Add(Data.Compare(expected, Data.Floats(actual)));
        }
        bool passed = errors.All(e => e.Passed && e.MaxAbs == 0);
        Data.Write(output, new { status = passed ? "PASS" : "FAIL", architecture, device = hip.GetDevices().First().ToString(), runtime = hip.GetVersionInfo().RuntimeVersion.ToString(), compileMs, code.CodeSha256, count, repetitions = 3, errors, modules = Data.Modules() });
        if (!passed) throw new InvalidOperationException("VectorAdd mismatch; evidence written.");
        Console.WriteLine($"PASS HIP: {architecture}, {count} elements, 3 repetitions, maxAbs=0");
    }
}
