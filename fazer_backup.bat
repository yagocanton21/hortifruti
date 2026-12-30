@echo off
title Hortifruti - Backup do Banco de Dados

echo ===================================================
echo         HORTIFRUTI - BACKUP DE SEGURANCA
echo ===================================================
echo.

cd /d "%~dp0"
if not exist "backups" mkdir backups

rem Data e hora pelo PowerShell (o wmic nao existe mais no Windows 11 atual).
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmmss"') do set TIMESTAMP=%%I

set ARQUIVO=backups\backup_hortifruti_%TIMESTAMP%.sql

echo Gerando copia de seguranca em: %ARQUIVO%...
docker compose exec -T db pg_dump -U hortifruti hortifruti > "%ARQUIVO%"

if %errorlevel% neq 0 (
    echo.
    echo [ERRO] Falha ao gerar o arquivo de backup!
    pause
    exit /b 1
)

echo.
echo ===================================================
echo      BACKUP REALIZADO COM SUCESSO!
echo ===================================================
echo Arquivo salvo em: %ARQUIVO%
echo.
echo Guarde este arquivo em um pendrive ou local seguro.
echo.
pause
