@echo off
chcp 65001 > nul
title Hortifruti - Restaurar Backup
cd /d "%~dp0"

set "ARQUIVO=%~1"
if not defined ARQUIVO set /p "ARQUIVO=Arraste o arquivo de backup para esta janela e tecle Enter: "
if not defined ARQUIVO exit /b 1
set "ARQUIVO=%ARQUIVO:"=%"

if not exist "%ARQUIVO%" (
    echo [ERRO] Arquivo nao encontrado.
    pause
    exit /b 1
)

findstr /c:"PostgreSQL database dump complete" "%ARQUIVO%" >nul
if errorlevel 1 (
    echo [ERRO] Este arquivo esta vazio ou incompleto. Nada foi alterado.
    pause
    exit /b 1
)

echo.
echo ATENCAO: todos os dados atuais serao substituidos pelos do backup.
echo Vendas feitas depois dele serao perdidas.
set /p "CONFIRMA=Digite SIM para continuar: "
if /i not "%CONFIRMA%"=="SIM" exit /b 0

if not exist "backups" mkdir backups
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmmss"') do set TIMESTAMP=%%I

docker compose stop backend
echo Guardando uma copia dos dados atuais...
docker compose exec -T db pg_dump -U hortifruti hortifruti > "backups\antes_de_restaurar_%TIMESTAMP%.sql"
if errorlevel 1 (
    echo [ERRO] Nao foi possivel copiar os dados atuais. Nada foi alterado.
    docker compose start backend
    pause
    exit /b 1
)

echo Restaurando...
docker compose exec -T db psql -U hortifruti -d hortifruti -v ON_ERROR_STOP=1 --single-transaction -q -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" -f - < "%ARQUIVO%" > nul
set ERRO=%errorlevel%
docker compose start backend

echo.
if "%ERRO%"=="0" (
    echo BACKUP RESTAURADO.
) else (
    echo [ERRO] A restauracao falhou e os dados ficaram como estavam.
)
pause
