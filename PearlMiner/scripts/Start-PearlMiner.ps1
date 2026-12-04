param(
    [ValidateRange(0, 600)]
    [int]$PowerLimitW = 0
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $PSScriptRoot
$ProxyDir = Join-Path $Root 'proxy'
$ProxyExe = Join-Path $ProxyDir 'mihomo.exe'
$ProxyConfig = Join-Path $ProxyDir 'config.yaml'
$AdapterScript = Join-Path $Root 'tools\f2pool_adapter.py'
$AdapterConfig = Join-Path $Root 'config\f2pool-adapter.json'
$MinerExe = Join-Path $Root 'third_party\mo-miner-v0.9.7-win\mom.exe'
$TemplateConfig = Join-Path $Root 'config\pearlminer-f2pool.template.json'
$LogDir = Join-Path $Root 'logs'
$Worker = 'rig4070ti'
$AdapterPort = 15501
$ProxyPort = 17906
$proxyProcess = $null
$adapterProcess = $null
$runtimeConfig = $null
$originalPowerLimit = $null
$powerLimitChanged = $false

function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-ListenPort([int]$Port) {
    return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1)
}

function Wait-ListenPort([int]$Port, [int]$TimeoutSeconds, [System.Diagnostics.Process]$Process) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-ListenPort $Port) { return $true }
        if ($Process -and $Process.HasExited) {
            throw "Process exited before port $Port became ready (exit=$($Process.ExitCode))."
        }
        Start-Sleep -Milliseconds 400
    }
    return $false
}

if ($PowerLimitW -gt 0 -and -not (Test-IsAdministrator)) {
    $elevatedArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-PowerLimitW', "$PowerLimitW")
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $elevatedArgs
    exit 0
}

$existingMiners = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -in @('forge.exe', 'mom.exe') }
if ($existingMiners) {
    Write-Host 'An existing GPU miner process is running. To avoid GPU contention, this launcher will not stop it automatically.' -ForegroundColor Yellow
    $existingMiners | Select-Object ProcessId, Name, ExecutablePath | Format-Table -AutoSize
    Write-Host 'Stop the old miner normally, then start PearlMiner again.'
    exit 3
}

foreach ($required in @($ProxyExe, $ProxyConfig, $AdapterScript, $AdapterConfig, $MinerExe, $TemplateConfig)) {
    if (-not (Test-Path $required)) { throw "Missing required file: $required" }
}
$python = Get-Command py -ErrorAction SilentlyContinue
if (-not $python) { throw 'Python Launcher (py.exe) is required; it was not found.' }

$accountFile = Join-Path $Root 'f2pool-account.txt'
if (-not (Test-Path $accountFile)) {
    $account = Read-Host 'F2Pool account name'
} else {
    $account = (Get-Content $accountFile -Raw).Trim()
}
if ($account -notmatch '^[A-Za-z0-9_-]{2,64}$') {
    throw 'F2Pool account file must contain only the account name (letters, digits, underscore or hyphen).'
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
if (Test-ListenPort $ProxyPort) { throw "Port $ProxyPort is already in use; refusing to replace another proxy." }
if (Test-ListenPort $AdapterPort) { throw "Port $AdapterPort is already in use; refusing to replace another adapter." }

if ($PowerLimitW -gt 0) {
    $current = (& nvidia-smi --query-gpu=power.limit --format=csv,noheader,nounits 2>$null | Select-Object -First 1)
    if ($current) { $current = $current.Trim() }
    if (-not $current -or $current -notmatch '^\d+(\.\d+)?$') {
        throw 'Could not read the original GPU power limit; refusing to change it.'
    }
    $originalPowerLimit = [int][math]::Round([double]::Parse($current, [Globalization.CultureInfo]::InvariantCulture))
    & nvidia-smi -pl $PowerLimitW
    if ($LASTEXITCODE -ne 0) { throw "Failed to apply GPU power limit $PowerLimitW W." }
    $powerLimitChanged = $true
    Write-Host "GPU power limit applied: $PowerLimitW W (original: $originalPowerLimit W)." -ForegroundColor Green
}

try {
    $template = Get-Content $TemplateConfig -Raw | ConvertFrom-Json
    $template.pools[0].login = "$account.$Worker"
    $template.pools[0].worker = $Worker
    $runtimeConfig = Join-Path $env:TEMP "pearlminer-f2pool-$PID.json"
    $runtimeJson = $template | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($runtimeConfig, $runtimeJson, (New-Object System.Text.UTF8Encoding($false)))

    $proxyOut = Join-Path $LogDir 'mihomo-pearlminer.out.log'
    $proxyErr = Join-Path $LogDir 'mihomo-pearlminer.err.log'
    $proxyArgs = '-d "{0}" -f "{1}"' -f $ProxyDir, $ProxyConfig
    $proxyProcess = Start-Process -FilePath $ProxyExe -ArgumentList $proxyArgs -WorkingDirectory $ProxyDir -WindowStyle Hidden -PassThru -RedirectStandardOutput $proxyOut -RedirectStandardError $proxyErr
    if (-not (Wait-ListenPort $ProxyPort 20 $proxyProcess)) {
        throw "Mihomo did not open SOCKS5 port $ProxyPort. Check $proxyErr"
    }
    Write-Host "Private Mihomo SOCKS5 ready on 127.0.0.1:$ProxyPort." -ForegroundColor Green

    $adapterOut = Join-Path $LogDir 'f2pool-adapter.out.log'
    $adapterErr = Join-Path $LogDir 'f2pool-adapter.err.log'
    $adapterLog = Join-Path $LogDir 'f2pool-adapter.log'
    $adapterArgs = '-3 "{0}" --config "{1}" --log "{2}"' -f $AdapterScript, $AdapterConfig, $adapterLog
    $adapterProcess = Start-Process -FilePath $python.Source -ArgumentList $adapterArgs -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput $adapterOut -RedirectStandardError $adapterErr
    if (-not (Wait-ListenPort $AdapterPort 15 $adapterProcess)) {
        throw "F2Pool adapter did not open port $AdapterPort. Check $adapterErr"
    }
    Write-Host "F2Pool adapter ready on 127.0.0.1:$AdapterPort." -ForegroundColor Green

    Write-Host ''
    Write-Host 'PearlMiner 0.1.0 - Mo-Miner 0.9.7 native CUDA engine' -ForegroundColor Cyan
    Write-Host "Pool: F2Pool | Worker: $Worker | Developer donation: disabled"
    Write-Host 'Press Ctrl+C to stop mining and close the private proxy/adapter.'
    Write-Host ''

    $minerLog = Join-Path $LogDir 'pearlminer-mom.log'
    & $MinerExe mine $runtimeConfig 2>&1 | Tee-Object -FilePath $minerLog
    $minerExit = $LASTEXITCODE
    if ($minerExit -ne 0) {
        Write-Host "Mo-Miner exited with code $minerExit." -ForegroundColor Yellow
    }
} finally {
    if ($adapterProcess -and -not $adapterProcess.HasExited) {
        Stop-Process -Id $adapterProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($proxyProcess -and -not $proxyProcess.HasExited) {
        Stop-Process -Id $proxyProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($runtimeConfig -and (Test-Path $runtimeConfig)) {
        Remove-Item $runtimeConfig -Force -ErrorAction SilentlyContinue
    }
    if ($powerLimitChanged -and $originalPowerLimit -gt 0) {
        & nvidia-smi -pl $originalPowerLimit | Out-Null
        Write-Host "Restored GPU power limit to $originalPowerLimit W."
    }
}
