# Pearl PRL - ForgeMiner capture-mode launcher
# Starts the package-private Mihomo core before the redacting Stratum relay is used.
# Original Start-PEARL-Mining.ps1 remains untouched.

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
$PowerLimitW = 190

# These values match the original Start-PEARL-Mining.ps1 exactly.
$ProxyDir = Join-Path $Root 'proxy'
$MihomoExe = Join-Path $ProxyDir 'mihomo.exe'
$MihomoZip = Join-Path $ProxyDir 'mihomo-windows-amd64-compatible-v1.19.34.zip'
$MihomoUrl = 'https://github.com/MetaCubeX/mihomo/releases/download/v1.19.34/mihomo-windows-amd64-compatible-v1.19.34.zip'
$MihomoSha256 = 'cd6738d4648cc1a5f48049a1343b697ab510889d648f045c5c780fc1ab443a79'
$DedicatedProxyPort = 17905
$script:MihomoProcess = $null

$MinerZip = Join-Path $SoftwareDir 'ForgeMiner-2.1.2-windows.zip'
$MinerUrl = 'https://github.com/0xHashRaptor/ForgeMiner/releases/download/v2.1.2/ForgeMiner-2.1.2-windows.zip'
$MinerSha256 = '690ca13ff4c2a072caa2ad7f3006e9c4241589f86cff1aeea32f093aac50b9ee'

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host ('ERROR: ' + $Message) -ForegroundColor Red
    throw $Message
}

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Ensure-Mihomo {
    New-Item -ItemType Directory -Force -Path $ProxyDir | Out-Null
    if (Test-Path -LiteralPath $MihomoExe) { return }
    Write-Host 'Mihomo core not found; downloading official v1.19.34...' -ForegroundColor Cyan
    if (-not (Test-Path -LiteralPath $MihomoZip) -or (Get-Sha256 $MihomoZip) -ne $MihomoSha256) {
        Remove-Item -LiteralPath $MihomoZip -Force -ErrorAction SilentlyContinue
        try { Invoke-WebRequest -Uri $MihomoUrl -OutFile $MihomoZip -UseBasicParsing }
        catch { Stop-WithMessage ('Mihomo download failed: ' + $_.Exception.Message) }
    }
    if ((Get-Sha256 $MihomoZip) -ne $MihomoSha256) {
        Remove-Item -LiteralPath $MihomoZip -Force -ErrorAction SilentlyContinue
        Stop-WithMessage 'Mihomo SHA-256 verification failed.'
    }
    Expand-Archive -LiteralPath $MihomoZip -DestinationPath $ProxyDir -Force
    $candidate = Get-ChildItem -LiteralPath $ProxyDir -Filter 'mihomo*.exe' -File | Select-Object -First 1
    if (-not $candidate) { Stop-WithMessage 'mihomo.exe was not found in the verified archive.' }
    if ($candidate.FullName -ne $MihomoExe) { Move-Item -LiteralPath $candidate.FullName -Destination $MihomoExe -Force }
}

function Start-IndependentProxy {
    Ensure-Mihomo
    $config = Join-Path $ProxyDir 'config.yaml'
    if (-not (Test-Path -LiteralPath $config)) { Stop-WithMessage 'Missing proxy\config.yaml. Keep the complete original mining package together.' }

    $existing = Get-NetTCPConnection -State Listen -LocalPort $DedicatedProxyPort -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) { Stop-WithMessage "Port $DedicatedProxyPort is already occupied. Refusing to use an unknown proxy." }

    Write-Host 'Validating private Mihomo configuration...' -ForegroundColor Cyan
    $test = & $MihomoExe -t -d $ProxyDir -f $config 2>&1
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage ('Mihomo config validation failed: ' + ($test -join ' ')) }

    $outLog = Join-Path $LogDir 'mihomo-capture-out.log'
    $errLog = Join-Path $LogDir 'mihomo-capture-error.log'
    Write-Host 'Starting package-private Mihomo (separate from Clash Verge)...' -ForegroundColor Cyan
    $arguments = @('-d', ('"' + $ProxyDir + '"'), '-f', ('"' + $config + '"'))
    $script:MihomoProcess = Start-Process -FilePath $MihomoExe -ArgumentList $arguments -WorkingDirectory $ProxyDir -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Set-Content -LiteralPath (Join-Path $ProxyDir 'mihomo-capture.pid') -Value $script:MihomoProcess.Id -Encoding ASCII

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if ($script:MihomoProcess.HasExited) { Stop-WithMessage 'Mihomo exited unexpectedly. Check logs\mihomo-capture-error.log.' }
        $listener = Get-NetTCPConnection -State Listen -LocalPort $DedicatedProxyPort -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($listener) { $ready = $true; break }
    }
    if (-not $ready) { Stop-WithMessage 'Private SOCKS5 port did not start within 30 seconds. Check logs\mihomo-capture-error.log.' }
    Write-Host "Private SOCKS5 is listening at 127.0.0.1:$DedicatedProxyPort" -ForegroundColor Green
}

