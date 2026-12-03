<#
.SYNOPSIS
    Descarga los modelos locales de Ollama en el volumen persistente ollama_data
    antes de ejecutar el laboratorio completamente aislado (llm_lab_net internal: true).
#>

$ErrorActionPreference = "Stop"

$RootDir = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Push-Location $RootDir

try {
    Write-Host "[1/4] Levantando Ollama con acceso temporal de descarga..." -ForegroundColor Cyan
    docker compose -f docker-compose.yml -f docker-compose.bootstrap.yml up -d ollama

    Write-Host "[2/4] Esperando a que el demonio Ollama responda..." -ForegroundColor Cyan
    Start-Sleep -Seconds 5

    $Models = @(
        "nomic-embed-text",
        "llama3.2:3b",
        "mistral:7b-instruct-q4_K_M"
    )

    foreach ($Model in $Models) {
        Write-Host "[3/4] Descargando modelo: $Model ..." -ForegroundColor Yellow
        docker exec ucab-ollama ollama pull $Model
    }

    Write-Host "[4/4] Deteniendo modo bootstrap para volver al entorno 100% offline..." -ForegroundColor Cyan
    docker compose -f docker-compose.yml -f docker-compose.bootstrap.yml stop ollama

    Write-Host "`n[OK] Modelos listos en ollama_data. Ahora ejecuta: docker compose up -d --build" -ForegroundColor Green
}
finally {
    Pop-Location
}
