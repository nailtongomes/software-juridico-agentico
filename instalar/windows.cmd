@echo off
rem Clique duas vezes para instalar ou atualizar o Pauta neste computador.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows.ps1"
echo.
pause
