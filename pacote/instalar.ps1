# Fallout 2 PT-BR: instalador e desinstalador (Windows). Chamado por INSTALAR.bat / DESINSTALAR.bat.
# Uso: powershell -ExecutionPolicy Bypass -File instalar.ps1 [-Desinstalar] [-Jogo "<pasta do jogo>"] [-SemPausa]
param([switch]$Desinstalar, [string]$Jogo = '', [switch]$SemPausa)
$ErrorActionPreference = 'Stop'
$Pacote = Split-Path -Parent $MyInvocation.MyCommand.Path
$Lista = 'ptbr-instalados.txt'
$Backup = 'backup-ptbr'

function Fim($msg, $cod) {
    Write-Host ''
    Write-Host $msg
    if (-not $SemPausa) { Read-Host 'Aperte Enter para fechar' | Out-Null }
    exit $cod
}
# qualquer erro inesperado: mostra e espera o Enter (no duplo clique a janela fecharia antes de dar para ler)
trap { Fim "ERRO: $_`nA operacao foi interrompida. Feche o jogo e rode de novo." 1 }

function EhJogo($p) {
    if (-not $p -or -not (Test-Path -LiteralPath $p)) { return $false }
    if (-not (Test-Path -LiteralPath (Join-Path $p 'MASTER.DAT'))) { return $false }
    foreach ($exe in 'fallout2.exe', 'fallout2HR.exe', 'fallout2-ce.exe') {
        if (Test-Path -LiteralPath (Join-Path $p $exe)) { return $true }
    }
    return $false
}

