param([Parameter(Mandatory=$true)][ValidateSet('peak','jetski06')][string]$MinerId)
$ErrorActionPreference='Stop'
$Root = Split-Path -Parent $PSScriptRoot
$SoftwareDir=Join-Path $Root 'software'
$MinerRoot=Join-Path $SoftwareDir 'miners'
$ProxyDir=Join-Path $Root 'proxy'
$ProxyProfileDir=Join-Path $ProxyDir 'profile'
$ProxyConfig=Join-Path $ProxyProfileDir 'config.yaml'
$LogDir=Join-Path $Root 'logs'
$MihomoDir=Join-Path $SoftwareDir 'mihomo'
$MihomoExe=Join-Path $MihomoDir 'mihomo.exe'
$MihomoZip=Join-Path $SoftwareDir 'mihomo-windows-amd64-v1.19.34.zip'
$MihomoUrl='https://github.com/MetaCubeX/mihomo/releases/download/v1.19.34/mihomo-windows-amd64-v1.19.34.zip'
$MihomoSha='f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488'
$MihomoPort=17907
$QtcControllerPort=17908
$QtcControllerSecret='qtc-local-watchdog-7f9c2e41a8b64d30b5e16c93'
$script:QtcProxyGroup=$null
$script:MihomoProcess=$null
$WatchdogJob=$null
New-Item -ItemType Directory -Force -Path $SoftwareDir,$MinerRoot,$ProxyDir,$ProxyProfileDir,$LogDir | Out-Null
function Stop-WithMessage([string]$Message) { throw $Message }
function Test-Socks5PoolTunnel {
 param([int]$Port=17907,[int]$TimeoutMs=2500)
 $c=New-Object System.Net.Sockets.TcpClient
 try {
  $ar=$c.BeginConnect('127.0.0.1',$Port,$null,$null); if(-not $ar.AsyncWaitHandle.WaitOne($TimeoutMs)){return $false}; $c.EndConnect($ar)
  $s=$c.GetStream(); $s.ReadTimeout=$TimeoutMs; $s.WriteTimeout=$TimeoutMs
  $h=[byte[]]@(5,1,0); $s.Write($h,0,$h.Length); $r=New-Object byte[] 2
  if($s.Read($r,0,2)-ne 2 -or $r[0]-ne 5 -or $r[1]-ne 0){return $false}
  $hb=[Text.Encoding]::ASCII.GetBytes('qtc.f2pool.com'); $q=New-Object byte[] (7+$hb.Length)
  $q[0]=5;$q[1]=1;$q[2]=0;$q[3]=3;$q[4]=[byte]$hb.Length;[Array]::Copy($hb,0,$q,5,$hb.Length)
  $q[5+$hb.Length]=[byte](4500 -shr 8);$q[6+$hb.Length]=[byte](4500 -band 255);$s.Write($q,0,$q.Length)
  $head=New-Object byte[] 4; if($s.Read($head,0,4)-ne 4 -or $head[1]-ne 0){return $false}
  $len=switch([int]$head[3]){1{4;break} 4{16;break} 3{$d=New-Object byte[] 1;if($s.Read($d,0,1)-ne 1){return $false};[int]$d[0];break} default{return $false}}
  $tail=New-Object byte[] ($len+2);$off=0;while($off-lt$tail.Length){$n=$s.Read($tail,$off,$tail.Length-$off);if($n-le 0){return $false};$off+=$n};return $true
 } catch { return $false } finally { $c.Close() }
}
function Remove-YamlTopLevelKey {
    param([string[]]$Lines, [string]$Key)
    $result = New-Object 'System.Collections.Generic.List[string]'
    $skip = $false
    $pattern = '^' + [regex]::Escape($Key) + '\s*:'
    foreach ($line in $Lines) {
        if ($line -match '^\S' -and $line -notmatch '^\s*#') {
            if ($line -match $pattern) { $skip = $true; continue }
            $skip = $false
        }
        if (-not $skip) { $result.Add($line) }
    }
    return $result.ToArray()
}
function Copy-ProxyConfigDependencies([string]$SourceDirectory) {
    foreach ($folder in @('profiles','rules','rule-providers','proxy-providers','providers','scripts','GeoIP','geodata','ui')) {
        $p = Join-Path $SourceDirectory $folder
        if (Test-Path -LiteralPath $p -PathType Container) { Copy-Item -LiteralPath $p -Destination $ProxyProfileDir -Recurse -Force }
    }
    foreach ($name in @('cache.db','cache.db-wal','cache.db-shm','Country.mmdb','GeoLite2-Country.mmdb')) {
        $p = Join-Path $SourceDirectory $name
        if (Test-Path -LiteralPath $p -PathType Leaf) { try { Copy-Item -LiteralPath $p -Destination $ProxyProfileDir -Force -ErrorAction Stop } catch { } }
    }
}
function Import-IndependentProxyConfig {
    New-Item -ItemType Directory -Force -Path $ProxyDir,$ProxyProfileDir | Out-Null
    $manual = Join-Path $ProxyDir 'config.yaml'
    if (Test-Path -LiteralPath $manual -PathType Leaf) {
        Copy-Item -LiteralPath $manual -Destination $ProxyConfig -Force
        Copy-ProxyConfigDependencies $ProxyDir
        Write-Host '使用 proxy\config.yaml 中的独立代理配置。' -ForegroundColor Green
        return
    }
    if (Test-Path -LiteralPath $ProxyConfig -PathType Leaf) {
        Write-Host '使用本包上次保存的独立代理配置；无需启动 Clash Verge。' -ForegroundColor Green
        return
    }
    $roots = @()
    if ($env:APPDATA) {
        $roots += (Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev')
        $roots += (Join-Path $env:APPDATA 'clash-verge')
    }
    if ($env:USERPROFILE) { $roots += (Join-Path $env:USERPROFILE '.config\clash') }
    $candidates = @()
    foreach ($r in $roots) { $candidates += (Join-Path $r 'clash-verge.yaml') }
    foreach ($r in $roots) { $candidates += (Join-Path $r 'config.yaml') }
    $source = $null
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        try {
            $t = Get-Content -LiteralPath $candidate -Raw -Encoding UTF8
            if ($t -match '(?m)^proxy-groups\s*:' -and ($t -match '(?m)^proxies\s*:' -or $t -match '(?m)^proxy-providers\s*:')) { $source = $candidate; break }
        } catch { }
    }
    if (-not $source) { Stop-WithMessage ('找不到可用的 Clash Verge 配置。请将完整运行配置复制到 ' + $manual + '；通常位于 %APPDATA%\io.github.clash-verge-rev.clash-verge-rev\clash-verge.yaml。不要分享配置文件。') }
    Copy-Item -LiteralPath $source -Destination $ProxyConfig -Force
    Copy-ProxyConfigDependencies (Split-Path -Parent $source)
    Write-Host ('已从 Clash Verge 复制独立配置：' + $source) -ForegroundColor Green
    Write-Host '原 Clash Verge 配置不会被修改。' -ForegroundColor Green
}
function Prepare-IndependentProxyConfig {
    Import-IndependentProxyConfig
    $configText = Get-Content -LiteralPath $ProxyConfig -Raw -Encoding UTF8
    if ($configText -notmatch '(?m)^proxy-groups\s*:') { Stop-WithMessage '代理配置缺少 proxy-groups。' }
    $section = [regex]::Match($configText,'(?ms)^rules\s*:\s*(?<body>.*?)(?=^[^\s#][^:\r\n]*\s*:|\z)')
    if (-not $section.Success) { Stop-WithMessage '代理配置没有 rules 区段。请导入完整运行配置。' }
    $matches = [regex]::Matches($section.Groups['body'].Value,'(?im)^\s*-\s*MATCH\s*,\s*([^,\r\n#]+)')
    if ($matches.Count -eq 0) { Stop-WithMessage '代理配置没有 MATCH 兜底规则。' }
    $group = $matches[$matches.Count-1].Groups[1].Value.Trim().Trim('"').Trim("'")
    if ([string]::IsNullOrWhiteSpace($group) -or $group -match '^(?i)(DIRECT|REJECT|REJECT-DROP|PASS)$') {
        Stop-WithMessage ('MATCH 规则未指向代理组（'+$group+'），为避免矿池直连已停止。')
    }
    $lines = @($configText -split "\r?\n")
    foreach ($key in @('port','socks-port','redir-port','tproxy-port','mixed-port','allow-lan','bind-address','mode','log-level','external-controller','external-controller-tls','external-ui','external-ui-url','external-ui-name','secret','authentication','tun','listeners','tcp-concurrent')) {
        $lines = @(Remove-YamlTopLevelKey -Lines $lines -Key $key)
    }
    $ri=-1
    for ($i=0;$i -lt $lines.Count;$i++) { if ($lines[$i] -match '^rules\s*:') { $ri=$i; break } }
    if ($ri -lt 0) { Stop-WithMessage '代理配置处理失败：找不到 rules。' }
    $safe=$group.Replace('\','\\').Replace('"','\"')
    # Convert only the isolated MATCH target group to a controllable selector; never touch Clash Verge's source config.
    $groupStart = -1
    $groupIndent = -1
    for ($i=0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^(?<indent>\s*)-\s*name\s*:\s*(?<name>.+?)\s*$') {
            $candidate = $Matches['name'].Trim().Trim('"').Trim("'")
            if ($candidate -eq $group) { $groupStart=$i; $groupIndent=$Matches['indent'].Length; break }
        }
    }
    if ($groupStart -lt 0) { Stop-WithMessage ('找不到 MATCH 所指向的代理组：'+$group+'。为避免意外直连，已停止。') }
    $groupEnd=$lines.Count
    for ($i=$groupStart+1; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\S' -and $lines[$i] -notmatch '^\s*#') { $groupEnd=$i; break }
        if ($lines[$i] -match '^(?<indent>\s*)-\s+' -and $Matches['indent'].Length -eq $groupIndent) { $groupEnd=$i; break }
    }
    $typeIndex=-1
    $hasCandidates=$false
    for ($i=$groupStart+1; $i -lt $groupEnd; $i++) {
        if ($lines[$i] -match '^\s*type\s*:') { $typeIndex=$i }
        if ($lines[$i] -match '^\s*(proxies|use|include-all)\s*:') { $hasCandidates=$true }
    }
    if (-not $hasCandidates) { Stop-WithMessage ('代理组 '+$group+' 没有可供自动测速的节点列表或 provider。') }
    if ($typeIndex -ge 0) { $lines[$typeIndex] = ($lines[$typeIndex] -replace ':\s*.*$', ': select') }
    else {
        $lines = @($lines[0..$groupStart]) + @('    type: select') + @($lines[($groupStart+1)..($lines.Count-1)])
        $groupEnd++
        $typeIndex=$groupStart+1
    }
    $cleanGroupLines = New-Object 'System.Collections.Generic.List[string]'
    for ($i=0; $i -lt $lines.Count; $i++) {
        if ($i -gt $groupStart -and $i -lt $groupEnd -and $lines[$i] -match '^\s*(url|interval|tolerance|lazy|expected-status)\s*:') { continue }
        $cleanGroupLines.Add([string]$lines[$i])
    }
    $lines = $cleanGroupLines.ToArray()
    # Recalculate after possible selector-type insertion so the F2Pool route lands inside rules.
    $ri=-1
    for ($i=0;$i -lt $lines.Count;$i++) { if ($lines[$i] -match '^rules\s*:') { $ri=$i; break } }
    if ($ri -lt 0) { Stop-WithMessage '代理配置处理失败：找不到 rules。' }
    $script:QtcProxyGroup = $group
    Write-Host ('QTC 独立代理组已启用鱼池 TCP 主动故障切换：'+$group+'（20 秒检查，连续 3 次失败触发）') -ForegroundColor Green
    $list=New-Object 'System.Collections.Generic.List[string]'
    foreach ($line in $lines) { $list.Add([string]$line) }
    $list.Insert($ri+1,'  - "DOMAIN,qtc.f2pool.com,'+$safe+'"')
    $final=@('mixed-port: 17907','allow-lan: false','bind-address: 127.0.0.1','mode: rule','log-level: warning','tcp-concurrent: true','external-controller: 127.0.0.1:17908',('secret: '+$script:QtcControllerSecret)) + @($list.ToArray())
    $di=-1
    for ($i=0;$i -lt $final.Count;$i++) { if ($final[$i] -match '^dns\s*:') { $di=$i; break } }
    if ($di -ge 0) {
        $de=$di+1
        while ($de -lt $final.Count -and ($final[$de] -notmatch '^\S' -or $final[$de] -match '^\s*#')) { $de++ }
        $li=-1
        for ($i=$di+1;$i -lt $de;$i++) { if ($final[$i] -match '^\s+listen\s*:') { $li=$i; break } }
        if ($li -ge 0) { $final[$li]='  listen: 127.0.0.1:17909' }
        else {
            $dl=New-Object 'System.Collections.Generic.List[string]'
            foreach ($line in $final) { $dl.Add([string]$line) }
            $dl.Insert($di+1,'  listen: 127.0.0.1:17909')
            $final=$dl.ToArray()
        }
    }
    Set-Content -LiteralPath $ProxyConfig -Value $final -Encoding UTF8
    Write-Host ('QTC 已强制路由到代理组：'+$group) -ForegroundColor Green
}
function Start-F2PoolWatchdog([string]$LogPath) {
    $job = Start-Job -ArgumentList @($MihomoPort,$QtcControllerPort,$QtcControllerSecret,$script:QtcProxyGroup,$LogPath) -ScriptBlock {
        param([int]$SocksPort,[int]$ControllerPort,[string]$Secret,[string]$Group,[string]$LogFile)
        function Write-WatchLog([string]$Message) {
            try { Add-Content -LiteralPath $LogFile -Value ('[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),$Message) -Encoding UTF8 } catch { }
        }
        function Read-Exact([System.IO.Stream]$Stream,[int]$Count) {
            $buffer=New-Object byte[] $Count; $offset=0
            while($offset -lt $Count) {
                $n=$Stream.Read($buffer,$offset,$Count-$offset)
                if($n -le 0) { return $null }
                $offset += $n
            }
            return ,$buffer
        }
        function Test-PoolThroughSocks([int]$Port) {
            $client=New-Object System.Net.Sockets.TcpClient
            try {
                $client.ReceiveTimeout=2500; $client.SendTimeout=2500
                $client.Connect('127.0.0.1',$Port)
                $stream=$client.GetStream(); $stream.ReadTimeout=2500; $stream.WriteTimeout=2500
                $hello=[byte[]]@(5,1,0); $stream.Write($hello,0,$hello.Length)
                $reply=Read-Exact $stream 2
                if($null -eq $reply -or $reply[0] -ne 5 -or $reply[1] -ne 0) { return $false }
                $hostBytes=[Text.Encoding]::ASCII.GetBytes('qtc.f2pool.com')
                $request=New-Object byte[] (7+$hostBytes.Length)
                $request[0]=5; $request[1]=1; $request[2]=0; $request[3]=3
                $request[4]=[byte]$hostBytes.Length
                [Array]::Copy($hostBytes,0,$request,5,$hostBytes.Length)
                $request[5+$hostBytes.Length]=[byte](4500 -shr 8)
                $request[6+$hostBytes.Length]=[byte](4500 -band 255)
                $stream.Write($request,0,$request.Length)
                $head=Read-Exact $stream 4
                if($null -eq $head -or $head[0] -ne 5 -or $head[1] -ne 0) { return $false }
                switch([int]$head[3]) {
                    1 { $length=4 }
                    4 { $length=16 }
                    3 { $d=Read-Exact $stream 1; if($null -eq $d){return $false}; $length=[int]$d[0] }
                    default { return $false }
                }
                if($null -eq (Read-Exact $stream $length)) { return $false }
                if($null -eq (Read-Exact $stream 2)) { return $false }
                return $true
            } catch { return $false } finally { $client.Close() }
        }
        $base='http://127.0.0.1:'+$ControllerPort
        $headers=@{ Authorization=('Bearer '+$Secret) }
        $failures=0
        Write-WatchLog '鱼池 TCP 监测已启动；每 20 秒检测一次，连续 3 次失败触发节点轮换。'
        while($true) {
            try {
                if(Test-PoolThroughSocks $SocksPort) {
                    if($failures -gt 0) { Write-WatchLog '鱼池 TCP 隧道恢复正常。' }
                    $failures=0
                } else {
                    $failures++
                    Write-WatchLog ('鱼池 TCP 检测失败（'+$failures+'/3）。')
                    if($failures -ge 3) {
                        $encoded=[uri]::EscapeDataString($Group)
                        $all=Invoke-RestMethod -Uri ($base+'/proxies') -Headers $headers -Method Get -TimeoutSec 5
                        $groupInfo=$all.proxies.PSObject.Properties[$Group].Value
                        if($null -eq $groupInfo) { throw ('控制接口中找不到代理组：'+$Group) }
                        $candidates=@($groupInfo.all | Where-Object {
                            if($_ -and $_ -notmatch '(?i)^(DIRECT|REJECT|REJECT-DROP|PASS)$') {
                                $entry=$all.proxies.PSObject.Properties[[string]$_].Value
                                $entry -and $entry.type -notin @('Selector','URLTest','Fallback','LoadBalance','Relay')
                            }
                        })
                        $current=[string]$groupInfo.now
                        Write-WatchLog ('当前节点 '+$current+' 不通，准备检查 '+$candidates.Count+' 个候选节点。')
                        $recovered=$false
                        foreach($candidate in $candidates) {
                            if([string]$candidate -eq $current) { continue }
                            $body=@{name=[string]$candidate} | ConvertTo-Json -Compress
                            Invoke-RestMethod -Uri ($base+'/proxies/'+$encoded) -Headers $headers -Method Put -ContentType 'application/json' -Body $body -TimeoutSec 5 | Out-Null
                            Start-Sleep -Seconds 3
                            if(Test-PoolThroughSocks $SocksPort) {
                                Write-WatchLog ('切换成功：'+$current+' -> '+$candidate+'；qtc.f2pool.com:4500 已恢复。')
                                $recovered=$true
                                $failures=0
                                break
                            }
                            Write-WatchLog ('候选节点不可用：'+$candidate)
                        }
                        if(-not $recovered) {
                            Write-WatchLog '当前所有候选节点均未通过鱼池 TCP 检测；稍后重新尝试。'
                            $failures=0
                        }
                    }
                }
            } catch {
                Write-WatchLog ('监测/切换异常：'+$_.Exception.Message)
            }
            Start-Sleep -Seconds 20
        }
    }
    return $job
}

function Stop-IndependentMihomo {
    try {
        if ($null -ne $script:MihomoProcess -and -not $script:MihomoProcess.HasExited) {
            Stop-Process -Id $script:MihomoProcess.Id -Force -ErrorAction SilentlyContinue
            $script:MihomoProcess.WaitForExit(5000) | Out-Null
        }
    } catch { }
    $script:MihomoProcess=$null
}
function Start-IndependentMihomo {
    if (-not (Test-Path -LiteralPath $MihomoExe -PathType Leaf)) { Stop-WithMessage ('找不到内置 Mihomo：'+$MihomoExe) }
    Prepare-IndependentProxyConfig
    $saved=$ErrorActionPreference
    try {
        $ErrorActionPreference='Continue'
        $test=@(& $MihomoExe -t -d $ProxyProfileDir -f $ProxyConfig 2>&1)
        $exit=$LASTEXITCODE
    } finally { $ErrorActionPreference=$saved }
    if ($exit -ne 0) { Stop-WithMessage ('Mihomo 配置校验失败：'+(@($test|ForEach-Object{[string]$_}) -join [Environment]::NewLine)) }
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
    $out=Join-Path $ProxyDir ('mihomo-'+$stamp+'.stdout.log')
    $err=Join-Path $ProxyDir ('mihomo-'+$stamp+'.stderr.log')
    $args='-d "'+$ProxyProfileDir+'" -f "'+$ProxyConfig+'"'
    $script:MihomoProcess=Start-Process -FilePath $MihomoExe -ArgumentList $args -WorkingDirectory $ProxyProfileDir -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
    Write-Host '正在启动独立 Mihomo（SOCKS5 127.0.0.1:17907）...' -ForegroundColor Cyan
    for ($n=0;$n -lt 25;$n++) {
        if ($null -eq $script:MihomoProcess -or $script:MihomoProcess.HasExited) { break }
        if (Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 2500) {
            Write-Host '独立代理已就绪，且已实测连接 qtc.f2pool.com:4500。' -ForegroundColor Green
            return 'socks5://127.0.0.1:17907'
        }
        Start-Sleep -Seconds 1
    }
    $diag=''
    foreach ($p in @($out,$err)) { if (Test-Path $p) { $diag += [Environment]::NewLine+((Get-Content -LiteralPath $p -Tail 25 -ErrorAction SilentlyContinue) -join [Environment]::NewLine) } }
    Stop-IndependentMihomo
    Stop-WithMessage ('独立 Mihomo 无法建立 QTC 隧道，请检查节点和 TCP 4500。'+$diag)
}

function Get-VerifiedDownload([string]$Url,[string]$Path,[string]$Sha,[string]$Label) {
 if(-not(Test-Path -LiteralPath $Path -PathType Leaf)){& curl.exe -fL --retry 3 --retry-delay 2 -o $Path $Url;if($LASTEXITCODE-ne 0){Stop-WithMessage ('Download failed: '+$Label)}}
 $actual=(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant();if($actual-ne $Sha.ToLowerInvariant()){Remove-Item -LiteralPath $Path -Force;Stop-WithMessage ($Label+' SHA-256 mismatch; refusing to execute.')}
}
function Initialize-Software {
 Get-VerifiedDownload $MihomoUrl $MihomoZip $MihomoSha 'Mihomo 1.19.34'
 if(-not(Test-Path -LiteralPath $MihomoExe -PathType Leaf)){New-Item -ItemType Directory -Force -Path $MihomoDir|Out-Null;Expand-Archive -LiteralPath $MihomoZip -DestinationPath $MihomoDir -Force;$f=Get-ChildItem $MihomoDir -Filter '*.exe' -Recurse|Select-Object -First 1;if(-not $f){Stop-WithMessage 'Mihomo executable missing'};Copy-Item $f.FullName $MihomoExe -Force}
 if($MinerId-eq 'peak'){$script:Version='2.22.2';$script:ZipName='peakminer-2.22.2-windows-x86_64.zip';$script:Url='https://github.com/peakminer/peakminer/releases/download/v2.22.2/peakminer-2.22.2-windows-x86_64.zip';$script:Sha='8aff174de24887da1a0b68bf80abff48b3f09fba46ade97674a10c51fe073d0c';$script:ExeName='peakminer.exe';$script:MinerDir=Join-Path $MinerRoot 'PeakMiner-2.22.2'}
 else{$script:Version='0.0.6';$script:ZipName='JETSKI-Miner-Windows-0.0.6.zip';$script:Url='https://github.com/jtskxx/JETSKI-Miner/releases/download/0.0.6/JETSKI-Miner-Windows-0.0.6.zip';$script:Sha='813c7327fb70b98de39043bf68bf1773de1a467de21494613a7444ff26787dd4';$script:ExeName='JETSKI-Miner.exe';$script:MinerDir=Join-Path $MinerRoot 'JETSKI-Miner-0.0.6'}
 New-Item -ItemType Directory -Force -Path $script:MinerDir|Out-Null;$zip=Join-Path $script:MinerDir $script:ZipName;Get-VerifiedDownload $script:Url $zip $script:Sha $script:Version
 if(-not(Get-ChildItem $script:MinerDir -Filter $script:ExeName -Recurse -File|Select-Object -First 1)){Expand-Archive -LiteralPath $zip -DestinationPath $script:MinerDir -Force}
 $exe=Get-ChildItem $script:MinerDir -Filter $script:ExeName -Recurse -File|Select-Object -First 1;if(-not $exe){Stop-WithMessage ($script:ExeName+' not found')};$script:MinerExe=$exe.FullName
}
function Get-Login {
 $f=Join-Path $Root 'config\f2pool-account.txt';if(-not(Test-Path $f)){Stop-WithMessage 'Missing config\f2pool-account.txt'};$a=(Get-Content $f -Raw).Trim();if($a-notmatch '^[A-Za-z0-9_-]{1,50}$'){Stop-WithMessage 'Invalid F2Pool account'}
 if($MinerId-eq 'peak'){$w='rig4070ti-peak'}else{$w='rig4070ti-quantuski06'};return ($a+'.'+$w)
}
try {
 Initialize-Software;$login=Get-Login;$null=Start-IndependentMihomo
 if(-not(Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 4000)){Stop-WithMessage 'SOCKS5 tunnel cannot reach qtc.f2pool.com:4500'}
 $WatchdogJob=Start-F2PoolWatchdog -LogPath (Join-Path $LogDir 'f2pool-watchdog.log')
 $proxy='socks5://127.0.0.1:17907'
 if($MinerId-eq 'peak'){$args=@('--coin','quantus','-o','stratum+tcp://qtc.f2pool.com:4500','-u',$login,'--proxy',$proxy)}
 else{$p=$login.Split('.',2);$args=@('-a','quantus','-u',$p[0],'-w',$p[1],'-p','qtc.f2pool.com:4500','--proxy',$proxy,'--no-auto-update','--no-telemetry','--log','2')}
 # The only intended visible window is the miner's live console. Supervisor and Mihomo stay hidden.
 $proc=Start-Process -FilePath $script:MinerExe -ArgumentList $args -WorkingDirectory (Split-Path -Parent $script:MinerExe) -WindowStyle Normal -PassThru;$proc.WaitForExit()
 Add-Content (Join-Path $LogDir 'miner-exits.log') ('[{0}] {1} exit={2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),$MinerId,$proc.ExitCode) -Encoding UTF8
} catch {
 Add-Content (Join-Path $LogDir 'launcher-errors.log') ('[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),$_.Exception.Message) -Encoding UTF8
 try{$ws=New-Object -ComObject WScript.Shell;[void]$ws.Popup(('Miner launch failed. See logs\launcher-errors.log`n'+$_.Exception.Message),0,'Miner launcher',48)}catch{}
} finally {
 if($null-ne $WatchdogJob){Stop-Job $WatchdogJob -ErrorAction SilentlyContinue;Remove-Job $WatchdogJob -Force -ErrorAction SilentlyContinue};Stop-IndependentMihomo
}