function Stop-IndependentProxy {
    if ($null -ne $script:MihomoProcess) {
        try {
            if (-not $script:MihomoProcess.HasExited) { Stop-Process -Id $script:MihomoProcess.Id -Force -ErrorAction SilentlyContinue }
        } catch {}
        try { Remove-Item -LiteralPath (Join-Path $ProxyDir 'mihomo-capture.pid') -Force -ErrorAction SilentlyContinue } catch {}
        $script:MihomoProcess = $null
    }
}

function Test-CaptureRelay {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($CaptureHost, $CapturePort, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(3000)) { return $false }
        $client.EndConnect($async)
        return $client.Connected
    } catch { return $false }
    finally { $client.Close() }
}

function Get-F2PoolAccount {
    $account = ''
    if (Test-Path -LiteralPath $AccountFile) { $account = (Get-Content -LiteralPath $AccountFile -Raw).Trim() }
    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {
        Write-Host 'Enter your F2Pool account/sub-account name (not email, password, or wallet address).' -ForegroundColor Yellow
        do {
            $account = (Read-Host 'F2Pool account name').Trim()
            if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') { Write-Host 'Invalid format. Use 1-50 letters, digits, underscores, or hyphens.' -ForegroundColor Yellow }
        } while ($account -notmatch '^[A-Za-z0-9_-]{1,50}$')
        [IO.File]::WriteAllText($AccountFile, $account, [Text.Encoding]::ASCII)
    }
    return $account
}

function Ensure-Miner {
    New-Item -ItemType Directory -Force -Path $SoftwareDir, $MinerDir | Out-Null
    if (Test-Path -LiteralPath $MinerZip) {
        if ((Get-Sha256 $MinerZip) -ne $MinerSha256) { Remove-Item -LiteralPath $MinerZip -Force }
    }
    if (-not (Test-Path -LiteralPath $MinerZip)) {
        Write-Host 'Downloading ForgeMiner 2.1.2...' -ForegroundColor Cyan
        try { Invoke-WebRequest -Uri $MinerUrl -OutFile $MinerZip -UseBasicParsing }
        catch { Stop-WithMessage ('ForgeMiner download failed: ' + $_.Exception.Message) }
    }
    if ((Get-Sha256 $MinerZip) -ne $MinerSha256) {
        Remove-Item -LiteralPath $MinerZip -Force -ErrorAction SilentlyContinue
        Stop-WithMessage 'ForgeMiner SHA-256 verification failed. Refusing to run.'
    }
    $exe = Get-ChildItem -LiteralPath $MinerDir -Filter 'forge.exe' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
    $marker = Join-Path $MinerDir '.archive-sha256'
    $oldHash = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { '' }
    if (-not $exe -or $oldHash -ne $MinerSha256) {
        Get-ChildItem -LiteralPath $MinerDir -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Expand-Archive -LiteralPath $MinerZip -DestinationPath $MinerDir -Force
        $exe = Get-ChildItem -LiteralPath $MinerDir -Filter 'forge.exe' -Recurse -File | Select-Object -First 1
        if (-not $exe) { Stop-WithMessage 'forge.exe was not found in the verified archive.' }
        Set-Content -LiteralPath $marker -Value $MinerSha256 -Encoding ASCII
    }
    return $exe.FullName
}

try {
    Write-Host '====================================================================' -ForegroundColor DarkCyan
    Write-Host 'Pearl PRL - F2Pool Stratum capture mode' -ForegroundColor Cyan
    Write-Host '====================================================================' -ForegroundColor DarkCyan
    Write-Host 'Original Start-PEARL-Mining.ps1 is not modified.' -ForegroundColor Yellow
    if (-not [Environment]::Is64BitOperatingSystem) { Stop-WithMessage '64-bit Windows is required.' }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    Start-IndependentProxy
    if (-not (Test-CaptureRelay)) { Stop-WithMessage "No capture relay is listening at $($CaptureHost):$CapturePort. Start the Python relay with SOCKS5 upstream first." }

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
    Write-Host ('Private proxy: socks5://127.0.0.1:' + $DedicatedProxyPort)
    Write-Host ('Miner log: ' + $log)
    Write-Host 'Wait for the miner to receive a new job. This is a temporary diagnostic run.' -ForegroundColor Cyan
    Write-Host 'Press Ctrl+C here to stop ForgeMiner; the private Mihomo core will then be closed.' -ForegroundColor Yellow

    Push-Location (Split-Path -Parent $minerExe)
    try {
        $ErrorActionPreference = 'Continue'
        & $minerExe --algorithm pearlhash --pool $PoolUrl --wallet $login --plimit $PowerLimitW 2>&1 | ForEach-Object {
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
    Write-Host 'Redacted capture log: PearlMiner\tools\f2pool-stratum-redacted.jsonl' -ForegroundColor Cyan
} catch {
    Write-Host ''
    Write-Host ('Run failed: ' + $_.Exception.Message) -ForegroundColor Red
} finally {
    Stop-IndependentProxy
    Write-Host 'Private Mihomo core stopped.' -ForegroundColor DarkGray
    Write-Host ''
    [void](Read-Host 'Press Enter to close this window')
}
