# Deixa este Windows lendo o diário todo dia, às 8h, e entregando ao Pauta do escritório.
# Não pede senha de administrador. O endereço abaixo é pessoal: não mande este texto a ninguém.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch { }
$pauta = '__PAUTA__'
$tarefa = 'Pauta - ler o diário'
$pasta = Join-Path $env:LOCALAPPDATA 'Pauta'

function Achar-Python {
    # o "python" da Loja do Windows é só um atalho para a loja: não serve
    $certos = @(Get-Command py.exe, python.exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch 'WindowsApps' } | ForEach-Object { $_.Source })
    $certos += @(Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe') -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    foreach ($p in $certos) {
        $onde = & $p -c 'import sys; print(sys.executable if sys.version_info >= (3, 9) else str())' 2>$null
        if ($LASTEXITCODE -eq 0 -and $onde) { return "$onde".Trim() }
    }
}

$python = Achar-Python
if (-not $python) {
    Write-Host 'Instalando o Python...'
    if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
        & winget.exe install --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
    }
    $python = Achar-Python
}
if (-not $python) { throw 'Não consegui instalar o Python. Instale por python.org e repita este comando.' }

New-Item -ItemType Directory -Force -Path $pasta | Out-Null
$programa = Join-Path $pasta 'coletor.py'
Invoke-WebRequest -UseBasicParsing "$pauta/coletor.py" -OutFile $programa

# pythonw roda sem abrir janela preta todo dia
$semJanela = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
if (-not (Test-Path $semJanela)) { $semJanela = $python }
$acao = New-ScheduledTaskAction -Execute $semJanela -Argument "`"$programa`""
$horas = @((New-ScheduledTaskTrigger -Daily -At '08:00'), (New-ScheduledTaskTrigger -Daily -At '13:00'))
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName $tarefa -Action $acao -Trigger $horas -Settings $ajustes -Force | Out-Null

Write-Host 'Lendo agora pela primeira vez. Pode levar alguns minutos.'
$env:PYTHONIOENCODING = 'utf-8'
& $python $programa
if ($LASTEXITCODE -eq 0) {
    Write-Host "`nPronto. Este computador lê o diário todo dia às 8h e às 13h; desligado nessa hora, lê quando ligar." -ForegroundColor Green
} else {
    Write-Host "`nA leitura de agora falhou, mas ficou marcada para todo dia às 8h e às 13h. O motivo está acima e no Pauta." -ForegroundColor Yellow
}
Write-Host "Para desligar: Unregister-ScheduledTask -TaskName '$tarefa'"
