# Pearl PRL - ForgeMiner capture-mode launcher
# Temporary diagnostic launcher for capturing the actual F2Pool Stratum dialect.
# Copy this file into the SAME folder as the original Start-PEARL-Mining.ps1
# and f2pool-account.txt. Do not overwrite the original launcher.
#
# Start the Python relay from PearlMiner\tools first:
#   python .\stratum_capture_proxy.py
# Keep that window open while this script runs.
#
# This script does NOT start Mihomo and does NOT pass --proxy to ForgeMiner.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $OutputEncoding = [Console]::OutputEncoding
} catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$SoftwareDir = Join-Path $Root 'software'
$MinerDir = Join-Path $SoftwareDir 'forgeminer'
$LogDir = Join-Path $Root 'logs'
$AccountFile = Join-Path $Root 'f2pool-account.txt'
$WorkerName = 'rig4070ti'

$PoolUrl = 'stratum+tcp://127.0.0.1:15500'
$CaptureHost = '127.0.0.1'
$CapturePort = 15500

$MinerZip = Join-Path $SoftwareDir 'ForgeMiner-2.1.2-windows.zip'
$MinerUrl = 'https://github.com/0xHashRaptor/ForgeMiner/releases/download/v2.1.2/ForgeMiner-2.1.2-windows.zip'
$MinerSha256 = '690ca13ff4c2a072caa2ad7f3006e9c4241589f86cff1aeea32f093aac50b9ee'
$PowerLimitW = 190

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host ('ERROR: ' + $Message) -ForegroundColor Red
    throw $Message
}

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-CaptureRelay {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($CaptureHost, $CapturePort, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(3000)) { return $false }
        $client.EndConnect($async)
        return $client.Connected
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Get-F2PoolAccount {
    $account = ''
    if (Test-Path -LiteralPath $AccountFile) {
        $account = (Get-Content -LiteralPath $AccountFile -Raw).Trim()
    }
    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {
        Write-Host 'Enter your F2Pool account/sub-account name (not email, password, or wallet address).' -ForegroundColor Yellow
        do {
            $account = (Read-Host 'F2Pool account name').Trim()
            if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {
                Write-Host 'Invalid format. Use 1-50 letters, digits, underscores, or hyphens.' -ForegroundColor Yellow
            }
        } while ($account -notmatch '^[A-Za-z0-9_-]{1,50}$')
        [IO.File]::WriteAllText($AccountFile, $account, [Text.Encoding]::ASCII)
    }
    return $account
}

function Ensure-Miner {
    New-Item -ItemType Directory -Force -Path $SoftwareDir, $MinerDir | Out-Null
    if (Test-Path -LiteralPath $MinerZip) {
        if ((Get-Sha256 $MinerZip) -ne $MinerSha256) {
            Remove-Item -LiteralPath $MinerZip -Force
        }
    }
    if (-not (Test-Path -LiteralPath $MinerZip)) {
        Write-Host 'Downloading ForgeMiner 2.1.2...' -ForegroundColor Cyan
        try {
            Invoke-WebRequest -Uri $MinerUrl -OutFile $MinerZip -UseBasicParsing
        } catch {
            Stop-WithMessage ('ForgeMiner download failed: ' + $_.Exception.Message)
        }
    }
    if ((Get-Sha256 $MinerZip) -ne $MinerSha256) {
        Remove-Item -LiteralPath $MinerZip -Force -ErrorAction SilentlyContinue
        Stop-WithMessage 'ForgeMiner SHA-256 verification failed. Refusing to run.'
    }

    $exe = Get-ChildItem -LiteralPath $MinerDir -Filter 'forge.exe' -Recurse -File -ErrorAction SilentlyContinue |
        Select-Object -First 1
    $marker = Join-Path $MinerDir '.archive-sha256'
    $oldHash = if (Test-Path -LiteralPath $marker) { (Get-Content -LiteralPath $marker -Raw).Trim() } else { '' }

    if (-not $exe -or $oldHash -ne $MinerSha256) {
        Get-ChildItem -LiteralPath $MinerDir -Force -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Expand-Archive -LiteralPath $MinerZip -DestinationPath $MinerDir -Force
        $exe = Get-ChildItem -LiteralPath $MinerDir -Filter 'forge.exe' -Recurse -File |
            Select-Object -First 1
        if (-not $exe) { Stop-WithMessage 'forge.exe was not found in the verified archive.' }
        Set-Content -LiteralPath $marker -Value $MinerSha256 -Encoding ASCII
    }
    return $exe.FullName
}

try {
    Write-Host '====================================================================' -ForegroundColor DarkCyan
    Write-Host 'Pearl PRL - F2Pool Stratum capture mode' -ForegroundColor Cyan
    Write-Host '====================================================================' -ForegroundColor DarkCyan
    Write-Host 'Temporary diagnostic mode. Original mining launcher remains untouched.' -ForegroundColor Yellow
    Write-Host 'Mihomo will not be started; ForgeMiner will not receive a --proxy argument.' -ForegroundColor Yellow

    if (-not [Environment]::Is64BitOperatingSystem) { Stop-WithMessage '64-bit Windows is required.' }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    if (-not (Test-CaptureRelay)) {
        Stop-WithMessage ("No capture relay is listening at $($CaptureHost):$CapturePort. Start stratum_capture_proxy.py first.")
    }

    $account = Get-F2PoolAccount
    $login = $account + '.' + $WorkerName
    Write-Host ''
    Write-Host 'Checking ForgeMiner...' -ForegroundColor Cyan
    $minerExe = Ensure-Miner

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $log = Join-Path $LogDir ("pearl-capture-$stamp.log")
    Write-Host ''
    Write-Host ('Local capture pool: ' + $PoolUrl) -ForegroundColor Green
    Write-Host ('F2Pool login: ' + $login)
    Write-Host ('Power limit argument: ' + $PowerLimitW + ' W')
    Write-Host ('Miner log: ' + $log)
    Write-Host ''
    Write-Host 'Wait for new job and a share response if possible.' -ForegroundColor Cyan
    Write-Host 'When finished, press Ctrl+C here, then Ctrl+C in the Python relay window.' -ForegroundColor Yellow

    Push-Location (Split-Path -Parent $minerExe)
    try {
        $ErrorActionPreference = 'Continue'
        & $minerExe --algorithm pearlhash --pool $PoolUrl --wallet $login --plimit $PowerLimitW 2>&1 |
            ForEach-Object {
                $line = [string]$_
                Add-Content -LiteralPath $log -Value $line -Encoding UTF8
                Write-Host $line
            }
        $minerExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = 'Stop'
        Pop-Location
    }

    Write-Host ''
    Write-Host ('ForgeMiner exit code: ' + $minerExit) -ForegroundColor Yellow
    Write-Host ('Miner log: ' + $log) -ForegroundColor Cyan
    Write-Host 'Capture log: PearlMiner\tools\f2pool-stratum-redacted.jsonl' -ForegroundColor Cyan
} catch {
    Write-Host ''
    Write-Host ('Run failed: ' + $_.Exception.Message) -ForegroundColor Red
} finally {
    Write-Host ''
    [void](Read-Host 'Press Enter to close this window')
}
