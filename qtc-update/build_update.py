#!/usr/bin/env python3
from pathlib import Path
import argparse, hashlib, shutil, zipfile

ORIG_SHA="3041afadb0c982594b1395010a95288fa98369ececff89028f66a33e718b82b1"
M_ZIP_SHA="f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488"
M_EXE_SHA="3252ed9449c0e904fd07452b18366b90da77e14a5696e567de11d7839d6cf4b6"

F=r'''function Remove-YamlTopLevelKey {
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
    # Convert only the isolated MATCH target group to url-test; never touch Clash Verge's source config.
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
    if ($typeIndex -ge 0) { $lines[$typeIndex] = ($lines[$typeIndex] -replace ':\s*.*
    else {
        $lines = @($lines[0..$groupStart]) + @('    type: url-test') + @($lines[($groupStart+1)..($lines.Count-1)])
        $groupEnd++
        $typeIndex=$groupStart+1
    }
    $script:QtcProxyGroup = $group
    Write-Host ('QTC 独立代理组已设为可控选择组：'+$group+'；运行期间由鱼池 TCP 监测器主动切换节点。') -ForegroundColor Green
    $list=New-Object 'System.Collections.Generic.List[string]'
            foreach ($item in $lines) { $list.Add([string]$item) }
            $list.Insert($insertAt,$line)
            $lines=$list.ToArray()
            $insertAt++
            $groupEnd++
        }
    }
    Write-Host ('QTC 独立代理组已启用自动健康测速与故障切换：'+$group+'（30 秒检查，容差 150ms）') -ForegroundColor Green
    $list=New-Object 'System.Collections.Generic.List[string]'
    foreach ($line in $lines) { $list.Add([string]$line) }
    $list.Insert($ri+1,'  - "DOMAIN,qtc.f2pool.com,'+$safe+'"')
    $final=@('mixed-port: 17905','allow-lan: false','bind-address: 127.0.0.1','mode: rule','log-level: warning','tcp-concurrent: true','external-controller: 127.0.0.1:17906',('secret: '+$script:QtcControllerSecret)) + @($list.ToArray())
    $di=-1
    for ($i=0;$i -lt $final.Count;$i++) { if ($final[$i] -match '^dns\s*:') { $di=$i; break } }
    if ($di -ge 0) {
        $de=$di+1
        while ($de -lt $final.Count -and ($final[$de] -notmatch '^\S' -or $final[$de] -match '^\s*#')) { $de++ }
        $li=-1
        for ($i=$di+1;$i -lt $de;$i++) { if ($final[$i] -match '^\s+listen\s*:') { $li=$i; break } }
        if ($li -ge 0) { $final[$li]='  listen: 127.0.0.1:17953' }
        else {
            $dl=New-Object 'System.Collections.Generic.List[string]'
            foreach ($line in $final) { $dl.Add([string]$line) }
            $dl.Insert($di+1,'  listen: 127.0.0.1:17953')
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
                        $candidates=@($groupInfo.all | Where-Object { $_ -and $_ -notmatch '^(?i)(DIRECT|REJECT|REJECT-DROP|PASS)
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
    Write-Host '正在启动独立 Mihomo（SOCKS5 127.0.0.1:17905）...' -ForegroundColor Cyan
    for ($n=0;$n -lt 25;$n++) {
        if ($null -eq $script:MihomoProcess -or $script:MihomoProcess.HasExited) { break }
        if (Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 2500) {
            Write-Host '独立代理已就绪，且已实测连接 qtc.f2pool.com:4500。' -ForegroundColor Green
            return 'socks5://127.0.0.1:17905'
        }
        Start-Sleep -Seconds 1
    }
    $diag=''
    foreach ($p in @($out,$err)) { if (Test-Path $p) { $diag += [Environment]::NewLine+((Get-Content -LiteralPath $p -Tail 25 -ErrorAction SilentlyContinue) -join [Environment]::NewLine) } }
    Stop-IndependentMihomo
    Stop-WithMessage ('独立 Mihomo 无法建立 QTC 隧道，请检查节点和 TCP 4500。'+$diag)
}
'''

README = """QTC Miner v2.3.2 - 独立代理 + 鱼池 TCP 自动故障切换版

这是一个直接双击启动的 Windows x64 QTC 挖矿包，面向 RTX 4070 Ti。

使用方法：
1. 解压整个 ZIP 到一个固定文件夹。
2. 确保电脑上 Clash Verge / Clash Verge Rev 已安装，并且至少有两个可用代理节点。首次启动时程序会自动复制本机 Clash Verge 运行配置。
3. 首次启动时确保 Clash Verge 已有可用节点并已生成运行配置；双击 START_QTC_MINING.bat。之后会复用本包保存的独立配置，无需再启动 Clash Verge。无需输入钱包密码、私钥、助记词或 YES。
4. 程序自动检查配置和代理隧道，通过后直接启动 ForgeMiner。

代理：
- 内置官方 Mihomo v1.19.34。
- 矿工固定使用 SOCKS5 127.0.0.1:17905。
- 不依赖 Clash Verge 的本地监听端口，不修改系统代理，不启用 TUN。
- QTC 使用独立可控代理选择组；挖矿运行期间由后台监测器每 20 秒经 SOCKS5 实测 qtc.f2pool.com:4500。
- 连续 3 次鱼池 TCP 检测失败后，监测器通过 Mihomo 本机控制 API 逐个切换节点，并在每次切换后重新实测鱼池连接；成功后保持该节点。
- 启动前仍会先实测鱼池 TCP 4500；运行期间的监测日志写入 logs\\f2pool-watchdog.log。
- 节点切换不保证现有 Stratum TCP 会话无缝迁移；矿工可能需要重新连接。
- 挖矿启动后可随意切换 Clash Verge 全局/规则模式或退出 Clash Verge；独立 Mihomo 不受影响。
- 更换订阅/节点后，删除本包 proxy\\profile\\config.yaml 后再启动，即从 Clash Verge 重新导入；如果 Clash Verge 未运行则保留原独立配置。
- 如果首次自动检测不到 Clash Verge 配置，把完整运行配置复制为 proxy\\config.yaml。配置含订阅令牌和节点凭据，严禁上传或分享。

钱包与鱼池：
- 本程序不创建钱包、不解锁钱包、不导入/导出私钥或助记词，也不修改 wallet 目录。
- 只读取 wallet\\wallet-address.txt 中的公开 QTC 地址，用于显示核对。
- 矿工登录字段使用 f2pool-account.txt 中的鱼池账户名（默认 douglaszaratul）加矿机名 rig4070ti。
- 请确保已在 F2Pool 网页的 QTC Payout Settings 中绑定正确收款地址。矿工不会使用私钥。
- 矿池：qtc.f2pool.com:4500；PPLNS。鱼池费 1%，ForgeMiner 开发者费 1%，名义合计约 2%。

停止挖矿：在启动窗口按 Ctrl+C。程序会关闭本次启动的 Mihomo，并尝试恢复 GPU 原功耗上限。

重要：不要把私钥、助记词、钱包密码或代理订阅配置放进 ZIP、GitHub 或发给任何人。保留你已经单独备份的私钥。程序不联网上传这些资料。

Mihomo v1.19.34 官方来源：https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34
Mihomo ZIP SHA-256：f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488
Mihomo EXE SHA-256：3252ed9449c0e904fd07452b18366b90da77e14a5696e567de11d7839d6cf4b6
GNU GPL v3.0 license 随包附带。
"""
PROXY_README = """独立代理配置说明（Mihomo）

本包自带 Mihomo v1.19.34，不再调用 Clash Verge 本地代理端口。
启动时优先读取本目录 config.yaml；否则自动寻找：
%APPDATA%\\io.github.clash-verge-rev.clash-verge-rev\\clash-verge.yaml
旧版路径：%APPDATA%\\clash-verge\\clash-verge.yaml

自动导入会复制运行配置和必要的 profiles / rule-providers 等依赖到 profile 子目录，不修改原配置。
自动检测失败时，将当前完整运行配置 clash-verge.yaml 复制到本目录并命名为 config.yaml；若配置引用相对路径文件，也复制对应依赖目录。

配置可能含订阅令牌、节点地址、UUID、密码，只保存在本机，不要上传 GitHub 或发给任何人。
独立核心固定监听 127.0.0.1:17905，仅本机访问；不启用 TUN，不修改系统代理。
挖矿期间切换/退出 Clash Verge 不影响独立核心。更新订阅或更换节点后，停止并重新启动挖矿以重新导入。
QTC 连接会强制走 MATCH 规则所指向的代理组；该组会转换为可由本机控制 API 操作的 select 组。运行时 watchdog 直接测试鱼池 TCP 4500，连续 3 次失败后逐一切换节点并复测。控制 API 只绑定 127.0.0.1:17906，并启用本机随机令牌。
"""

