# Instala o Pauta neste Windows, dentro do WSL (o Linux que vem com o Windows).
# Abra por instalar\windows.cmd, com dois cliques. Rodar de novo atualiza.
param([string]$Escritorio, [string]$Socio)  # sem eles, o instalador pergunta

$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }

function Parar($texto) { Write-Host "`nPAREI: $texto" -ForegroundColor Yellow; exit 1 }
function Passo($texto) { Write-Host "`n== $texto" -ForegroundColor Green }

# as versões antigas do WSL respondem em UTF-16: sobram zeros entre as letras
function Distros {
    $ErrorActionPreference = 'Continue'  # aviso do WSL não é erro
    try { $lista = & wsl.exe --list --quiet 2>$null } catch { return @() }
    if ($LASTEXITCODE -ne 0) { return @() }
    @($lista | ForEach-Object { ($_ -replace "`0", '').Trim() } | Where-Object { $_ -match '^(Ubuntu|Debian)' })
}

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Parar 'Este Windows não tem o WSL. É preciso Windows 11, ou Windows 10 atualizado (2004 ou mais novo).'
}

$distro = Distros | Select-Object -First 1
if (-not $distro) {
    Passo 'Instalando o Linux do Windows (WSL)'
    Write-Host 'O Windows vai pedir permissão de administrador. Uma janela preta pode ficar aberta por alguns minutos.'
    try { Start-Process wsl.exe -ArgumentList '--install', '-d', 'Ubuntu' -Verb RunAs -Wait }
    catch { Parar 'A permissão foi recusada. Peça a quem administra este computador.' }
    Write-Host "`nAgora, nesta ordem:"
    Write-Host '  1. Reinicie o computador, se o Windows pedir.'
    Write-Host '  2. Abra o Ubuntu pelo menu Iniciar e crie um usuário e uma senha. A senha não aparece enquanto você digita.'
    Write-Host '  3. Clique de novo em windows.cmd.'
    exit 0
}

$usuario = (& wsl.exe -d $distro --exec id -un | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or -not $usuario) { Parar "O $distro não abriu. Abra-o uma vez pelo menu Iniciar e tente de novo." }
if ($usuario -eq 'root') { Parar "Abra o $distro pelo menu Iniciar, crie um usuário e uma senha, e tente de novo." }

function NoLinux($caminho) {
    $r = (& wsl.exe -d $distro --exec wslpath -a ($caminho -replace '\\', '/') | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $r) { Parar "O Linux não enxerga a pasta $caminho. Copie a pasta do Pauta para Documentos." }
    $r
}

# as cópias ficam no disco do Windows: sobrevivem se alguém remover o Linux
$copias = Join-Path $env:USERPROFILE 'Pauta-copias'
New-Item -ItemType Directory -Force -Path $copias | Out-Null
$programa = NoLinux (Split-Path -Parent $PSScriptRoot)

Passo "Instalando no $distro"
$opcoes = @('--copias', (NoLinux $copias))
if ($Escritorio) { $opcoes += '--escritorio', $Escritorio }
if ($Socio) { $opcoes += '--socio', $Socio }
# --exec: sem interpretador no meio, nome de pasta com espaço ou & chega inteiro
& wsl.exe -d $distro --exec bash "$programa/instalar/local.sh" @opcoes
if ($LASTEXITCODE -ne 0) { Parar 'A instalação não terminou. O motivo está nas linhas acima.' }

$casa = (& wsl.exe -d $distro --exec printenv HOME | Out-String).Trim()

Passo 'Criando os atalhos'
$shell = New-Object -ComObject WScript.Shell
function Atalho($pasta, $nome, $alvo, $argumentos, $janela) {
    $a = $shell.CreateShortcut((Join-Path $shell.SpecialFolders.Item([string]$pasta) "$nome.lnk"))
    $a.TargetPath = $alvo
    $a.Arguments = $argumentos
    $a.WindowStyle = $janela  # 7: minimizada
    $a.Save()
    $a.FullName
}
$ligar = Atalho 'Startup' 'Pauta (ligado)' "$env:SystemRoot\System32\wsl.exe" "-d $distro --exec $casa/pauta/pauta servir --tudo" 7
Atalho 'Desktop' 'Pauta' "$env:SystemRoot\explorer.exe" 'http://localhost:8000' 1 | Out-Null

Passo 'Ligando'
Start-Process $ligar
$no_ar = $false
foreach ($i in 1..30) {
    try { Invoke-WebRequest 'http://localhost:8000/saude' -UseBasicParsing -TimeoutSec 3 | Out-Null; $no_ar = $true; break }
    catch { Start-Sleep -Seconds 2 }
}
if (-not $no_ar) { Parar 'O Pauta não respondeu. Veja a janela dele, minimizada na barra de tarefas.' }

$convite = (& wsl.exe -d $distro --exec bash -c 'cat ~/pauta/.convite 2>/dev/null; rm -f ~/pauta/.convite' | Select-String 'http\S+' | Select-Object -First 1)
if ($convite) { Start-Process $convite.Matches[0].Value } else { Start-Process 'http://localhost:8000' }

& wsl.exe -d $distro --exec "$casa/pauta/pauta" conferir

Write-Host "`nPronto. O Pauta liga junto com o Windows, numa janela minimizada: não a feche."
Write-Host 'Para abrir, use o atalho Pauta na área de trabalho.'
Write-Host "Cópias de segurança: $copias"
Write-Host 'Para o Pauta não ligar mais sozinho: Win+R, digite shell:startup e apague o atalho.'