function Candidatos {
    $c = New-Object System.Collections.Generic.List[string]
    $c.Add((Split-Path -Parent $Pacote)); $c.Add($Pacote); $c.Add((Get-Location).Path)
    # Steam: pasta principal + bibliotecas do libraryfolders.vdf
    $steams = @()
    foreach ($k in 'HKCU:\Software\Valve\Steam', 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam', 'HKLM:\SOFTWARE\Valve\Steam') {
        try { $v = Get-ItemProperty -Path $k -ErrorAction Stop; if ($v.SteamPath) { $steams += $v.SteamPath }; if ($v.InstallPath) { $steams += $v.InstallPath } } catch {}
    }
    $steams += "${env:ProgramFiles(x86)}\Steam", "$env:ProgramFiles\Steam"
    foreach ($s in ($steams | Select-Object -Unique)) {
        $c.Add([IO.Path]::Combine($s, 'steamapps\common\Fallout 2'))   # Combine: Join-Path falha em unidade ausente
        $vdf = [IO.Path]::Combine($s, 'steamapps\libraryfolders.vdf')
        if (Test-Path -LiteralPath $vdf) {
            foreach ($m in [regex]::Matches((Get-Content -LiteralPath $vdf -Raw), '"path"\s+"([^"]+)"')) {
                $c.Add([IO.Path]::Combine(($m.Groups[1].Value -replace '\\\\', '\'), 'steamapps\common\Fallout 2'))
            }
        }
    }
    # GOG
    foreach ($k in 'HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games\*', 'HKLM:\SOFTWARE\GOG.com\Games\*') {
        try { Get-ItemProperty -Path $k -ErrorAction Stop | Where-Object { $_.gameName -like 'Fallout 2*' } | ForEach-Object { $c.Add($_.path) } } catch {}
    }
    foreach ($d in 'C:\GOG Games\Fallout 2', "${env:ProgramFiles(x86)}\GOG Galaxy\Games\Fallout 2", "$env:ProgramFiles\GOG Galaxy\Games\Fallout 2",
                   "${env:ProgramFiles(x86)}\GOG.com\Fallout 2") { $c.Add($d) }
    return $c
}

function AcharJogo {
    if ($Jogo) { if (EhJogo $Jogo) { return (Resolve-Path -LiteralPath $Jogo).Path }; Fim "A pasta informada nao parece ser do Fallout 2 (falta master.dat ou o fallout2.exe): $Jogo" 2 }
    $vistos = @{}   # no Windows a caixa nao importa: "steam" e "Steam" sao a mesma pasta
    $achados = @(Candidatos | Where-Object { EhJogo $_ } | ForEach-Object { (Resolve-Path -LiteralPath $_).Path.TrimEnd('\') } |
                 Where-Object { $k = $_.ToLower(); if ($vistos.ContainsKey($k)) { $false } else { $vistos[$k] = 1; $true } })
    if ($achados.Count -eq 1) { return $achados[0] }
    if ($achados.Count -gt 1) {
        Write-Host 'Achei mais de uma instalacao do Fallout 2:'
        for ($i = 0; $i -lt $achados.Count; $i++) { Write-Host "  [$($i + 1)] $($achados[$i])" }
        $r = Read-Host 'Digite o numero da que quer usar'
        if ($r -match '^\d+$' -and [int]$r -ge 1 -and [int]$r -le $achados.Count) { return $achados[[int]$r - 1] }
        Fim 'Escolha invalida. Nada foi alterado.' 2
    }
    Write-Host 'Nao achei o Fallout 2 sozinho.'
    $p = (Read-Host 'Cole aqui o caminho da pasta do jogo (a que tem master.dat)').Trim('"', ' ')
    if (EhJogo $p) { return (Resolve-Path -LiteralPath $p).Path }
    Fim 'Essa pasta nao parece ser do Fallout 2. Nada foi alterado.' 2
}

function TrocarIdioma($cfg, $idioma) {
    $b = [IO.File]::ReadAllBytes($cfg); $t = [Text.Encoding]::GetEncoding(1252).GetString($b)
    $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
    if ($t -match '(?im)^language=.*$') { $t = [regex]::Replace($t, '(?im)^language=[^\r\n]*', "language=$idioma") }
    elseif ($t -match '(?im)^\[system\]') { $t = [regex]::Replace($t, '(?im)^\[system\][^\r\n]*', "`$0${nl}language=$idioma") }
    else { $t = $t + "${nl}[system]${nl}language=$idioma${nl}" }
    [IO.File]::WriteAllBytes($cfg, [Text.Encoding]::GetEncoding(1252).GetBytes($t))
}

Write-Host '=== Fallout 2 PT-BR: traducao e dublagem ==='
$jogo = AcharJogo
Write-Host "Jogo: $jogo"
$lista = Join-Path $jogo $Lista
$bak = Join-Path $jogo $Backup
$tmp = Join-Path $jogo 'ptbr-tmp'
# copia para um temporario e so entao renomeia: backup interrompido nunca fica pela metade
function Guardar($origem, $destino) {
    Copy-Item -LiteralPath $origem -Destination $tmp -Force
    Move-Item -LiteralPath $tmp -Destination $destino
}

if ($Desinstalar) {
    if (-not (Test-Path -LiteralPath $lista)) { Fim 'A traducao nao esta instalada nesta pasta (nao achei ptbr-instalados.txt).' 1 }
    $rels = Get-Content -LiteralPath $lista -Encoding UTF8 | Where-Object { $_ }
    # o que tinha original nao e apagado: o backup volta por cima, e o arquivo mantem o nome (e a caixa) de antes
    foreach ($r in $rels) { $f = Join-Path $jogo $r; if ((Test-Path -LiteralPath $f) -and -not (Test-Path -LiteralPath (Join-Path $bak $r))) { Remove-Item -LiteralPath $f -Force } }
    if (Test-Path -LiteralPath $bak) {
        Get-ChildItem -LiteralPath $bak -Recurse -File | ForEach-Object {
            $rel = $_.FullName.Substring($bak.Length + 1); $dest = Join-Path $jogo $rel
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
            Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
        }
    }
    # apaga pastas que ficaram vazias (so as criadas pela traducao)
    $dirs = $rels | ForEach-Object { Split-Path -Parent (Join-Path $jogo $_) } | Select-Object -Unique | Sort-Object { $_.Length } -Descending
    foreach ($d in $dirs) { while ($d -and $d.Length -gt $jogo.Length -and (Test-Path -LiteralPath $d) -and -not (Get-ChildItem -LiteralPath $d -Force)) { Remove-Item -LiteralPath $d -Force; $d = Split-Path -Parent $d } }
    # a lista sai antes do backup: interrompido aqui, rodar de novo nao apaga os originais devolvidos
    Remove-Item -LiteralPath $lista -Force
    if (Test-Path -LiteralPath $bak) { Remove-Item -LiteralPath $bak -Recurse -Force }
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
    Fim 'Desinstalado. O jogo voltou ao estado de antes (fallout2.cfg e arquivos originais restaurados).' 0
}

$dados = Join-Path $Pacote 'DATA'
if (-not (Test-Path -LiteralPath $dados)) { Fim 'Nao achei a pasta DATA ao lado deste instalador. Copie a pasta pacote inteira (com a DATA) e rode de novo.' 1 }
$jaInstalados = @{}
if (Test-Path -LiteralPath $lista) { Get-Content -LiteralPath $lista -Encoding UTF8 | ForEach-Object { if ($_) { $jaInstalados[$_.Replace('/', '\').ToLower()] = 1 } } }

# 1) backup do fallout2.cfg e de qualquer arquivo do jogo que sera substituido (so na primeira vez)
# cada arquivo, nesta ordem: guarda o original, anota na lista, copia. Interrompido em qualquer ponto,
# rodar de novo nao toma arquivo nosso por original e o desinstalador desfaz o que ja foi feito.
$arquivos = Get-ChildItem -LiteralPath $dados -Recurse -File
$anotar = New-Object IO.StreamWriter($lista, $true, (New-Object Text.UTF8Encoding($false)))
$anotar.AutoFlush = $true
New-Item -ItemType Directory -Force -Path $bak | Out-Null
$cfg = Join-Path $jogo 'fallout2.cfg'
if ((Test-Path -LiteralPath $cfg) -and -not (Test-Path -LiteralPath (Join-Path $bak 'fallout2.cfg'))) { Guardar $cfg (Join-Path $bak 'fallout2.cfg') }
$n = 0; $salvos = 0
foreach ($f in $arquivos) {
    $rel = 'DATA\' + $f.FullName.Substring($dados.Length + 1)
    $dest = Join-Path $jogo $rel
    if (-not $jaInstalados.ContainsKey($rel.ToLower())) {
        $b = Join-Path $bak $rel
        if ((Test-Path -LiteralPath $dest) -and -not (Test-Path -LiteralPath $b)) { New-Item -ItemType Directory -Force -Path (Split-Path -Parent $b) | Out-Null; Guardar $dest $b; $salvos++ }
        $anotar.WriteLine($rel)
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
    $n++
    if ($n % 500 -eq 0) { Write-Host "  $n de $($arquivos.Count) arquivos..." }
}
$anotar.Close()
# 2) idioma
if (Test-Path -LiteralPath $cfg) { TrocarIdioma $cfg 'portuguese' } else { Write-Host 'Aviso: fallout2.cfg nao existe; abra o jogo uma vez e rode o instalador de novo.' }
Fim "Instalado! $n arquivos copiados ($salvos originais guardados em $Backup). Abra o jogo normalmente.`nPara voltar ao original, rode DESINSTALAR.bat." 0
