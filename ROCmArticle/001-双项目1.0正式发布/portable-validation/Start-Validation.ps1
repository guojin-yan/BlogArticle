[CmdletBinding()]
param(
    [string] $Label = 'device',
    [int] $Device = -1,
    [string] $ExpectedArch = '',
    [int] $Rounds = 3,
    [int] $Samples = 30,
    [int] $Warmups = 10,
    [string] $Batches = '1,4',
    [string] $Models = 'resnet152,yolox-x',
    [switch] $Quick
)
$ErrorActionPreference = 'Stop'
$kitRoot = $PSScriptRoot
if ($Quick) { $Rounds = 1; $Samples = 3; $Warmups = 1; $Batches = '1' }
if ($kitRoot -match '[^\x00-\x7F]') {
    Write-Host 'Extract the kit to an ASCII path such as C:\RocmCheck first.' -ForegroundColor Yellow
    exit 2
}
try {
    $startedAt = Get-Date
    $runArguments = @('run', '--label', $Label, '--device', "$Device", '--rounds', "$Rounds", '--samples', "$Samples", '--warmups', "$Warmups", '--batches', $Batches, '--models', $Models)
    if ($ExpectedArch) { $runArguments += @('--expected-arch', $ExpectedArch) }
    & "$kitRoot/app/RocmValidation.exe" @runArguments
    $kitExit = $LASTEXITCODE
    if ($null -eq $kitExit) { throw 'Validation executable did not start.' }
    if ($kitExit -ne 0 -and -not (Get-ChildItem -LiteralPath "$kitRoot/results" -Filter '*.zip' -ErrorAction SilentlyContinue | Where-Object LastWriteTime -ge $startedAt)) { throw "Validation exited with code $kitExit before sealing a result ZIP." }
    exit $kitExit
} catch {
    # Even a missing native loader dependency must produce a small returnable record.
    $failureRoot = Join-Path $kitRoot ('results/bootstrap-failure-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Force -Path $failureRoot | Out-Null
    [ordered]@{
        status = 'FAILED_TO_START'; date = (Get-Date).ToString('o'); error = $_.Exception.ToString()
        os = [Environment]::OSVersion.ToString(); architecture = $env:PROCESSOR_ARCHITECTURE
        gpu = @(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,PNPDeviceID)
    } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath "$failureRoot/bootstrap.json" -Encoding UTF8
    Compress-Archive -LiteralPath "$failureRoot/bootstrap.json" -DestinationPath "$failureRoot.zip"
    Write-Host "Return result ZIP: $failureRoot.zip" -ForegroundColor Yellow
    exit 1
}
