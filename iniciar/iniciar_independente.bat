@echo off
setlocal
title BRAINNET - Supervisor independente
rem Abra este arquivo pelo Explorer ou Win+R, nao no terminal integrado.
powershell.exe -NoProfile -File "%~dp0supervisao_local.ps1" -GerenciarServicos
set "RESULT=%ERRORLEVEL%"
echo Supervisor encerrado. Codigo: %RESULT%
pause
exit /b %RESULT%
