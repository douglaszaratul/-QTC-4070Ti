[CmdletBinding()]
param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$UpstreamCommit = "a2f85d6183c06fcd09158bb22232cfebf5c8266a",
    [string]$CudaArch = "nvidia_gpu_sm_80",
    [int]$Jobs = 0
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$ProjectRoot = (Resolve-Path $ProjectRoot).Path
$ThirdParty = Join-Path $ProjectRoot "third_party"
$Upstream = Join-Path $ThirdParty "mo-miner"

Write-Host "PearlMiner upstream CUDA engine bootstrap"
Write-Host "Pinned source: MoneroOcean/mo-miner@$UpstreamCommit"
Write-Host "Target: Windows x64 / NVIDIA CUDA / $CudaArch"
Write-Host ""

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git was not found. Install Git for Windows first."
}
if (-not $env:CUDA_PATH -or -not (Test-Path (Join-Path $env:CUDA_PATH "include\cuda.h"))) {
    throw "CUDA_PATH is missing or invalid. Install the CUDA Toolkit and set CUDA_PATH."
}
if (-not $env:MOM_DPCPP_DIR -or -not (Test-Path (Join-Path $env:MOM_DPCPP_DIR "bin\clang++.exe"))) {
    throw "MOM_DPCPP_DIR is missing. Restore/install the matching Intel DPC++ toolchain before building."
}

New-Item -ItemType Directory -Force -Path $ThirdParty | Out-Null
if (-not (Test-Path $Upstream)) {
    git clone --filter=blob:none https://github.com/MoneroOcean/mo-miner.git $Upstream
    if ($LASTEXITCODE -ne 0) { throw "git clone failed ($LASTEXITCODE)." }
} elseif (-not (Test-Path (Join-Path $Upstream ".git"))) {
    throw "Refusing to overwrite non-Git directory: $Upstream"
}

Push-Location $Upstream
try {
    git fetch --depth 1 origin $UpstreamCommit
    if ($LASTEXITCODE -ne 0) { throw "Unable to fetch pinned upstream commit." }
    git checkout --detach $UpstreamCommit
    if ($LASTEXITCODE -ne 0) { throw "Unable to checkout pinned upstream commit." }

    $actual = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $actual -ne $UpstreamCommit) {
        throw "Pinned source verification failed. Expected $UpstreamCommit, got $actual"
    }

    $license = Get-Content -Raw -LiteralPath (Join-Path $Upstream "LICENSE")
    if ($license -notmatch "GNU GENERAL PUBLIC LICENSE" -or $license -notmatch "Version 3") {
        throw "Upstream license check failed; refusing to build."
    }

    $buildScript = Join-Path $Upstream "scripts\build-sycl-cuda-win.ps1"
    if (-not (Test-Path $buildScript)) { throw "Expected upstream Windows CUDA build script is missing." }

    $buildArgs = @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", $buildScript,
        "-RepoRoot", $Upstream,
        "-CudaArch", $CudaArch,
        "-RequireCuda"
    )
    if ($Jobs -gt 0) { $buildArgs += @("-Jobs", "$Jobs") }

    & powershell.exe @buildArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Upstream CUDA/SYCL engine build failed ($LASTEXITCODE). See the compiler output above."
    }

    Write-Host ""
    Write-Host "Engine build step completed."
    Write-Host "This builds the upstream unified SYCL/CUDA engine DLL only; it does NOT yet produce the final PearlMiner executable."
    Write-Host "Upstream source is pinned and retained at: $Upstream"
    Write-Host "Keep the GPL-3.0-or-later LICENSE and source notices with any redistribution."
}
finally {
    Pop-Location
}