def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--original",required=True); ap.add_argument("--mihomo",required=True); ap.add_argument("--out",required=True)
    a=ap.parse_args()
    orig=Path(a.original); mz=Path(a.mihomo); out=Path(a.out)
    if sha(orig)!=ORIG_SHA: raise SystemExit("Original ZIP hash mismatch")
    if sha(mz)!=M_ZIP_SHA: raise SystemExit("Mihomo ZIP hash mismatch")
    work=Path("qtc-package-work")
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(orig) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad original member: "+bad)
        z.extractall(work)
    with zipfile.ZipFile(mz) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad Mihomo member: "+bad)
        z.extractall("mihomo-release")
    md=work/"software"/"mihomo"; md.mkdir(parents=True,exist_ok=True)
    shutil.copy2(Path("mihomo-release")/"mihomo-windows-amd64.exe",md/"mihomo.exe")
    if sha(md/"mihomo.exe")!=M_EXE_SHA: raise SystemExit("Mihomo EXE hash mismatch")
    shutil.copy2("/usr/share/common-licenses/GPL-3",md/"LICENSE-GPL-3.0.txt")
    (md/".binary-sha256").write_text(M_EXE_SHA+"  mihomo.exe\n",encoding="ascii")
    (md/"UPSTREAM.txt").write_text("Mihomo v1.19.34 Windows amd64\nUpstream: https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34\nArchive SHA-256: "+M_ZIP_SHA+"\nEXE SHA-256: "+M_EXE_SHA+"\nLicense: GNU GPL v3.0\n",encoding="utf-8")
    # Historical miner logs are not needed in a clean one-click release.
    shutil.rmtree(work/"logs",ignore_errors=True)
    # Remove the unused Quantus CLI/wallet-management binaries: this miner needs only
    # the public payout address and the F2Pool account login, never a private key.
    shutil.rmtree(work/"software"/"quantus-cli",ignore_errors=True)
    for obsolete in (work/"software").glob("quantus-cli*.zip"):
        obsolete.unlink(missing_ok=True)
    ps=work/"Start-QTC-Mining.ps1"
    s=ps.read_text(encoding="utf-8-sig").replace("\r\n","\n")
    s=s.replace("$CliDir = Join-Path $SoftwareDir 'quantus-cli'\n","")
    s=s.replace("$WalletName = 'qtc4070ti'\n","")
    s=s.replace("$MnemonicFile = Join-Path $WalletDir 'QTC_RECOVERY_PHRASE_PRIVATE.txt'\n","")
    s=s.replace("$CliZipName = 'quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliZip = Join-Path $SoftwareDir $CliZipName\n","")
    s=s.replace("$CliUrl = 'https://github.com/Quantus-Network/quantus-cli/releases/download/v2.3.0/quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliSha256 = '88a795f1e1c3598e2eedff1397901079e52f39952b82ad5436df545495163336'\n","")
    s=s.replace("$SoftwareDir, $MinerDir, $CliDir, $WalletDir, $LogDir","$SoftwareDir, $MinerDir, $WalletDir, $LogDir")
    s=s.replace("# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - Clash Verge proxy\n# Downloads official release assets, validates SHA-256, reuses the existing local wallet,\n# exports the recovery mnemonic only if missing, then launches ForgeMiner on f2pool.",
      "# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - isolated Mihomo proxy\n# Uses a private Mihomo process and a dedicated loopback SOCKS5 port; never changes system proxy/TUN.\n# Reuses the local wallet and launches ForgeMiner on f2pool.")
    s=s.replace("$LogDir = Join-Path $Root 'logs'\n$WalletName = 'qtc4070ti'",
      "$LogDir = Join-Path $Root 'logs'\n$ProxyDir = Join-Path $Root 'proxy'\n$ProxyProfileDir = Join-Path $ProxyDir 'profile'\n$ProxyConfig = Join-Path $ProxyProfileDir 'config.yaml'\n$MihomoExe = Join-Path $SoftwareDir 'mihomo\\mihomo.exe'\n$MihomoPort = 17905\n$QtcControllerPort = 17906\n$QtcControllerSecret = 'qtc-local-watchdog-7f9c2e41a8b64d30b5e16c93'\n$script:QtcProxyGroup = $null\n$script:MihomoProcess = $null\n$WalletName = 'qtc4070ti'")
    s=s.replace("# v9 automatically detects the local Clash SOCKS5/HTTP proxy; no port file is required.",
      "# Independent Mihomo configuration is isolated under the package's proxy directory.")
    i=s.index("function Get-ClashProxyUri {"); j=s.index("\nfunction Strip-Ansi",i)
    s=s[:i]+F+s[j:]
    # Strip unused wallet-creation, unlock, ACL, and mnemonic-export helpers.
    helper_start=s.index("function Strip-Ansi([string]$Text) {")
    helper_end=s.index("\nfunction Try-ReadAddressCache",helper_start)
    s=s[:helper_start]+s[helper_end:]
    s=s.replace("Write-Host '网络：Clash Verge 本地 SOCKS5 代理；无需开启全局 TUN 或 Windows 系统代理。'",
      "Write-Host '网络：内置独立 Mihomo；固定 SOCKS5 127.0.0.1:17905；不依赖 Clash Verge 模式，不修改系统代理或 TUN。'")
    s=s.replace("Write-Host '正在检查 Clash Verge 本地代理（不需要全局 TUN）...' -ForegroundColor Cyan\n    $clashProxyUri = Get-ClashProxyUri\n\n    Write-Header '第 3/3 步：经 Clash Verge 代理连接鱼池 QTC Stratum 入口'",
      "Write-Host '正在启动独立 Mihomo 代理（与 Clash Verge 完全分离）...' -ForegroundColor Cyan\n    $clashProxyUri = Start-IndependentMihomo\n\n    Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("Write-Host ('Clash Verge 代理：' + $clashProxyUri)","Write-Host ('独立代理：' + $clashProxyUri)")
    s=s.replace("        Pop-Location\n        if ($powerLimitChanged","        Pop-Location\n        Stop-IndependentMihomo\n        if ($powerLimitChanged")
    s=s.replace("catch {\n    Write-Host ''\n    Write-Host ('脚本停止：'","catch {\n    Stop-IndependentMihomo\n    Write-Host ''\n    Write-Host ('脚本停止：'")

    # Streamlined one-click mode: no wallet unlock/export, no wallet ACL changes,
    # no account-name prompt, and no interactive payout confirmation.
    s=s.replace("    Repair-CurrentUserWalletAccess\n","")
    s=s.replace("    Ensure-VerifiedDownload $CliUrl $CliZip $CliSha256 'Quantus CLI Windows'\n","")
    start=s.index("    $quantusExe = Get-ChildItem -LiteralPath $CliDir")
    end=s.index("\n    Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'",start)
    s=s[:start]+"    Write-Host 'ForgeMiner 已准备就绪；本版本直接使用现有公开收款地址，不解锁或改动钱包。' -ForegroundColor Green\n"+s[end:]
    start=s.index("    # The encrypted Quantus wallet is authoritative.")
    end=s.index("\n    $workerName = 'rig4070ti'",start)
    s=s[:start]+"""    $address = Try-ReadAddressCache
    if (-not $address) {
        Stop-WithMessage '缺少有效的 wallet\\\\wallet-address.txt。请将你已经保存的 QTC 收款地址写入该文件（一行 qz 地址）；本程序不会创建钱包、读取私钥或要求钱包密码。'
    }
    Write-Host ('使用现有 QTC 收款地址：' + $address) -ForegroundColor Green
    $f2poolAccount = Get-F2PoolAccountName
""" + s[end:]
    start=s.index("    Write-Host ''\n    Write-Host '请确认已登录鱼池网页")
    end=s.index("\n    Write-Host ''\n    Write-Host '正在启动独立 Mihomo",start)
    s=s[:start]+"""    Write-Host ''
    Write-Host '鱼池收款地址应已在 F2Pool QTC Payout Settings 中绑定；本次启动不再要求交互确认。' -ForegroundColor DarkGray
""" + s[end:]
    # Replace account reader to fail safely rather than pause for input.
    a=s.index("function Get-F2PoolAccountName {")
    b=s.index("\nfunction Test-TcpListener",a)
    replacement = "\n".join([
        "function Get-F2PoolAccountName {",
        "    if (-not (Test-Path -LiteralPath $F2PoolAccountFile -PathType Leaf)) {",
        "        Stop-WithMessage '缺少 f2pool-account.txt。请在文件中写入你的鱼池账户名。'",
        "    }",
        "    try { $account = (Get-Content -LiteralPath $F2PoolAccountFile -Raw -ErrorAction Stop).Trim() }",
        "    catch { Stop-WithMessage ('无法读取 f2pool-account.txt：' + $_.Exception.Message) }",
        "    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {",
        "        Stop-WithMessage 'f2pool-account.txt 中的鱼池账户名格式无效。'",
        "    }",
        "    return $account",
        "}",
        ""
    ])
    s=s[:a]+replacement+s[b:]
    s=s.replace("Write-Host '本地钱包与恢复短语只保存在本机，不会写进更新包。'","Write-Host '不读取、不解锁、不导出或修改私钥/助记词；仅读取公开收款地址缓存。'")
    s=s.replace("Write-Header '第 1/3 步：下载并校验官方软件'","Write-Header '第 1/2 步：准备矿工程序'")
    s=s.replace("Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'","Write-Header '第 2/2 步：读取现有收款地址和鱼池账户'")
    s=s.replace("Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'","Write-Header '启动：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("    $address = Try-ReadAddressCache\n    if (-not $address) {","    $address = Try-ReadAddressCache\n    if (-not $address) {")

    s=s.replace("    $savedErrorActionPreference = $ErrorActionPreference\n    try {\n        # Windows PowerShell 5.1 treats native EXE stderr as ErrorRecords.",
      "    $savedErrorActionPreference = $ErrorActionPreference\n    $watchdogJob = $null\n    try {\n        $watchdogLog = Join-Path $LogDir 'f2pool-watchdog.log'\n        $watchdogJob = Start-F2PoolWatchdog -LogPath $watchdogLog\n        Write-Host '鱼池 TCP 自动监测已启动：每 20 秒检测，连续 3 次失败后自动轮换节点。' -ForegroundColor Green\n        Write-Host ('监测日志：' + $watchdogLog) -ForegroundColor DarkGray\n        # Windows PowerShell 5.1 treats native EXE stderr as ErrorRecords.");
    s=s.replace("        Pop-Location\n        Stop-IndependentMihomo\n        if ($powerLimitChanged",
      "        Pop-Location\n        if ($null -ne $watchdogJob) {\n            Stop-Job -Job $watchdogJob -ErrorAction SilentlyContinue\n            Remove-Job -Job $watchdogJob -Force -ErrorAction SilentlyContinue\n            $watchdogJob = $null\n        }\n        Stop-IndependentMihomo\n        if ($powerLimitChanged");

    if "Get-ClashProxyUri" in s or "$clashProxyUri = Start-IndependentMihomo" not in s: raise SystemExit("PS1 patch failed")
    ps.write_bytes(b"\xef\xbb\xbf"+s.replace("\n","\r\n").encode("utf-8"))
    bat=work/"START_QTC_MINING.bat"
    bt=bat.read_text(encoding="utf-8-sig").replace("title Quantus QTC - f2pool - RTX 4070 Ti","title Quantus QTC - Independent Mihomo - RTX 4070 Ti")
    bat.write_text(bt.replace("\r\n","\n").replace("\n","\r\n"),encoding="utf-8")
    (work/"README_FIRST.txt").write_text(README,encoding="utf-8")
    pr=work/"proxy"; pr.mkdir(exist_ok=True); (pr/"README_PROXY.txt").write_text(PROXY_README,encoding="utf-8")
    mf=["START_QTC_MINING.bat","Start-QTC-Mining.ps1","README_FIRST.txt","f2pool-account.txt","software/mihomo/mihomo.exe","software/mihomo/UPSTREAM.txt","software/mihomo/.binary-sha256","software/mihomo/LICENSE-GPL-3.0.txt"]
    (work/"SHA256SUMS.txt").write_text("\n".join(sha(work/x)+"  "+x for x in mf)+"\n",encoding="ascii")
    if out.exists(): out.unlink()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in sorted(work.rglob("*")):
            if f.is_file(): z.write(f,f.relative_to(work).as_posix())
    with zipfile.ZipFile(out) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad output member: "+bad)
    print("Built",out,"bytes",out.stat().st_size,"SHA256",sha(out))
if __name__=="__main__": main()
, ': select') }
    else {
        $lines = @($lines[0..$groupStart]) + @('    type: url-test') + @($lines[($groupStart+1)..($lines.Count-1)])
        $groupEnd++
        $typeIndex=$groupStart+1
    }
    $settings = @(
        @{ key='url'; value='https://www.gstatic.com/generate_204' },
        @{ key='interval'; value='30' },
        @{ key='tolerance'; value='150' },
        @{ key='lazy'; value='false' }
    )
    $insertAt=$typeIndex+1
    foreach ($setting in $settings) {
        $found=-1
        for ($i=$groupStart+1; $i -lt $groupEnd; $i++) {
            if ($lines[$i] -match ('^\s*'+[regex]::Escape($setting.key)+'\s*:')) { $found=$i; break }
        }
        $line='    '+$setting.key+': '+$setting.value
        if ($found -ge 0) { $lines[$found]=$line }
        else {
            $list=New-Object 'System.Collections.Generic.List[string]'
            foreach ($item in $lines) { $list.Add([string]$item) }
            $list.Insert($insertAt,$line)
            $lines=$list.ToArray()
            $insertAt++
            $groupEnd++
        }
    }
    Write-Host ('QTC 独立代理组已启用自动健康测速与故障切换：'+$group+'（30 秒检查，容差 150ms）') -ForegroundColor Green
    $list=New-Object 'System.Collections.Generic.List[string]'
    foreach ($line in $lines) { $list.Add([string]$line) }
    $list.Insert($ri+1,'  - "DOMAIN,qtc.f2pool.com,'+$safe+'"')
    $final=@('mixed-port: 17905','allow-lan: false','bind-address: 127.0.0.1','mode: rule','log-level: warning','tcp-concurrent: true') + @($list.ToArray())
    $di=-1
    for ($i=0;$i -lt $final.Count;$i++) { if ($final[$i] -match '^dns\s*:') { $di=$i; break } }
    if ($di -ge 0) {
        $de=$di+1
        while ($de -lt $final.Count -and ($final[$de] -notmatch '^\S' -or $final[$de] -match '^\s*#')) { $de++ }
        $li=-1
        for ($i=$di+1;$i -lt $de;$i++) { if ($final[$i] -match '^\s+listen\s*:') { $li=$i; break } }
        if ($li -ge 0) { $final[$li]='  listen: 127.0.0.1:17953' }
        else {
            $dl=New-Object 'System.Collections.Generic.List[string]'
            foreach ($line in $final) { $dl.Add([string]$line) }
            $dl.Insert($di+1,'  listen: 127.0.0.1:17953')
            $final=$dl.ToArray()
        }
    }
    Set-Content -LiteralPath $ProxyConfig -Value $final -Encoding UTF8
    Write-Host ('QTC 已强制路由到代理组：'+$group) -ForegroundColor Green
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
    Write-Host '正在启动独立 Mihomo（SOCKS5 127.0.0.1:17905）...' -ForegroundColor Cyan
    for ($n=0;$n -lt 25;$n++) {
        if ($null -eq $script:MihomoProcess -or $script:MihomoProcess.HasExited) { break }
        if (Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 2500) {
            Write-Host '独立代理已就绪，且已实测连接 qtc.f2pool.com:4500。' -ForegroundColor Green
            return 'socks5://127.0.0.1:17905'
        }
        Start-Sleep -Seconds 1
    }
    $diag=''
    foreach ($p in @($out,$err)) { if (Test-Path $p) { $diag += [Environment]::NewLine+((Get-Content -LiteralPath $p -Tail 25 -ErrorAction SilentlyContinue) -join [Environment]::NewLine) } }
    Stop-IndependentMihomo
    Stop-WithMessage ('独立 Mihomo 无法建立 QTC 隧道，请检查节点和 TCP 4500。'+$diag)
}
'''

README = """QTC Miner v2.3.0 - 一键启动独立代理与自动故障切换版

这是一个直接双击启动的 Windows x64 QTC 挖矿包，面向 RTX 4070 Ti。

使用方法：
1. 解压整个 ZIP 到一个固定文件夹。
2. 确保电脑上 Clash Verge / Clash Verge Rev 已安装，并且至少有两个可用代理节点。首次启动时程序会自动复制本机 Clash Verge 运行配置。
3. 首次启动时确保 Clash Verge 已有可用节点并已生成运行配置；双击 START_QTC_MINING.bat。之后会复用本包保存的独立配置，无需再启动 Clash Verge。无需输入钱包密码、私钥、助记词或 YES。
4. 程序自动检查配置和代理隧道，通过后直接启动 ForgeMiner。

代理：
- 内置官方 Mihomo v1.19.34。
- 矿工固定使用 SOCKS5 127.0.0.1:17905。
- 不依赖 Clash Verge 的本地监听端口，不修改系统代理，不启用 TUN。
- QTC 使用独立 url-test 自动测速组：每 30 秒检查节点，容差 150ms；节点不可用或明显变慢时自动切换到健康节点。
- 自动测速地址为 https://www.gstatic.com/generate_204；矿池 TCP 4500 仍在启动前单独验证。
- 挖矿启动后可随意切换 Clash Verge 全局/规则模式或退出 Clash Verge；独立 Mihomo 不受影响。
- 更换订阅/节点后，删除本包 proxy\\profile\\config.yaml 后再启动，即从 Clash Verge 重新导入；如果 Clash Verge 未运行则保留原独立配置。
- 如果首次自动检测不到 Clash Verge 配置，把完整运行配置复制为 proxy\\config.yaml。配置含订阅令牌和节点凭据，严禁上传或分享。

钱包与鱼池：
- 本程序不创建钱包、不解锁钱包、不导入/导出私钥或助记词，也不修改 wallet 目录。
- 只读取 wallet\\wallet-address.txt 中的公开 QTC 地址，用于显示核对。
- 矿工登录字段使用 f2pool-account.txt 中的鱼池账户名（默认 douglaszaratul）加矿机名 rig4070ti。
- 请确保已在 F2Pool 网页的 QTC Payout Settings 中绑定正确收款地址。矿工不会使用私钥。
- 矿池：qtc.f2pool.com:4500；PPLNS。鱼池费 1%，ForgeMiner 开发者费 1%，名义合计约 2%。

停止挖矿：在启动窗口按 Ctrl+C。程序会关闭本次启动的 Mihomo，并尝试恢复 GPU 原功耗上限。

重要：不要把私钥、助记词、钱包密码或代理订阅配置放进 ZIP、GitHub 或发给任何人。保留你已经单独备份的私钥。程序不联网上传这些资料。

Mihomo v1.19.34 官方来源：https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34
Mihomo ZIP SHA-256：f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488
Mihomo EXE SHA-256：3252ed9449c0e904fd07452b18366b90da77e14a5696e567de11d7839d6cf4b6
GNU GPL v3.0 license 随包附带。
"""
PROXY_README = """独立代理配置说明（Mihomo）

本包自带 Mihomo v1.19.34，不再调用 Clash Verge 本地代理端口。
启动时优先读取本目录 config.yaml；否则自动寻找：
%APPDATA%\\io.github.clash-verge-rev.clash-verge-rev\\clash-verge.yaml
旧版路径：%APPDATA%\\clash-verge\\clash-verge.yaml

自动导入会复制运行配置和必要的 profiles / rule-providers 等依赖到 profile 子目录，不修改原配置。
自动检测失败时，将当前完整运行配置 clash-verge.yaml 复制到本目录并命名为 config.yaml；若配置引用相对路径文件，也复制对应依赖目录。

配置可能含订阅令牌、节点地址、UUID、密码，只保存在本机，不要上传 GitHub 或发给任何人。
独立核心固定监听 127.0.0.1:17905，仅本机访问；不启用 TUN，不修改系统代理。
挖矿期间切换/退出 Clash Verge 不影响独立核心。更新订阅或更换节点后，停止并重新启动挖矿以重新导入。
QTC 连接会强制走 MATCH 规则所指向的代理组；若该组为 DIRECT / REJECT，程序会拒绝启动。
"""

def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--original",required=True); ap.add_argument("--mihomo",required=True); ap.add_argument("--out",required=True)
    a=ap.parse_args()
    orig=Path(a.original); mz=Path(a.mihomo); out=Path(a.out)
    if sha(orig)!=ORIG_SHA: raise SystemExit("Original ZIP hash mismatch")
    if sha(mz)!=M_ZIP_SHA: raise SystemExit("Mihomo ZIP hash mismatch")
    work=Path("qtc-package-work")
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(orig) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad original member: "+bad)
        z.extractall(work)
    with zipfile.ZipFile(mz) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad Mihomo member: "+bad)
        z.extractall("mihomo-release")
    md=work/"software"/"mihomo"; md.mkdir(parents=True,exist_ok=True)
    shutil.copy2(Path("mihomo-release")/"mihomo-windows-amd64.exe",md/"mihomo.exe")
    if sha(md/"mihomo.exe")!=M_EXE_SHA: raise SystemExit("Mihomo EXE hash mismatch")
    shutil.copy2("/usr/share/common-licenses/GPL-3",md/"LICENSE-GPL-3.0.txt")
    (md/".binary-sha256").write_text(M_EXE_SHA+"  mihomo.exe\n",encoding="ascii")
    (md/"UPSTREAM.txt").write_text("Mihomo v1.19.34 Windows amd64\nUpstream: https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34\nArchive SHA-256: "+M_ZIP_SHA+"\nEXE SHA-256: "+M_EXE_SHA+"\nLicense: GNU GPL v3.0\n",encoding="utf-8")
    # Historical miner logs are not needed in a clean one-click release.
    shutil.rmtree(work/"logs",ignore_errors=True)
    # Remove the unused Quantus CLI/wallet-management binaries: this miner needs only
    # the public payout address and the F2Pool account login, never a private key.
    shutil.rmtree(work/"software"/"quantus-cli",ignore_errors=True)
    for obsolete in (work/"software").glob("quantus-cli*.zip"):
        obsolete.unlink(missing_ok=True)
    ps=work/"Start-QTC-Mining.ps1"
    s=ps.read_text(encoding="utf-8-sig").replace("\r\n","\n")
    s=s.replace("$CliDir = Join-Path $SoftwareDir 'quantus-cli'\n","")
    s=s.replace("$WalletName = 'qtc4070ti'\n","")
    s=s.replace("$MnemonicFile = Join-Path $WalletDir 'QTC_RECOVERY_PHRASE_PRIVATE.txt'\n","")
    s=s.replace("$CliZipName = 'quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliZip = Join-Path $SoftwareDir $CliZipName\n","")
    s=s.replace("$CliUrl = 'https://github.com/Quantus-Network/quantus-cli/releases/download/v2.3.0/quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliSha256 = '88a795f1e1c3598e2eedff1397901079e52f39952b82ad5436df545495163336'\n","")
    s=s.replace("$SoftwareDir, $MinerDir, $CliDir, $WalletDir, $LogDir","$SoftwareDir, $MinerDir, $WalletDir, $LogDir")
    s=s.replace("# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - Clash Verge proxy\n# Downloads official release assets, validates SHA-256, reuses the existing local wallet,\n# exports the recovery mnemonic only if missing, then launches ForgeMiner on f2pool.",
      "# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - isolated Mihomo proxy\n# Uses a private Mihomo process and a dedicated loopback SOCKS5 port; never changes system proxy/TUN.\n# Reuses the local wallet and launches ForgeMiner on f2pool.")
    s=s.replace("$LogDir = Join-Path $Root 'logs'\n$WalletName = 'qtc4070ti'",
      "$LogDir = Join-Path $Root 'logs'\n$ProxyDir = Join-Path $Root 'proxy'\n$ProxyProfileDir = Join-Path $ProxyDir 'profile'\n$ProxyConfig = Join-Path $ProxyProfileDir 'config.yaml'\n$MihomoExe = Join-Path $SoftwareDir 'mihomo\\mihomo.exe'\n$MihomoPort = 17905\n$script:MihomoProcess = $null\n$WalletName = 'qtc4070ti'")
    s=s.replace("# v9 automatically detects the local Clash SOCKS5/HTTP proxy; no port file is required.",
      "# Independent Mihomo configuration is isolated under the package's proxy directory.")
    i=s.index("function Get-ClashProxyUri {"); j=s.index("\nfunction Strip-Ansi",i)
    s=s[:i]+F+s[j:]
    # Strip unused wallet-creation, unlock, ACL, and mnemonic-export helpers.
    helper_start=s.index("function Strip-Ansi([string]$Text) {")
    helper_end=s.index("\nfunction Try-ReadAddressCache",helper_start)
    s=s[:helper_start]+s[helper_end:]
    s=s.replace("Write-Host '网络：Clash Verge 本地 SOCKS5 代理；无需开启全局 TUN 或 Windows 系统代理。'",
      "Write-Host '网络：内置独立 Mihomo；固定 SOCKS5 127.0.0.1:17905；不依赖 Clash Verge 模式，不修改系统代理或 TUN。'")
    s=s.replace("Write-Host '正在检查 Clash Verge 本地代理（不需要全局 TUN）...' -ForegroundColor Cyan\n    $clashProxyUri = Get-ClashProxyUri\n\n    Write-Header '第 3/3 步：经 Clash Verge 代理连接鱼池 QTC Stratum 入口'",
      "Write-Host '正在启动独立 Mihomo 代理（与 Clash Verge 完全分离）...' -ForegroundColor Cyan\n    $clashProxyUri = Start-IndependentMihomo\n\n    Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("Write-Host ('Clash Verge 代理：' + $clashProxyUri)","Write-Host ('独立代理：' + $clashProxyUri)")
    s=s.replace("        Pop-Location\n        if ($powerLimitChanged","        Pop-Location\n        Stop-IndependentMihomo\n        if ($powerLimitChanged")
    s=s.replace("catch {\n    Write-Host ''\n    Write-Host ('脚本停止：'","catch {\n    Stop-IndependentMihomo\n    Write-Host ''\n    Write-Host ('脚本停止：'")

    # Streamlined one-click mode: no wallet unlock/export, no wallet ACL changes,
    # no account-name prompt, and no interactive payout confirmation.
    s=s.replace("    Repair-CurrentUserWalletAccess\n","")
    s=s.replace("    Ensure-VerifiedDownload $CliUrl $CliZip $CliSha256 'Quantus CLI Windows'\n","")
    start=s.index("    $quantusExe = Get-ChildItem -LiteralPath $CliDir")
    end=s.index("\n    Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'",start)
    s=s[:start]+"    Write-Host 'ForgeMiner 已准备就绪；本版本直接使用现有公开收款地址，不解锁或改动钱包。' -ForegroundColor Green\n"+s[end:]
    start=s.index("    # The encrypted Quantus wallet is authoritative.")
    end=s.index("\n    $workerName = 'rig4070ti'",start)
    s=s[:start]+"""    $address = Try-ReadAddressCache
    if (-not $address) {
        Stop-WithMessage '缺少有效的 wallet\\\\wallet-address.txt。请将你已经保存的 QTC 收款地址写入该文件（一行 qz 地址）；本程序不会创建钱包、读取私钥或要求钱包密码。'
    }
    Write-Host ('使用现有 QTC 收款地址：' + $address) -ForegroundColor Green
    $f2poolAccount = Get-F2PoolAccountName
""" + s[end:]
    start=s.index("    Write-Host ''\n    Write-Host '请确认已登录鱼池网页")
    end=s.index("\n    Write-Host ''\n    Write-Host '正在启动独立 Mihomo",start)
    s=s[:start]+"""    Write-Host ''
    Write-Host '鱼池收款地址应已在 F2Pool QTC Payout Settings 中绑定；本次启动不再要求交互确认。' -ForegroundColor DarkGray
""" + s[end:]
    # Replace account reader to fail safely rather than pause for input.
    a=s.index("function Get-F2PoolAccountName {")
    b=s.index("\nfunction Test-TcpListener",a)
    replacement = "\n".join([
        "function Get-F2PoolAccountName {",
        "    if (-not (Test-Path -LiteralPath $F2PoolAccountFile -PathType Leaf)) {",
        "        Stop-WithMessage '缺少 f2pool-account.txt。请在文件中写入你的鱼池账户名。'",
        "    }",
        "    try { $account = (Get-Content -LiteralPath $F2PoolAccountFile -Raw -ErrorAction Stop).Trim() }",
        "    catch { Stop-WithMessage ('无法读取 f2pool-account.txt：' + $_.Exception.Message) }",
        "    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {",
        "        Stop-WithMessage 'f2pool-account.txt 中的鱼池账户名格式无效。'",
        "    }",
        "    return $account",
        "}",
        ""
    ])
    s=s[:a]+replacement+s[b:]
    s=s.replace("Write-Host '本地钱包与恢复短语只保存在本机，不会写进更新包。'","Write-Host '不读取、不解锁、不导出或修改私钥/助记词；仅读取公开收款地址缓存。'")
    s=s.replace("Write-Header '第 1/3 步：下载并校验官方软件'","Write-Header '第 1/2 步：准备矿工程序'")
    s=s.replace("Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'","Write-Header '第 2/2 步：读取现有收款地址和鱼池账户'")
    s=s.replace("Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'","Write-Header '启动：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("    $address = Try-ReadAddressCache\n    if (-not $address) {","    $address = Try-ReadAddressCache\n    if (-not $address) {")

    if "Get-ClashProxyUri" in s or "$clashProxyUri = Start-IndependentMihomo" not in s: raise SystemExit("PS1 patch failed")
    ps.write_bytes(b"\xef\xbb\xbf"+s.replace("\n","\r\n").encode("utf-8"))
    bat=work/"START_QTC_MINING.bat"
    bt=bat.read_text(encoding="utf-8-sig").replace("title Quantus QTC - f2pool - RTX 4070 Ti","title Quantus QTC - Independent Mihomo - RTX 4070 Ti")
    bat.write_text(bt.replace("\r\n","\n").replace("\n","\r\n"),encoding="utf-8")
    (work/"README_FIRST.txt").write_text(README,encoding="utf-8")
    pr=work/"proxy"; pr.mkdir(exist_ok=True); (pr/"README_PROXY.txt").write_text(PROXY_README,encoding="utf-8")
    mf=["START_QTC_MINING.bat","Start-QTC-Mining.ps1","README_FIRST.txt","f2pool-account.txt","software/mihomo/mihomo.exe","software/mihomo/UPSTREAM.txt","software/mihomo/.binary-sha256","software/mihomo/LICENSE-GPL-3.0.txt"]
    (work/"SHA256SUMS.txt").write_text("\n".join(sha(work/x)+"  "+x for x in mf)+"\n",encoding="ascii")
    if out.exists(): out.unlink()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in sorted(work.rglob("*")):
            if f.is_file(): z.write(f,f.relative_to(work).as_posix())
    with zipfile.ZipFile(out) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad output member: "+bad)
    print("Built",out,"bytes",out.stat().st_size,"SHA256",sha(out))
if __name__=="__main__": main()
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
    Write-Host '正在启动独立 Mihomo（SOCKS5 127.0.0.1:17905）...' -ForegroundColor Cyan
    for ($n=0;$n -lt 25;$n++) {
        if ($null -eq $script:MihomoProcess -or $script:MihomoProcess.HasExited) { break }
        if (Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 2500) {
            Write-Host '独立代理已就绪，且已实测连接 qtc.f2pool.com:4500。' -ForegroundColor Green
            return 'socks5://127.0.0.1:17905'
        }
        Start-Sleep -Seconds 1
    }
    $diag=''
    foreach ($p in @($out,$err)) { if (Test-Path $p) { $diag += [Environment]::NewLine+((Get-Content -LiteralPath $p -Tail 25 -ErrorAction SilentlyContinue) -join [Environment]::NewLine) } }
    Stop-IndependentMihomo
    Stop-WithMessage ('独立 Mihomo 无法建立 QTC 隧道，请检查节点和 TCP 4500。'+$diag)
}
'''

README = """QTC Miner v2.3.0 - 一键启动独立代理与自动故障切换版

这是一个直接双击启动的 Windows x64 QTC 挖矿包，面向 RTX 4070 Ti。

使用方法：
1. 解压整个 ZIP 到一个固定文件夹。
2. 确保电脑上 Clash Verge / Clash Verge Rev 已安装，并且至少有两个可用代理节点。首次启动时程序会自动复制本机 Clash Verge 运行配置。
3. 首次启动时确保 Clash Verge 已有可用节点并已生成运行配置；双击 START_QTC_MINING.bat。之后会复用本包保存的独立配置，无需再启动 Clash Verge。无需输入钱包密码、私钥、助记词或 YES。
4. 程序自动检查配置和代理隧道，通过后直接启动 ForgeMiner。

代理：
- 内置官方 Mihomo v1.19.34。
- 矿工固定使用 SOCKS5 127.0.0.1:17905。
- 不依赖 Clash Verge 的本地监听端口，不修改系统代理，不启用 TUN。
- QTC 使用独立 url-test 自动测速组：每 30 秒检查节点，容差 150ms；节点不可用或明显变慢时自动切换到健康节点。
- 自动测速地址为 https://www.gstatic.com/generate_204；矿池 TCP 4500 仍在启动前单独验证。
- 挖矿启动后可随意切换 Clash Verge 全局/规则模式或退出 Clash Verge；独立 Mihomo 不受影响。
- 更换订阅/节点后，删除本包 proxy\\profile\\config.yaml 后再启动，即从 Clash Verge 重新导入；如果 Clash Verge 未运行则保留原独立配置。
- 如果首次自动检测不到 Clash Verge 配置，把完整运行配置复制为 proxy\\config.yaml。配置含订阅令牌和节点凭据，严禁上传或分享。

钱包与鱼池：
- 本程序不创建钱包、不解锁钱包、不导入/导出私钥或助记词，也不修改 wallet 目录。
- 只读取 wallet\\wallet-address.txt 中的公开 QTC 地址，用于显示核对。
- 矿工登录字段使用 f2pool-account.txt 中的鱼池账户名（默认 douglaszaratul）加矿机名 rig4070ti。
- 请确保已在 F2Pool 网页的 QTC Payout Settings 中绑定正确收款地址。矿工不会使用私钥。
- 矿池：qtc.f2pool.com:4500；PPLNS。鱼池费 1%，ForgeMiner 开发者费 1%，名义合计约 2%。

停止挖矿：在启动窗口按 Ctrl+C。程序会关闭本次启动的 Mihomo，并尝试恢复 GPU 原功耗上限。

重要：不要把私钥、助记词、钱包密码或代理订阅配置放进 ZIP、GitHub 或发给任何人。保留你已经单独备份的私钥。程序不联网上传这些资料。

Mihomo v1.19.34 官方来源：https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34
Mihomo ZIP SHA-256：f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488
Mihomo EXE SHA-256：3252ed9449c0e904fd07452b18366b90da77e14a5696e567de11d7839d6cf4b6
GNU GPL v3.0 license 随包附带。
"""
PROXY_README = """独立代理配置说明（Mihomo）

本包自带 Mihomo v1.19.34，不再调用 Clash Verge 本地代理端口。
启动时优先读取本目录 config.yaml；否则自动寻找：
%APPDATA%\\io.github.clash-verge-rev.clash-verge-rev\\clash-verge.yaml
旧版路径：%APPDATA%\\clash-verge\\clash-verge.yaml

自动导入会复制运行配置和必要的 profiles / rule-providers 等依赖到 profile 子目录，不修改原配置。
自动检测失败时，将当前完整运行配置 clash-verge.yaml 复制到本目录并命名为 config.yaml；若配置引用相对路径文件，也复制对应依赖目录。

配置可能含订阅令牌、节点地址、UUID、密码，只保存在本机，不要上传 GitHub 或发给任何人。
独立核心固定监听 127.0.0.1:17905，仅本机访问；不启用 TUN，不修改系统代理。
挖矿期间切换/退出 Clash Verge 不影响独立核心。更新订阅或更换节点后，停止并重新启动挖矿以重新导入。
QTC 连接会强制走 MATCH 规则所指向的代理组；若该组为 DIRECT / REJECT，程序会拒绝启动。
"""

def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--original",required=True); ap.add_argument("--mihomo",required=True); ap.add_argument("--out",required=True)
    a=ap.parse_args()
    orig=Path(a.original); mz=Path(a.mihomo); out=Path(a.out)
    if sha(orig)!=ORIG_SHA: raise SystemExit("Original ZIP hash mismatch")
    if sha(mz)!=M_ZIP_SHA: raise SystemExit("Mihomo ZIP hash mismatch")
    work=Path("qtc-package-work")
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(orig) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad original member: "+bad)
        z.extractall(work)
    with zipfile.ZipFile(mz) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad Mihomo member: "+bad)
        z.extractall("mihomo-release")
    md=work/"software"/"mihomo"; md.mkdir(parents=True,exist_ok=True)
    shutil.copy2(Path("mihomo-release")/"mihomo-windows-amd64.exe",md/"mihomo.exe")
    if sha(md/"mihomo.exe")!=M_EXE_SHA: raise SystemExit("Mihomo EXE hash mismatch")
    shutil.copy2("/usr/share/common-licenses/GPL-3",md/"LICENSE-GPL-3.0.txt")
    (md/".binary-sha256").write_text(M_EXE_SHA+"  mihomo.exe\n",encoding="ascii")
    (md/"UPSTREAM.txt").write_text("Mihomo v1.19.34 Windows amd64\nUpstream: https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34\nArchive SHA-256: "+M_ZIP_SHA+"\nEXE SHA-256: "+M_EXE_SHA+"\nLicense: GNU GPL v3.0\n",encoding="utf-8")
    # Historical miner logs are not needed in a clean one-click release.
    shutil.rmtree(work/"logs",ignore_errors=True)
    # Remove the unused Quantus CLI/wallet-management binaries: this miner needs only
    # the public payout address and the F2Pool account login, never a private key.
    shutil.rmtree(work/"software"/"quantus-cli",ignore_errors=True)
    for obsolete in (work/"software").glob("quantus-cli*.zip"):
        obsolete.unlink(missing_ok=True)
    ps=work/"Start-QTC-Mining.ps1"
    s=ps.read_text(encoding="utf-8-sig").replace("\r\n","\n")
    s=s.replace("$CliDir = Join-Path $SoftwareDir 'quantus-cli'\n","")
    s=s.replace("$WalletName = 'qtc4070ti'\n","")
    s=s.replace("$MnemonicFile = Join-Path $WalletDir 'QTC_RECOVERY_PHRASE_PRIVATE.txt'\n","")
    s=s.replace("$CliZipName = 'quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliZip = Join-Path $SoftwareDir $CliZipName\n","")
    s=s.replace("$CliUrl = 'https://github.com/Quantus-Network/quantus-cli/releases/download/v2.3.0/quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliSha256 = '88a795f1e1c3598e2eedff1397901079e52f39952b82ad5436df545495163336'\n","")
    s=s.replace("$SoftwareDir, $MinerDir, $CliDir, $WalletDir, $LogDir","$SoftwareDir, $MinerDir, $WalletDir, $LogDir")
    s=s.replace("# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - Clash Verge proxy\n# Downloads official release assets, validates SHA-256, reuses the existing local wallet,\n# exports the recovery mnemonic only if missing, then launches ForgeMiner on f2pool.",
      "# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - isolated Mihomo proxy\n# Uses a private Mihomo process and a dedicated loopback SOCKS5 port; never changes system proxy/TUN.\n# Reuses the local wallet and launches ForgeMiner on f2pool.")
    s=s.replace("$LogDir = Join-Path $Root 'logs'\n$WalletName = 'qtc4070ti'",
      "$LogDir = Join-Path $Root 'logs'\n$ProxyDir = Join-Path $Root 'proxy'\n$ProxyProfileDir = Join-Path $ProxyDir 'profile'\n$ProxyConfig = Join-Path $ProxyProfileDir 'config.yaml'\n$MihomoExe = Join-Path $SoftwareDir 'mihomo\\mihomo.exe'\n$MihomoPort = 17905\n$script:MihomoProcess = $null\n$WalletName = 'qtc4070ti'")
    s=s.replace("# v9 automatically detects the local Clash SOCKS5/HTTP proxy; no port file is required.",
      "# Independent Mihomo configuration is isolated under the package's proxy directory.")
    i=s.index("function Get-ClashProxyUri {"); j=s.index("\nfunction Strip-Ansi",i)
    s=s[:i]+F+s[j:]
    # Strip unused wallet-creation, unlock, ACL, and mnemonic-export helpers.
    helper_start=s.index("function Strip-Ansi([string]$Text) {")
    helper_end=s.index("\nfunction Try-ReadAddressCache",helper_start)
    s=s[:helper_start]+s[helper_end:]
    s=s.replace("Write-Host '网络：Clash Verge 本地 SOCKS5 代理；无需开启全局 TUN 或 Windows 系统代理。'",
      "Write-Host '网络：内置独立 Mihomo；固定 SOCKS5 127.0.0.1:17905；不依赖 Clash Verge 模式，不修改系统代理或 TUN。'")
    s=s.replace("Write-Host '正在检查 Clash Verge 本地代理（不需要全局 TUN）...' -ForegroundColor Cyan\n    $clashProxyUri = Get-ClashProxyUri\n\n    Write-Header '第 3/3 步：经 Clash Verge 代理连接鱼池 QTC Stratum 入口'",
      "Write-Host '正在启动独立 Mihomo 代理（与 Clash Verge 完全分离）...' -ForegroundColor Cyan\n    $clashProxyUri = Start-IndependentMihomo\n\n    Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("Write-Host ('Clash Verge 代理：' + $clashProxyUri)","Write-Host ('独立代理：' + $clashProxyUri)")
    s=s.replace("        Pop-Location\n        if ($powerLimitChanged","        Pop-Location\n        Stop-IndependentMihomo\n        if ($powerLimitChanged")
    s=s.replace("catch {\n    Write-Host ''\n    Write-Host ('脚本停止：'","catch {\n    Stop-IndependentMihomo\n    Write-Host ''\n    Write-Host ('脚本停止：'")

    # Streamlined one-click mode: no wallet unlock/export, no wallet ACL changes,
    # no account-name prompt, and no interactive payout confirmation.
    s=s.replace("    Repair-CurrentUserWalletAccess\n","")
    s=s.replace("    Ensure-VerifiedDownload $CliUrl $CliZip $CliSha256 'Quantus CLI Windows'\n","")
    start=s.index("    $quantusExe = Get-ChildItem -LiteralPath $CliDir")
    end=s.index("\n    Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'",start)
    s=s[:start]+"    Write-Host 'ForgeMiner 已准备就绪；本版本直接使用现有公开收款地址，不解锁或改动钱包。' -ForegroundColor Green\n"+s[end:]
    start=s.index("    # The encrypted Quantus wallet is authoritative.")
    end=s.index("\n    $workerName = 'rig4070ti'",start)
    s=s[:start]+"""    $address = Try-ReadAddressCache
    if (-not $address) {
        Stop-WithMessage '缺少有效的 wallet\\\\wallet-address.txt。请将你已经保存的 QTC 收款地址写入该文件（一行 qz 地址）；本程序不会创建钱包、读取私钥或要求钱包密码。'
    }
    Write-Host ('使用现有 QTC 收款地址：' + $address) -ForegroundColor Green
    $f2poolAccount = Get-F2PoolAccountName
""" + s[end:]
    start=s.index("    Write-Host ''\n    Write-Host '请确认已登录鱼池网页")
    end=s.index("\n    Write-Host ''\n    Write-Host '正在启动独立 Mihomo",start)
    s=s[:start]+"""    Write-Host ''
    Write-Host '鱼池收款地址应已在 F2Pool QTC Payout Settings 中绑定；本次启动不再要求交互确认。' -ForegroundColor DarkGray
""" + s[end:]
    # Replace account reader to fail safely rather than pause for input.
    a=s.index("function Get-F2PoolAccountName {")
    b=s.index("\nfunction Test-TcpListener",a)
    replacement = "\n".join([
        "function Get-F2PoolAccountName {",
        "    if (-not (Test-Path -LiteralPath $F2PoolAccountFile -PathType Leaf)) {",
        "        Stop-WithMessage '缺少 f2pool-account.txt。请在文件中写入你的鱼池账户名。'",
        "    }",
        "    try { $account = (Get-Content -LiteralPath $F2PoolAccountFile -Raw -ErrorAction Stop).Trim() }",
        "    catch { Stop-WithMessage ('无法读取 f2pool-account.txt：' + $_.Exception.Message) }",
        "    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {",
        "        Stop-WithMessage 'f2pool-account.txt 中的鱼池账户名格式无效。'",
        "    }",
        "    return $account",
        "}",
        ""
    ])
    s=s[:a]+replacement+s[b:]
    s=s.replace("Write-Host '本地钱包与恢复短语只保存在本机，不会写进更新包。'","Write-Host '不读取、不解锁、不导出或修改私钥/助记词；仅读取公开收款地址缓存。'")
    s=s.replace("Write-Header '第 1/3 步：下载并校验官方软件'","Write-Header '第 1/2 步：准备矿工程序'")
    s=s.replace("Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'","Write-Header '第 2/2 步：读取现有收款地址和鱼池账户'")
    s=s.replace("Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'","Write-Header '启动：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("    $address = Try-ReadAddressCache\n    if (-not $address) {","    $address = Try-ReadAddressCache\n    if (-not $address) {")

    if "Get-ClashProxyUri" in s or "$clashProxyUri = Start-IndependentMihomo" not in s: raise SystemExit("PS1 patch failed")
    ps.write_bytes(b"\xef\xbb\xbf"+s.replace("\n","\r\n").encode("utf-8"))
    bat=work/"START_QTC_MINING.bat"
    bt=bat.read_text(encoding="utf-8-sig").replace("title Quantus QTC - f2pool - RTX 4070 Ti","title Quantus QTC - Independent Mihomo - RTX 4070 Ti")
    bat.write_text(bt.replace("\r\n","\n").replace("\n","\r\n"),encoding="utf-8")
    (work/"README_FIRST.txt").write_text(README,encoding="utf-8")
    pr=work/"proxy"; pr.mkdir(exist_ok=True); (pr/"README_PROXY.txt").write_text(PROXY_README,encoding="utf-8")
    mf=["START_QTC_MINING.bat","Start-QTC-Mining.ps1","README_FIRST.txt","f2pool-account.txt","software/mihomo/mihomo.exe","software/mihomo/UPSTREAM.txt","software/mihomo/.binary-sha256","software/mihomo/LICENSE-GPL-3.0.txt"]
    (work/"SHA256SUMS.txt").write_text("\n".join(sha(work/x)+"  "+x for x in mf)+"\n",encoding="ascii")
    if out.exists(): out.unlink()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in sorted(work.rglob("*")):
            if f.is_file(): z.write(f,f.relative_to(work).as_posix())
    with zipfile.ZipFile(out) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad output member: "+bad)
    print("Built",out,"bytes",out.stat().st_size,"SHA256",sha(out))
if __name__=="__main__": main()
, ': select') }
    else {
        $lines = @($lines[0..$groupStart]) + @('    type: url-test') + @($lines[($groupStart+1)..($lines.Count-1)])
        $groupEnd++
        $typeIndex=$groupStart+1
    }
    $settings = @(
        @{ key='url'; value='https://www.gstatic.com/generate_204' },
        @{ key='interval'; value='30' },
        @{ key='tolerance'; value='150' },
        @{ key='lazy'; value='false' }
    )
    $insertAt=$typeIndex+1
    foreach ($setting in $settings) {
        $found=-1
        for ($i=$groupStart+1; $i -lt $groupEnd; $i++) {
            if ($lines[$i] -match ('^\s*'+[regex]::Escape($setting.key)+'\s*:')) { $found=$i; break }
        }
        $line='    '+$setting.key+': '+$setting.value
        if ($found -ge 0) { $lines[$found]=$line }
        else {
            $list=New-Object 'System.Collections.Generic.List[string]'
            foreach ($item in $lines) { $list.Add([string]$item) }
            $list.Insert($insertAt,$line)
            $lines=$list.ToArray()
            $insertAt++
            $groupEnd++
        }
    }
    Write-Host ('QTC 独立代理组已启用自动健康测速与故障切换：'+$group+'（30 秒检查，容差 150ms）') -ForegroundColor Green
    $list=New-Object 'System.Collections.Generic.List[string]'
    foreach ($line in $lines) { $list.Add([string]$line) }
    $list.Insert($ri+1,'  - "DOMAIN,qtc.f2pool.com,'+$safe+'"')
    $final=@('mixed-port: 17905','allow-lan: false','bind-address: 127.0.0.1','mode: rule','log-level: warning','tcp-concurrent: true') + @($list.ToArray())
    $di=-1
    for ($i=0;$i -lt $final.Count;$i++) { if ($final[$i] -match '^dns\s*:') { $di=$i; break } }
    if ($di -ge 0) {
        $de=$di+1
        while ($de -lt $final.Count -and ($final[$de] -notmatch '^\S' -or $final[$de] -match '^\s*#')) { $de++ }
        $li=-1
        for ($i=$di+1;$i -lt $de;$i++) { if ($final[$i] -match '^\s+listen\s*:') { $li=$i; break } }
        if ($li -ge 0) { $final[$li]='  listen: 127.0.0.1:17953' }
        else {
            $dl=New-Object 'System.Collections.Generic.List[string]'
            foreach ($line in $final) { $dl.Add([string]$line) }
            $dl.Insert($di+1,'  listen: 127.0.0.1:17953')
            $final=$dl.ToArray()
        }
    }
    Set-Content -LiteralPath $ProxyConfig -Value $final -Encoding UTF8
    Write-Host ('QTC 已强制路由到代理组：'+$group) -ForegroundColor Green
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
    Write-Host '正在启动独立 Mihomo（SOCKS5 127.0.0.1:17905）...' -ForegroundColor Cyan
    for ($n=0;$n -lt 25;$n++) {
        if ($null -eq $script:MihomoProcess -or $script:MihomoProcess.HasExited) { break }
        if (Test-Socks5PoolTunnel -Port $MihomoPort -TimeoutMs 2500) {
            Write-Host '独立代理已就绪，且已实测连接 qtc.f2pool.com:4500。' -ForegroundColor Green
            return 'socks5://127.0.0.1:17905'
        }
        Start-Sleep -Seconds 1
    }
    $diag=''
    foreach ($p in @($out,$err)) { if (Test-Path $p) { $diag += [Environment]::NewLine+((Get-Content -LiteralPath $p -Tail 25 -ErrorAction SilentlyContinue) -join [Environment]::NewLine) } }
    Stop-IndependentMihomo
    Stop-WithMessage ('独立 Mihomo 无法建立 QTC 隧道，请检查节点和 TCP 4500。'+$diag)
}
'''

README = """QTC Miner v2.3.0 - 一键启动独立代理与自动故障切换版

这是一个直接双击启动的 Windows x64 QTC 挖矿包，面向 RTX 4070 Ti。

使用方法：
1. 解压整个 ZIP 到一个固定文件夹。
2. 确保电脑上 Clash Verge / Clash Verge Rev 已安装，并且至少有两个可用代理节点。首次启动时程序会自动复制本机 Clash Verge 运行配置。
3. 首次启动时确保 Clash Verge 已有可用节点并已生成运行配置；双击 START_QTC_MINING.bat。之后会复用本包保存的独立配置，无需再启动 Clash Verge。无需输入钱包密码、私钥、助记词或 YES。
4. 程序自动检查配置和代理隧道，通过后直接启动 ForgeMiner。

代理：
- 内置官方 Mihomo v1.19.34。
- 矿工固定使用 SOCKS5 127.0.0.1:17905。
- 不依赖 Clash Verge 的本地监听端口，不修改系统代理，不启用 TUN。
- QTC 使用独立 url-test 自动测速组：每 30 秒检查节点，容差 150ms；节点不可用或明显变慢时自动切换到健康节点。
- 自动测速地址为 https://www.gstatic.com/generate_204；矿池 TCP 4500 仍在启动前单独验证。
- 挖矿启动后可随意切换 Clash Verge 全局/规则模式或退出 Clash Verge；独立 Mihomo 不受影响。
- 更换订阅/节点后，删除本包 proxy\\profile\\config.yaml 后再启动，即从 Clash Verge 重新导入；如果 Clash Verge 未运行则保留原独立配置。
- 如果首次自动检测不到 Clash Verge 配置，把完整运行配置复制为 proxy\\config.yaml。配置含订阅令牌和节点凭据，严禁上传或分享。

钱包与鱼池：
- 本程序不创建钱包、不解锁钱包、不导入/导出私钥或助记词，也不修改 wallet 目录。
- 只读取 wallet\\wallet-address.txt 中的公开 QTC 地址，用于显示核对。
- 矿工登录字段使用 f2pool-account.txt 中的鱼池账户名（默认 douglaszaratul）加矿机名 rig4070ti。
- 请确保已在 F2Pool 网页的 QTC Payout Settings 中绑定正确收款地址。矿工不会使用私钥。
- 矿池：qtc.f2pool.com:4500；PPLNS。鱼池费 1%，ForgeMiner 开发者费 1%，名义合计约 2%。

停止挖矿：在启动窗口按 Ctrl+C。程序会关闭本次启动的 Mihomo，并尝试恢复 GPU 原功耗上限。

重要：不要把私钥、助记词、钱包密码或代理订阅配置放进 ZIP、GitHub 或发给任何人。保留你已经单独备份的私钥。程序不联网上传这些资料。

Mihomo v1.19.34 官方来源：https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34
Mihomo ZIP SHA-256：f6b855de8722781caea62686f0301f89625fc558d48c1103ffdd98dad7f7f488
Mihomo EXE SHA-256：3252ed9449c0e904fd07452b18366b90da77e14a5696e567de11d7839d6cf4b6
GNU GPL v3.0 license 随包附带。
"""
PROXY_README = """独立代理配置说明（Mihomo）

本包自带 Mihomo v1.19.34，不再调用 Clash Verge 本地代理端口。
启动时优先读取本目录 config.yaml；否则自动寻找：
%APPDATA%\\io.github.clash-verge-rev.clash-verge-rev\\clash-verge.yaml
旧版路径：%APPDATA%\\clash-verge\\clash-verge.yaml

自动导入会复制运行配置和必要的 profiles / rule-providers 等依赖到 profile 子目录，不修改原配置。
自动检测失败时，将当前完整运行配置 clash-verge.yaml 复制到本目录并命名为 config.yaml；若配置引用相对路径文件，也复制对应依赖目录。

配置可能含订阅令牌、节点地址、UUID、密码，只保存在本机，不要上传 GitHub 或发给任何人。
独立核心固定监听 127.0.0.1:17905，仅本机访问；不启用 TUN，不修改系统代理。
挖矿期间切换/退出 Clash Verge 不影响独立核心。更新订阅或更换节点后，停止并重新启动挖矿以重新导入。
QTC 连接会强制走 MATCH 规则所指向的代理组；若该组为 DIRECT / REJECT，程序会拒绝启动。
"""

def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--original",required=True); ap.add_argument("--mihomo",required=True); ap.add_argument("--out",required=True)
    a=ap.parse_args()
    orig=Path(a.original); mz=Path(a.mihomo); out=Path(a.out)
    if sha(orig)!=ORIG_SHA: raise SystemExit("Original ZIP hash mismatch")
    if sha(mz)!=M_ZIP_SHA: raise SystemExit("Mihomo ZIP hash mismatch")
    work=Path("qtc-package-work")
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(orig) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad original member: "+bad)
        z.extractall(work)
    with zipfile.ZipFile(mz) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad Mihomo member: "+bad)
        z.extractall("mihomo-release")
    md=work/"software"/"mihomo"; md.mkdir(parents=True,exist_ok=True)
    shutil.copy2(Path("mihomo-release")/"mihomo-windows-amd64.exe",md/"mihomo.exe")
    if sha(md/"mihomo.exe")!=M_EXE_SHA: raise SystemExit("Mihomo EXE hash mismatch")
    shutil.copy2("/usr/share/common-licenses/GPL-3",md/"LICENSE-GPL-3.0.txt")
    (md/".binary-sha256").write_text(M_EXE_SHA+"  mihomo.exe\n",encoding="ascii")
    (md/"UPSTREAM.txt").write_text("Mihomo v1.19.34 Windows amd64\nUpstream: https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.34\nArchive SHA-256: "+M_ZIP_SHA+"\nEXE SHA-256: "+M_EXE_SHA+"\nLicense: GNU GPL v3.0\n",encoding="utf-8")
    # Historical miner logs are not needed in a clean one-click release.
    shutil.rmtree(work/"logs",ignore_errors=True)
    # Remove the unused Quantus CLI/wallet-management binaries: this miner needs only
    # the public payout address and the F2Pool account login, never a private key.
    shutil.rmtree(work/"software"/"quantus-cli",ignore_errors=True)
    for obsolete in (work/"software").glob("quantus-cli*.zip"):
        obsolete.unlink(missing_ok=True)
    ps=work/"Start-QTC-Mining.ps1"
    s=ps.read_text(encoding="utf-8-sig").replace("\r\n","\n")
    s=s.replace("$CliDir = Join-Path $SoftwareDir 'quantus-cli'\n","")
    s=s.replace("$WalletName = 'qtc4070ti'\n","")
    s=s.replace("$MnemonicFile = Join-Path $WalletDir 'QTC_RECOVERY_PHRASE_PRIVATE.txt'\n","")
    s=s.replace("$CliZipName = 'quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliZip = Join-Path $SoftwareDir $CliZipName\n","")
    s=s.replace("$CliUrl = 'https://github.com/Quantus-Network/quantus-cli/releases/download/v2.3.0/quantus-cli-v2.3.0-x86_64-pc-windows-msvc.zip'\n","")
    s=s.replace("$CliSha256 = '88a795f1e1c3598e2eedff1397901079e52f39952b82ad5436df545495163336'\n","")
    s=s.replace("$SoftwareDir, $MinerDir, $CliDir, $WalletDir, $LogDir","$SoftwareDir, $MinerDir, $WalletDir, $LogDir")
    s=s.replace("# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - Clash Verge proxy\n# Downloads official release assets, validates SHA-256, reuses the existing local wallet,\n# exports the recovery mnemonic only if missing, then launches ForgeMiner on f2pool.",
      "# Quantus QTC one-click miner for Windows x64 + NVIDIA RTX 4070 Ti - isolated Mihomo proxy\n# Uses a private Mihomo process and a dedicated loopback SOCKS5 port; never changes system proxy/TUN.\n# Reuses the local wallet and launches ForgeMiner on f2pool.")
    s=s.replace("$LogDir = Join-Path $Root 'logs'\n$WalletName = 'qtc4070ti'",
      "$LogDir = Join-Path $Root 'logs'\n$ProxyDir = Join-Path $Root 'proxy'\n$ProxyProfileDir = Join-Path $ProxyDir 'profile'\n$ProxyConfig = Join-Path $ProxyProfileDir 'config.yaml'\n$MihomoExe = Join-Path $SoftwareDir 'mihomo\\mihomo.exe'\n$MihomoPort = 17905\n$script:MihomoProcess = $null\n$WalletName = 'qtc4070ti'")
    s=s.replace("# v9 automatically detects the local Clash SOCKS5/HTTP proxy; no port file is required.",
      "# Independent Mihomo configuration is isolated under the package's proxy directory.")
    i=s.index("function Get-ClashProxyUri {"); j=s.index("\nfunction Strip-Ansi",i)
    s=s[:i]+F+s[j:]
    # Strip unused wallet-creation, unlock, ACL, and mnemonic-export helpers.
    helper_start=s.index("function Strip-Ansi([string]$Text) {")
    helper_end=s.index("\nfunction Try-ReadAddressCache",helper_start)
    s=s[:helper_start]+s[helper_end:]
    s=s.replace("Write-Host '网络：Clash Verge 本地 SOCKS5 代理；无需开启全局 TUN 或 Windows 系统代理。'",
      "Write-Host '网络：内置独立 Mihomo；固定 SOCKS5 127.0.0.1:17905；不依赖 Clash Verge 模式，不修改系统代理或 TUN。'")
    s=s.replace("Write-Host '正在检查 Clash Verge 本地代理（不需要全局 TUN）...' -ForegroundColor Cyan\n    $clashProxyUri = Get-ClashProxyUri\n\n    Write-Header '第 3/3 步：经 Clash Verge 代理连接鱼池 QTC Stratum 入口'",
      "Write-Host '正在启动独立 Mihomo 代理（与 Clash Verge 完全分离）...' -ForegroundColor Cyan\n    $clashProxyUri = Start-IndependentMihomo\n\n    Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("Write-Host ('Clash Verge 代理：' + $clashProxyUri)","Write-Host ('独立代理：' + $clashProxyUri)")
    s=s.replace("        Pop-Location\n        if ($powerLimitChanged","        Pop-Location\n        Stop-IndependentMihomo\n        if ($powerLimitChanged")
    s=s.replace("catch {\n    Write-Host ''\n    Write-Host ('脚本停止：'","catch {\n    Stop-IndependentMihomo\n    Write-Host ''\n    Write-Host ('脚本停止：'")

    # Streamlined one-click mode: no wallet unlock/export, no wallet ACL changes,
    # no account-name prompt, and no interactive payout confirmation.
    s=s.replace("    Repair-CurrentUserWalletAccess\n","")
    s=s.replace("    Ensure-VerifiedDownload $CliUrl $CliZip $CliSha256 'Quantus CLI Windows'\n","")
    start=s.index("    $quantusExe = Get-ChildItem -LiteralPath $CliDir")
    end=s.index("\n    Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'",start)
    s=s[:start]+"    Write-Host 'ForgeMiner 已准备就绪；本版本直接使用现有公开收款地址，不解锁或改动钱包。' -ForegroundColor Green\n"+s[end:]
    start=s.index("    # The encrypted Quantus wallet is authoritative.")
    end=s.index("\n    $workerName = 'rig4070ti'",start)
    s=s[:start]+"""    $address = Try-ReadAddressCache
    if (-not $address) {
        Stop-WithMessage '缺少有效的 wallet\\\\wallet-address.txt。请将你已经保存的 QTC 收款地址写入该文件（一行 qz 地址）；本程序不会创建钱包、读取私钥或要求钱包密码。'
    }
    Write-Host ('使用现有 QTC 收款地址：' + $address) -ForegroundColor Green
    $f2poolAccount = Get-F2PoolAccountName
""" + s[end:]
    start=s.index("    Write-Host ''\n    Write-Host '请确认已登录鱼池网页")
    end=s.index("\n    Write-Host ''\n    Write-Host '正在启动独立 Mihomo",start)
    s=s[:start]+"""    Write-Host ''
    Write-Host '鱼池收款地址应已在 F2Pool QTC Payout Settings 中绑定；本次启动不再要求交互确认。' -ForegroundColor DarkGray
""" + s[end:]
    # Replace account reader to fail safely rather than pause for input.
    a=s.index("function Get-F2PoolAccountName {")
    b=s.index("\nfunction Test-TcpListener",a)
    replacement = "\n".join([
        "function Get-F2PoolAccountName {",
        "    if (-not (Test-Path -LiteralPath $F2PoolAccountFile -PathType Leaf)) {",
        "        Stop-WithMessage '缺少 f2pool-account.txt。请在文件中写入你的鱼池账户名。'",
        "    }",
        "    try { $account = (Get-Content -LiteralPath $F2PoolAccountFile -Raw -ErrorAction Stop).Trim() }",
        "    catch { Stop-WithMessage ('无法读取 f2pool-account.txt：' + $_.Exception.Message) }",
        "    if ($account -notmatch '^[A-Za-z0-9_-]{1,50}$') {",
        "        Stop-WithMessage 'f2pool-account.txt 中的鱼池账户名格式无效。'",
        "    }",
        "    return $account",
        "}",
        ""
    ])
    s=s[:a]+replacement+s[b:]
    s=s.replace("Write-Host '本地钱包与恢复短语只保存在本机，不会写进更新包。'","Write-Host '不读取、不解锁、不导出或修改私钥/助记词；仅读取公开收款地址缓存。'")
    s=s.replace("Write-Header '第 1/3 步：下载并校验官方软件'","Write-Header '第 1/2 步：准备矿工程序'")
    s=s.replace("Write-Header '第 2/3 步：检查 QTC 收款钱包并读取鱼池账户'","Write-Header '第 2/2 步：读取现有收款地址和鱼池账户'")
    s=s.replace("Write-Header '第 3/3 步：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'","Write-Header '启动：经独立 Mihomo 代理连接鱼池 QTC Stratum 入口'")
    s=s.replace("    $address = Try-ReadAddressCache\n    if (-not $address) {","    $address = Try-ReadAddressCache\n    if (-not $address) {")

    if "Get-ClashProxyUri" in s or "$clashProxyUri = Start-IndependentMihomo" not in s: raise SystemExit("PS1 patch failed")
    ps.write_bytes(b"\xef\xbb\xbf"+s.replace("\n","\r\n").encode("utf-8"))
    bat=work/"START_QTC_MINING.bat"
    bt=bat.read_text(encoding="utf-8-sig").replace("title Quantus QTC - f2pool - RTX 4070 Ti","title Quantus QTC - Independent Mihomo - RTX 4070 Ti")
    bat.write_text(bt.replace("\r\n","\n").replace("\n","\r\n"),encoding="utf-8")
    (work/"README_FIRST.txt").write_text(README,encoding="utf-8")
    pr=work/"proxy"; pr.mkdir(exist_ok=True); (pr/"README_PROXY.txt").write_text(PROXY_README,encoding="utf-8")
    mf=["START_QTC_MINING.bat","Start-QTC-Mining.ps1","README_FIRST.txt","f2pool-account.txt","software/mihomo/mihomo.exe","software/mihomo/UPSTREAM.txt","software/mihomo/.binary-sha256","software/mihomo/LICENSE-GPL-3.0.txt"]
    (work/"SHA256SUMS.txt").write_text("\n".join(sha(work/x)+"  "+x for x in mf)+"\n",encoding="ascii")
    if out.exists(): out.unlink()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in sorted(work.rglob("*")):
            if f.is_file(): z.write(f,f.relative_to(work).as_posix())
    with zipfile.ZipFile(out) as z:
        bad=z.testzip()
        if bad: raise SystemExit("Bad output member: "+bad)
    print("Built",out,"bytes",out.stat().st_size,"SHA256",sha(out))
if __name__=="__main__": main()
