using System.Diagnostics;
using System.IO.Compression;
using System.Net;
using System.Text;
using System.Text.Json;

Console.OutputEncoding = new UTF8Encoding(false);
string kit = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, ".."));
var options = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
string command = args.Length > 0 ? args[0] : "run";
for (int i = 1; i < args.Length; i += 2)
{
    if (i + 1 >= args.Length || !args[i].StartsWith("--") || !options.TryAdd(args[i][2..], args[i + 1])) throw new ArgumentException("Use --option VALUE pairs.");
}
if (options.TryGetValue("kit", out var suppliedKit)) kit = Path.GetFullPath(suppliedKit);
try
{
    if (command == "worker") return ModelRun.Run(options, kit);
    if (command == "hip") { HipCheck.Run(options["arch"], options["output"]); return 0; }
    if (command == "inventory") { Orchestrator.Configure(kit); await Orchestrator.Inventory(options["output"]); return 0; }
    if (command == "verify-files") { Orchestrator.Verify(kit); return 0; }
    if (command != "run") throw new ArgumentException("Unknown command");
    return await Orchestrator.Run(kit, options);
}
catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }

static class Orchestrator
{
    public static void Configure(string kit)
    {
        string hip = Path.Combine(kit, "rocm");
        foreach (var name in new[] { "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL", "HSA_OVERRIDE_GFX_VERSION", "MIGRAPHX_TRACE_EVAL", "MIGRAPHX_DISABLE_MLIR" }) Environment.SetEnvironmentVariable(name, null);
        Environment.SetEnvironmentVariable("HIP_PATH", hip); Environment.SetEnvironmentVariable("ROCM_PATH", hip);
        Environment.SetEnvironmentVariable("PATH", Path.GetFullPath(Path.Combine(kit, "native")) + ";" + Path.GetFullPath(Path.Combine(hip, "bin")) + ";" + Path.GetFullPath(Path.Combine(hip, "lib/llvm/bin")) + ";" + Environment.GetEnvironmentVariable("PATH"));
        Environment.SetEnvironmentVariable("HIP_DEVICE_LIB_PATH", Path.GetFullPath(Path.Combine(hip, "lib/llvm/amdgcn/bitcode")));
        Environment.SetEnvironmentVariable("ROCBLAS_TENSILE_LIBPATH", Path.GetFullPath(Path.Combine(hip, "bin/rocblas/library")));
        Environment.SetEnvironmentVariable("MIOPEN_CUSTOM_CACHE_DIR", Path.GetFullPath(Path.Combine(kit, "cache/miopen")));
        Environment.SetEnvironmentVariable("MIOPEN_USER_DB_PATH", Path.GetFullPath(Path.Combine(kit, "cache/miopen-db")));
        Directory.CreateDirectory(Path.Combine(kit, "cache/miopen")); Directory.CreateDirectory(Path.Combine(kit, "cache/miopen-db"));
    }
    public static void Verify(string kit)
    {
        using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(kit, "bundle-manifest.json")));
        foreach (var item in doc.RootElement.GetProperty("files").EnumerateArray())
        {
            string path = Path.GetFullPath(Path.Combine(kit, item.GetProperty("path").GetString()!));
            if (!path.StartsWith(kit + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Manifest traversal");
            if (!File.Exists(path) || Data.Hash(path) != item.GetProperty("sha256").GetString()) throw new InvalidDataException("Bundle file missing or changed: " + path);
        }
        Console.WriteLine("PASS: all bundle file SHA256 values match.");
    }
    public static async Task Inventory(string output)
    {
        string script = "[ordered]@{os=Get-CimInstance Win32_OperatingSystem|Select-Object Caption,Version,BuildNumber,TotalVisibleMemorySize,FreePhysicalMemory;cpu=@(Get-CimInstance Win32_Processor|Select-Object Name,NumberOfCores,NumberOfLogicalProcessors);gpu=@(Get-CimInstance Win32_VideoController|Select-Object Name,DriverVersion,DriverDate,PNPDeviceID,AdapterRAM);ram=@(Get-CimInstance Win32_PhysicalMemory|Select-Object Capacity,Speed,ConfiguredClockSpeed);power=(powercfg /getactivescheme);battery=@(Get-CimInstance Win32_Battery|Select-Object BatteryStatus,EstimatedChargeRemaining);topProcesses=@(Get-Process|Sort-Object CPU -Descending|Select-Object -First 12 ProcessName,CPU,WorkingSet64)}|ConvertTo-Json -Depth 8";
        var result = await Data.Run("windows-inventory", "powershell.exe", new[] { "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();" + script }, output, 60);
        if (result.ExitCode != 0) throw new InvalidOperationException("Inventory failed; see log");
    }
    public static async Task<int> Run(string kit, Dictionary<string, string> options)
    {
        string label = options.GetValueOrDefault("label", "device");
        if (label.Any(c => !char.IsAsciiLetterOrDigit(c) && c is not ('-' or '_'))) throw new ArgumentException("Use an ASCII label such as 9070xt or strix-halo.");
        int rounds = int.Parse(options.GetValueOrDefault("rounds", "3")), samples = int.Parse(options.GetValueOrDefault("samples", "30")), warmups = int.Parse(options.GetValueOrDefault("warmups", "10"));
        int device = int.Parse(options.GetValueOrDefault("device", "-1"));
        string expectedArch = options.GetValueOrDefault("expected-arch", "");
        var batches = options.GetValueOrDefault("batches", "1,4").Split(',').Select(int.Parse).ToArray();
        var models = options.GetValueOrDefault("models", "resnet152,yolox-x").Split(',');
        if (rounds < 1 || samples < 1 || warmups < 0 || batches.Distinct().Count() != batches.Length || models.Distinct().Count() != models.Length || batches.Any(b => b is not (1 or 4)) || models.Any(m => m is not ("resnet152" or "yolox-x"))) throw new ArgumentException("Invalid run settings");
        string run = Path.Combine(kit, "results", label + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + "-" + Guid.NewGuid().ToString("N")[..6]);
        Directory.CreateDirectory(run); Directory.CreateDirectory(Path.Combine(run, "logs"));
        string exe = Environment.ProcessPath!; var children = new List<Data.Child>();
        string overall = "RUNNING", architecture = "UNKNOWN"; bool requiredFailure = false;
        JsonElement? selected = null;
        var inheritedSettings = new[] { "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL", "HSA_OVERRIDE_GFX_VERSION", "MIGRAPHX_TRACE_EVAL", "MIGRAPHX_DISABLE_MLIR", "MIOPEN_FIND_MODE", "MIOPEN_DEBUG_CONV_GEMM", "MIGRAPHX_ENABLE_CK" }.ToDictionary(k => k, Environment.GetEnvironmentVariable);
        void Summary(string? exception = null) => Data.Write(Path.Combine(run, "summary.json"), new { schema = "rocm-portable-validation/1", status = overall, exception, date = DateTimeOffset.Now, label, architecture, selectedDevice = selected, rounds, samples, warmups, batches, models,
            publicationEligible = overall == "PASS" && rounds >= 3 && samples >= 30 && warmups >= 10,
            bundleManifestSha256 = File.Exists(Path.Combine(kit, "bundle-manifest.json")) ? Data.Hash(Path.Combine(kit, "bundle-manifest.json")) : null, inheritedSettings,
            effectiveSettings = new[] { "HIP_PATH", "HIP_DEVICE_LIB_PATH", "ROCBLAS_TENSILE_LIBPATH", "HIPBLASLT_TENSILE_LIBPATH", "MIOPEN_CUSTOM_CACHE_DIR", "MIOPEN_USER_DB_PATH", "HIP_VISIBLE_DEVICES" }.ToDictionary(k => k, Environment.GetEnvironmentVariable), children,
            conditions = new { operatingSystem = "Windows x64", clockPower = "Not locked; record active plan, user power/TDP/UMA configuration in operator-notes.txt", cacheCold = "NOT TESTED", independentHumanExecution = "Operator must confirm in notes", modelAccuracy = "NOT EVALUATED; repeated public photo is for functional/numerical/throughput testing" },
            scope = "Results are produced only on this physical host. Do not infer results for other GPUs. Native crashes/timeouts and partial samples are retained; no fastest-run filtering." });
        try
        {
            Console.WriteLine("ROCm C# portable validation · " + label); Console.WriteLine("Result folder: " + run);
            File.Copy(Path.Combine(kit, "bundle-manifest.json"), Path.Combine(run, "bundle-manifest.json"));
            File.Copy(Path.Combine(kit, "operator-notes.txt"), Path.Combine(run, "operator-notes.txt"));
            Summary(); Verify(kit); Configure(kit); await Inventory(Path.Combine(run, "logs"));
            var probe = await Data.Run("hip-probe-all", Path.Combine(kit, "native/hip-probe.exe"), Array.Empty<string>(), Path.Combine(run, "logs"), 60); children.Add(probe);
            if (probe.ExitCode != 0) throw new InvalidOperationException("HIP cannot enumerate devices. Install compatible AMD driver; bundled DLLs do not install a driver.");
            using var hardware = JsonDocument.Parse(File.ReadAllText(Path.Combine(run, "logs", probe.Stdout)));
            var devices = hardware.RootElement.GetProperty("devices").EnumerateArray().ToArray();
            if (device == -1)
            {
                var candidates = devices.Select((d, index) => (d, index)).Where(x => expectedArch.Length > 0 ? x.d.GetProperty("architecture").GetString()!.Split(':')[0] == expectedArch : new[] { "gfx1100", "gfx1151", "gfx1201" }.Contains(x.d.GetProperty("architecture").GetString()!.Split(':')[0])).ToArray();
                if (candidates.Length != 1) throw new InvalidOperationException("Automatic GPU selection requires exactly one matching GPU; see hip-probe-all log and specify -Device INDEX.");
                device = candidates[0].index;
            }
            if (device >= devices.Length || device < 0) throw new ArgumentException("Requested HIP device index does not exist.");
            selected = devices[device].Clone(); architecture = selected.Value.GetProperty("architecture").GetString()!.Split(':')[0];
            if (!new[] { "gfx1100", "gfx1151", "gfx1201" }.Contains(architecture)) throw new NotSupportedException("Bundle does not contain device code for " + architecture);
            if (expectedArch.Length > 0 && architecture != expectedArch) throw new InvalidOperationException("Selected GPU does not match expected architecture " + expectedArch);
            Console.WriteLine("Actual device: " + selected.Value.GetProperty("name").GetString() + " / " + architecture);
            Environment.SetEnvironmentVariable("HIP_VISIBLE_DEVICES", device.ToString());
            Environment.SetEnvironmentVariable("HIPBLASLT_TENSILE_LIBPATH", Path.GetFullPath(Path.Combine(kit, "rocm/bin/hipblaslt/library", architecture)));
            var selectedProbe = await Data.Run("hip-probe-selected", Path.Combine(kit, "native/hip-probe.exe"), Array.Empty<string>(), Path.Combine(run, "logs"), 60); children.Add(selectedProbe);
            using var selectedDoc = JsonDocument.Parse(File.ReadAllText(Path.Combine(run, "logs", selectedProbe.Stdout)));
            var actualSelected = selectedDoc.RootElement.GetProperty("devices")[0];
            if (selectedProbe.ExitCode != 0 || actualSelected.GetProperty("name").GetString() != selected.Value.GetProperty("name").GetString() || actualSelected.GetProperty("pciBus").GetInt32() != selected.Value.GetProperty("pciBus").GetInt32() || actualSelected.GetProperty("pciDevice").GetInt32() != selected.Value.GetProperty("pciDevice").GetInt32()) throw new InvalidOperationException("Selected device identity mismatch");
            var hip = await Data.Run("hip-vector-add", exe, new[] { "hip", "--arch", architecture, "--output", Path.Combine(run, "hip.json") }, Path.Combine(run, "logs")); children.Add(hip); requiredFailure |= hip.ExitCode != 0;
            foreach (string model in models) foreach (int batch in batches)
            {
                // A separate CPU process prepares an independent reference before randomized rounds.
                string reference = Path.Combine(run, model + "-b" + batch + "-cpu-reference.f32");
                var prep = await Worker(model + "-b" + batch + "-reference", model, batch, "cpu", 0, 1, 0, reference); children.Add(prep);
                if (prep.ExitCode != 0 || !File.Exists(reference)) { requiredFailure = true; Summary(); continue; }
                for (int round = 1; round <= rounds; round++)
                {
                    var rng = new Random(20261130 + round);
                    foreach (string backend in new[] { "cpu", "gpu-host", "gpu-device" }.OrderBy(_ => rng.Next()))
                    {
                        string name = model + "-b" + batch + "-r" + round + "-" + backend;
                        var result = await Worker(name, model, batch, backend, round, samples, warmups, reference); children.Add(result);
                        requiredFailure |= result.ExitCode != 0 || result.TimedOut;
                        Summary();
                    }
                }
            }
            overall = requiredFailure ? "COMPLETED_WITH_FAILURES" : "PASS"; Summary();
            async Task<Data.Child> Worker(string name, string model, int batch, string backend, int round, int count, int warmup, string reference)
            {
                Console.WriteLine($"\n[{name}] Independent process; compile may take several minutes.");
                return await Data.Run(name, exe, new[] { "worker", "--model", model, "--batch", batch.ToString(), "--backend", backend, "--samples", count.ToString(), "--warmups", warmup.ToString(), "--reference", reference, "--output", Path.Combine(run, name + ".json") }, Path.Combine(run, "logs"));
            }
        }
        catch (Exception ex) { overall = "FAILED_PRECHECK_OR_INTERRUPTED"; Summary(ex.ToString()); Console.Error.WriteLine(ex); }
        finally
        {
            Report(run, label, architecture, overall);
            File.WriteAllText(Path.Combine(run, "README.txt"), "Return this result ZIP. If operator-notes.txt is edited after completion, return it separately beside the sealed ZIP. Includes environment, exact bundle/model hashes, CPU/GPU numerical comparisons, all timing samples, actual model output images, logs and crash exit codes. No automatic network upload. No screenshot is generated.\r\n");
            var files = Directory.GetFiles(run, "*", SearchOption.AllDirectories).Select(p => new { path = Path.GetRelativePath(run, p).Replace('\\', '/'), bytes = new FileInfo(p).Length, sha256 = Data.Hash(p) }).ToArray();
            Data.Write(Path.Combine(run, "result-manifest.json"), new { files });
            string zip = run + ".zip"; ZipFile.CreateFromDirectory(run, zip, CompressionLevel.Optimal, false);
            Console.WriteLine("\nReturn result ZIP: " + zip); Console.WriteLine("Status: " + overall);
        }
        return overall == "PASS" ? 0 : 1;
    }
    static void Report(string run, string label, string architecture, string overall)
    {
        var rows = new StringBuilder();
        foreach (string file in Directory.GetFiles(run, "*-r*-*.json").Order())
        {
            if (!System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(file), @"-r\d+-")) continue;
            try
            {
                using var doc = JsonDocument.Parse(File.ReadAllText(file)); var x = doc.RootElement;
                if (!x.TryGetProperty("backend", out _)) continue;
                bool measured = x.TryGetProperty("timing", out var timing) && timing.ValueKind != JsonValueKind.Null;
                string p50 = measured ? timing.GetProperty("p50Ms").GetDouble().ToString("F3") : "—";
                string p95 = measured ? timing.GetProperty("p95Ms").GetDouble().ToString("F3") : "—";
                string throughput = measured ? timing.GetProperty("imagesPerSecond").GetDouble().ToString("F2") : "—";
                rows.Append($"<tr><td>{WebUtility.HtmlEncode(Path.GetFileName(file))}</td><td>{x.GetProperty("status").GetString()} / {WebUtility.HtmlEncode(x.GetProperty("stage").GetString())}</td><td>{p50}</td><td>{p95}</td><td>{throughput}</td><td>{x.GetProperty("completedSamples").GetInt32()}</td></tr>");
            }
            catch (JsonException) { }
        }
        File.WriteAllText(Path.Combine(run, "report.html"), $"<!doctype html><meta charset='utf-8'><title>ROCm actual device results</title><style>body{{font:16px/1.7 Segoe UI;margin:30px auto;max-width:1200px}}td,th{{padding:9px;border-bottom:1px solid #ddd;text-align:left}}table{{border-collapse:collapse}}code{{background:#eee}}</style><h1>{WebUtility.HtmlEncode(label)} · {architecture}</h1><p>Status: <b>{overall}</b>. Raw results and failures are retained in this folder.</p><table><tr><th>Run/model/batch/path</th><th>Status</th><th>P50 ms</th><th>P95 ms</th><th>Images/s</th><th>Samples</th></tr>{rows}</table><p>FP32 preprocessed host tensor to host model output. Transfers and synchronization included for GPU paths; decode, resize, semantic decoding/NMS and compilation excluded. Startup and first-call costs are in each JSON. A quick check is not a publishable benchmark.</p><p>Actual output images and semantic results are in the model subfolders. Inspect summary.json, operator-notes.txt and logs before drawing conclusions. Repeated NASA photo; no accuracy dataset, production acceptance or pure-kernel speedup claim.</p>");
    }
}
