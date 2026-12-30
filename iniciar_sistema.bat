@echo off
chcp 65001 > nul
title Hortifruti - Inicializador do Sistema

echo ===================================================
echo             HORTIFRUTI - INICIALIZANDO
echo ===================================================
echo.

docker info >nul 2>&1
if errorlevel 1 (
    echo [ERRO] O Docker Desktop não está rodando!
    echo Por favor, abra o Docker Desktop e tente novamente.
    echo.
    pause
    exit /b 1
)

echo [1/2] Subindo serviços locais (Banco, API e Frente de Caixa)...
echo       As migrações do banco são aplicadas automaticamente.
docker compose up -d --build

echo.
echo [2/2] Abrindo o sistema no navegador...
timeout /t 3 /nobreak >nul
start http://localhost:5173

echo.
echo ===================================================
echo       SISTEMA PRONTO E DISPONÍVEL!
echo ===================================================
echo.
echo  Acesse pelo navegador: http://localhost:5173
echo.
echo  PRIMEIRO ACESSO: usuário "admin".
echo  A senha é a do arquivo .env (ADMIN_SENHA_INICIAL) ou,
echo  se vazio, aparece em: docker compose logs backend
echo.
echo ===================================================
echo  Pressione qualquer tecla para encerrar esta janela.
pause > nul
