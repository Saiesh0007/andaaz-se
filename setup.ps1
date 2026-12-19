# One-time setup: Python environment, packages and the local model.
# Run from the project folder:  .\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama is not installed. Get it free from https://ollama.com/download, then run this again." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path .venv)) {
    Write-Host "Creating Python environment..."
    python -m venv .venv
}
Write-Host "Installing packages (Strands Agents, FastAPI)..."
.\.venv\Scripts\python -m pip install --quiet --upgrade pip
.\.venv\Scripts\python -m pip install --quiet -r requirements.txt

$model = if ($env:ANDAAZ_MODEL) { $env:ANDAAZ_MODEL } else { "qwen2.5:3b" }
Write-Host "Downloading the model $model (about 2 GB, once)..."
ollama pull $model

Write-Host "`nSetup done. Start the app with:  .\run.ps1" -ForegroundColor Green
