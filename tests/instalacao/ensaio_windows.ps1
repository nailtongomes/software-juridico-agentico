# Ensaio do instalar/windows.ps1 com um WSL de mentira. Roda no Windows PowerShell 5.1 (CI) e no pwsh.
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot '..' | Join-Path -ChildPath '..' | Join-Path -ChildPath 'instalar' | Join-Path -ChildPath 'windows.ps1'
# no Windows (máquina descartável do CI) vale a pasta real: sem ela, não há onde pôr atalhos
$casa = $env:USERPROFILE
if (-not $casa) {
    $casa = Join-Path ([IO.Path]::GetTempPath()) ('pauta-ensaio-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $casa | Out-Null
    $env:USERPROFILE = $casa
}
$global:chamadas = @(); $global:abertos = @(); $global:lista = @(); $global:usuario = 'maria'; $global:saida = 0

function global:wsl.exe {
    $linha = $args -join ' '
    $global:chamadas += $linha
    $global:LASTEXITCODE = 0
    if ($linha -match '--list') { return $global:lista }
    if ($linha -match 'id -un') { return $global:usuario }
    if ($linha -match 'wslpath') { return '/mnt/c/' + ($args[-1] -replace '^[A-Za-z]:/', '' -replace '^/', '') }
    if ($linha -match 'printenv HOME') { return '/home/maria' }
    if ($linha -match 'local\.sh') { $global:LASTEXITCODE = $global:saida; return }
    if ($linha -match '\.convite') { return "Convite de Ana (vale 7 dias):`n`nhttp://localhost:8000/convite/abc" -split "`n" }
}
function global:Start-Process { $global:abertos += (($args | ForEach-Object { $_ }) -join ' ') }
function global:Invoke-WebRequest { }
if (-not $env:SystemRoot) {  # fora do Windows não há atalhos
    $env:SystemRoot = 'C:\Windows'
    function global:New-Object {
        $s = [pscustomobject]@{ SpecialFolders = @{ Startup = '/inicio'; Desktop = '/mesa' } }
        $s | Add-Member ScriptMethod CreateShortcut {
            param($c)
            $a = [pscustomobject]@{ FullName = $c; TargetPath = ''; Arguments = ''; WindowStyle = 0 }
            $a | Add-Member ScriptMethod Save { $global:atalhos += @($this) } -PassThru
        } -PassThru
    }
}
function Conferir($ok, $o_que) { if (-not $ok) { throw "FALHOU: $o_que`n$($global:chamadas -join "`n")" }; Write-Host "ok: $o_que" }

# 1. sem Linux: pede para instalar e não segue adiante
& $script
Conferir ($global:abertos[0] -match '--install') 'sem WSL, instala o Ubuntu'
Conferir (-not ($global:chamadas -match 'local\.sh')) 'sem WSL, não tenta instalar o Pauta'

# 2. lista em UTF-16 mal lido, com o Linux do Docker na frente
$global:lista = @("d`0o`0c`0k`0e`0r`0-`0d`0e`0s`0k`0t`0o`0p`0", "`0", "U`0b`0u`0n`0t`0u`0")
$global:chamadas = @(); $global:abertos = @()
& $script
$instalou = @($global:chamadas -match 'local\.sh')
Conferir ($instalou.Count -eq 1 -and $instalou[0] -match '^-d Ubuntu --exec bash /mnt/c/.*/instalar/local\.sh --copias /mnt/c/.*Pauta-copias$') 'instala no Ubuntu, com as cópias no Windows'
Conferir (Test-Path (Join-Path $casa 'Pauta-copias')) 'cria a pasta das cópias'
Conferir ($global:abertos -contains 'http://localhost:8000/convite/abc') 'abre o convite no navegador'
Conferir ($global:chamadas[-1] -match 'pauta conferir$') 'termina conferindo'

# 3. usuário root: Ubuntu instalado e nunca aberto
$global:usuario = 'root'; $global:chamadas = @()
& $script
Conferir ($LASTEXITCODE -eq 1 -and -not ($global:chamadas -match 'local\.sh')) 'com root, para e explica'

# 4. a instalação falhou: não cria atalho nem abre nada
$global:usuario = 'maria'; $global:saida = 1; $global:abertos = @()
& $script
Conferir ($LASTEXITCODE -eq 1 -and $global:abertos.Count -eq 0) 'instalação com erro não abre o navegador'
if ($env:APPDATA) {
    Conferir (Test-Path (Join-Path ([Environment]::GetFolderPath('Startup')) 'Pauta (ligado).lnk')) 'cria o atalho que liga junto com o Windows'
}
exit 0
