# Ensaio do computador que lê o diário: o comando que a pessoa cola, a tarefa de todo dia e a entrega.
# Roda no Windows PowerShell 5.1 do CI, numa máquina descartável: cria uma tarefa agendada de verdade.
$ErrorActionPreference = 'Stop'
$casa = 'http://127.0.0.1:8765'
$python = (Get-Command python.exe).Source
$servidor = Start-Process $python -ArgumentList "`"$(Join-Path $PSScriptRoot 'pauta_de_mentira.py')`"", '8765' -PassThru -WindowStyle Hidden
function Conferir($ok, $o_que) { if (-not $ok) { throw "FALHOU: $o_que" }; Write-Host "ok: $o_que" }
function Entregas { (Invoke-RestMethod "$casa/contas").entregar }

try {
    foreach ($i in 1..20) { try { $null = Entregas; break } catch { Start-Sleep 1 } }
    # igual ao de `captura.comando`
    cmd /c "powershell -NoProfile -ExecutionPolicy Bypass -Command `"Invoke-RestMethod '$casa/diario/x/instalar.ps1' | Invoke-Expression`""
    Conferir ($LASTEXITCODE -eq 0) 'o comando termina sem erro'
    Conferir ((Entregas) -eq 1) 'lê e entrega na hora'
    $tarefa = Get-ScheduledTask | Where-Object { $_.TaskName -like 'Pauta - ler o di*rio' }
    Conferir ($tarefa.TaskName -ceq 'Pauta - ler o diário') 'a tarefa tem o nome certo, com acento'
    Conferir (@($tarefa.Triggers).Count -eq 2 -and $tarefa.Settings.StartWhenAvailable) 'todo dia, e quando ligar se perdeu a hora'
    $tarefa | Start-ScheduledTask
    foreach ($i in 1..40) { if ((Entregas) -ge 2) { break }; Start-Sleep 1 }
    $tarefa | Get-ScheduledTaskInfo | Format-List LastTaskResult, LastRunTime
    Conferir ((Entregas) -eq 2) 'a tarefa agendada lê e entrega sozinha'
    Conferir ((Invoke-RestMethod "$casa/contas").falhou -eq 0) 'nenhuma falha anotada'
    $tarefa | Unregister-ScheduledTask -Confirm:$false
} finally { Stop-Process -Id $servidor.Id -ErrorAction SilentlyContinue }
exit 0
