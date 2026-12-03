[CmdletBinding()]
param([ValidateSet('', 'pass', 'fail')][string] $ControlCase = '', [string] $FixtureRoot)
$ErrorActionPreference = 'Stop'
$article = Split-Path -Parent $PSScriptRoot
$pythonFreeModel = Join-Path $article 'research/validation/round2/inputs/yolox_nano.onnx'

if ($ControlCase) {
    # Controlled script-behaviour checks only. This function launches no .NET/GPU application.
    $script:workerCalls = 0
    function dotnet {
        if ($args[0] -eq '--version') { $global:LASTEXITCODE = 0; return 'CONTROLLED-TEST-NO-DOTNET-RUN' }
        if ($args[0] -eq 'build') { $global:LASTEXITCODE = 0; return 'CONTROLLED build stub: no compilation' }
        if ($env:HIPBLASLT_TENSILE_LIBPATH.Contains('/')) { throw 'Unexpected slash in native library path' }
        $script:workerCalls++
        $global:LASTEXITCODE = if ($ControlCase -eq 'fail' -and $script:workerCalls -eq 2) { 23 } else { 0 }
        "CONTROLLED worker stub $script:workerCalls; exit $global:LASTEXITCODE; NO GPU RUN"
    }
    & (Join-Path $article 'examples/run-round2.ps1') -HipRoot ($FixtureRoot.Replace('\', '/')) -OutputRoot (Join-Path $FixtureRoot $ControlCase) -Rounds 3
    exit 0
}

$evidence = Join-Path $article 'research/validation/round15'
$fixture = Join-Path (Split-Path -Parent $article) ('.tools/detail-review-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path "$fixture/bin", "$fixture/lib", $evidence | Out-Null

# Execute the exact documented environment block against a temporary path, without loading libraries.
$guide = Get-Content -LiteralPath (Join-Path $article '05-上手与验证.md') -Raw
$config = [regex]::Match($guide, '(?ms)^```powershell\r?\n(\$rocmHipRoot =.*?)(?=^```)').Groups[1].Value
if (!$config) { throw 'Documented environment block not found' }
$env:HIP_PATH = $fixture.Replace('\', '/')
& ([scriptblock]::Create($config))
$pathChecks = foreach ($name in @('HIP_PATH', 'ROCM_PATH', 'HIP_DEVICE_LIB_PATH', 'ROCBLAS_TENSILE_LIBPATH', 'HIPBLASLT_TENSILE_LIBPATH')) {
    $value = [Environment]::GetEnvironmentVariable($name)
    if ($value.Contains('/')) { throw "Documented configuration leaves forward slash in $name" }
    [ordered]@{ name = $name; usesNativeWindowsSeparators = $true }
}

$parseChecks = foreach ($relative in @('examples/run-windows.ps1', 'examples/run-round2.ps1', 'portable-validation/Start-Validation.ps1')) {
    $tokens = $null; $errors = $null
    [void][Management.Automation.Language.Parser]::ParseFile((Join-Path $article $relative), [ref]$tokens, [ref]$errors)
    if ($errors.Count) { throw "PowerShell parse failed: $relative" }
    [ordered]@{ path = $relative; parseErrors = 0 }
}

$controls = foreach ($scenario in @('pass', 'fail')) {
    $resultRoot = Join-Path $fixture $scenario
    New-Item -ItemType Directory -Force -Path "$resultRoot/inputs" | Out-Null
    Copy-Item -LiteralPath $pythonFreeModel -Destination "$resultRoot/inputs/yolox_nano.onnx"
    & pwsh -NoProfile -File $PSCommandPath -ControlCase $scenario -FixtureRoot $fixture *> "$evidence/control-$scenario.txt"
    $exit = $LASTEXITCODE
    if (($scenario -eq 'pass' -and $exit -ne 0) -or ($scenario -eq 'fail' -and $exit -eq 0)) { throw "Incorrect script status in $scenario control" }
    $rounds = @(1..3 | ForEach-Object { Get-Content -LiteralPath "$resultRoot/results/exit-$_.json" -Raw | ConvertFrom-Json })
    if ($rounds.Count -ne 3 -or $rounds[2].round -ne 3) { throw 'Script did not retain/continue all three rounds' }
    $expected = if ($scenario -eq 'pass') { @(0, 0, 0) } else { @(0, 23, 0) }
    if (($rounds.exitCode -join ',') -ne ($expected -join ',')) { throw 'Controlled exit records differ' }
    [ordered]@{ case = $scenario; processExitCode = $exit; workerExitCodes = @($rounds.exitCode); retainedRounds = 3 }
}

$result = [ordered]@{
    status = 'PASS'; date = (Get-Date).ToString('o')
    scope = 'Documented path execution and controlled .NET-command stubs only. No GPU, model inference, compilation or performance measurement.'
    pathChecks = @($pathChecks); powershellParseChecks = @($parseChecks); processExitControls = @($controls)
}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$evidence/reader-command-checks.json" -Encoding utf8
$result | ConvertTo-Json -Depth 8
