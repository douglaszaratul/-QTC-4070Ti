[CmdletBinding()]
param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$F2PoolAccount = "",
    [string]$Worker = "4070ti",
    [switch]$InstallBuildPrerequisites,
    [switch]$SkipChecks,
    [switch]$Tune,
    [switch]$AllowUnverifiedGenericDialect
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$UpstreamCommit = "d6d4d7de10ac7cc80455d928e66bccdc807bd048"
$UpstreamUrl = "https://github.com/MoneroOcean/mo-miner.git"
$Upstream = Join-Path $ProjectRoot "third_party\mo-miner"
$ConfigDir = Join-Path $ProjectRoot "config"
$ConfigPath = Join-Path $ConfigDir "f2pool-experimental-generic.json"

function Invoke-Checked([string]$Program, [string[]]$Arguments, [string]$WorkingDirectory) {
    Push-Location $WorkingDirectory
    try {
        & $Program @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$Program failed with exit code $LASTEXITCODE"
        }
    }
    finally { Pop-Location }
}

$ProjectRoot = (Resolve-Path $ProjectRoot).Path
New-Item -ItemType Directory -Force -Path (Split-Path $Upstream) | Out-Null

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git for Windows is required."
}
if (-not (Test-Path (Join-Path $Upstream ".git"))) {
    if (Test-Path $Upstream) { throw "Refusing to overwrite non-Git path: $Upstream" }
    Invoke-Checked "git" @("clone", "--filter=blob:none", $UpstreamUrl, $Upstream) $ProjectRoot
}
Invoke-Checked "git" @("fetch", "--depth", "1", "origin", $UpstreamCommit) $Upstream
Invoke-Checked "git" @("checkout", "--detach", $UpstreamCommit) $Upstream
$actual = (& git -C $Upstream rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $actual -ne $UpstreamCommit) {
    throw "Upstream pin mismatch. Expected $UpstreamCommit, got $actual"
}

$package = Get-Content -Raw -LiteralPath (Join-Path $Upstream "package.json") | ConvertFrom-Json
if ($package.version -ne "0.9.7" -or $package.license -ne "GPL-3.0-or-later") {
    throw "Unexpected upstream package metadata: version=$($package.version), license=$($package.license)"
}
Write-Host "Pinned upstream: mo-miner $($package.version) @ $actual"

if ($InstallBuildPrerequisites) {
    $installer = Join-Path $Upstream "scripts\install-dev.ps1"
    if (-not (Test-Path $installer)) { throw "Pinned upstream prerequisite installer missing." }
    Write-Host "Installing upstream Windows build prerequisites (base,node,cuda,dpcpp)..."
    Invoke-Checked "powershell.exe" @(
        "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $installer,
        "-Component", "base,node,cuda,dpcpp", "-Jobs", "2"
    ) $Upstream
}

$node = Get-Command node -ErrorAction SilentlyContinue
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $node -or -not $npm) { throw "Install Node.js 24.15+ and npm 11.10+ (or use -InstallBuildPrerequisites)." }
$nodeVersion = (& node --version).Trim()
$npmVersion = (& npm --version).Trim()
if ([version]($nodeVersion -replace '^v','') -lt [version]'24.15.0') { throw "Node.js 24.15+ required; found $nodeVersion" }
if ([version]($npmVersion -replace '^v','') -lt [version]'11.10.0') { throw "npm 11.10+ required; found $npmVersion" }

Invoke-Checked "npm.cmd" @("ci", "--ignore-scripts") $Upstream
if (-not $SkipChecks) {
    Invoke-Checked "npm.cmd" @("run", "check") $Upstream
}

if ([string]::IsNullOrWhiteSpace($F2PoolAccount)) {
    $F2PoolAccount = Read-Host "Enter your F2Pool account/sub-account name (not wallet address)"
}
if ($F2PoolAccount -notmatch '^[A-Za-z0-9_-]{1,64}$') {
    throw "F2Pool account name must contain only letters, digits, underscore or hyphen."
}
if ($Worker -notmatch '^[A-Za-z0-9_-]{1,32}$') {
    throw "Worker name must contain only letters, digits, underscore or hyphen."
}

New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
$config = @{
    pools = @(@{
        url = "pearl.f2pool.com"
        port = 5500
        is_tls = $false
        protocol = "pearlhash"
        use_subscribe = $true
        login = "$F2PoolAccount.$Worker"
        pass = "x"
        worker = ""
    })
    pool_ids = @{ primary = 0; donate = $null }
    job = @{ algo = "pearlhash"; dev = "gpu1" }
    algo_params = @{ pearlhash = @{ dev = "gpu1"; backend = "native"; perf = $null } }
    bench_algo_params = 0
    gpu_tune = $(if ($Tune) { 1 } else { 0 })
    log_level = 2
}
$jsonConfig = $config | ConvertTo-Json -Depth 12
[System.IO.File]::WriteAllText($ConfigPath, $jsonConfig, [System.Text.UTF8Encoding]::new($false))
Write-Host "Wrote F2Pool config: $ConfigPath"
Write-Host "Developer donation pool: DISABLED (pool_ids.donate = null)"
if ($Tune) { Write-Host "One-shot GPU tuning: ENABLED (may take longer)" } else { Write-Host "One-shot GPU tuning: disabled; use -Tune for a bounded tuning pass" }
Write-Host "Pool fee is separate and is not modified by this setting."

if (-not $AllowUnverifiedGenericDialect) {
    Write-Host ""
    Write-Host "Build/config preparation completed. Mining was NOT started."
    Write-Host "F2Pool requires a pool-specific protocol; generic PearlHash compatibility is unverified."
    Write-Host "Capture the actual F2Pool protocol with tools/stratum_capture_proxy.py before enabling this path."
    Write-Host "Only for a controlled diagnostic attempt, rerun with -AllowUnverifiedGenericDialect."
    return
}

$oldBackend = $env:MOM_GPU_BACKEND
try {
    $env:MOM_GPU_BACKEND = "nvidia"
    Write-Host ""
    Write-Host "Starting the pinned upstream miner in Engineering Mode."
    Write-Host "First build may take a long time. Keep this window open."
    Write-Host "If F2Pool rejects the handshake, preserve the redacted log; do not switch protocol blindly."
    Invoke-Checked "npm.cmd" @("run", "dev", "--", "mine", $ConfigPath) $Upstream
}
finally {
    $env:MOM_GPU_BACKEND = $oldBackend
}
