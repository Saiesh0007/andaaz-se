# Start Andaaz Se at http://localhost:8000
# Run from the project folder:  .\run.ps1
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) {
    Write-Host "Run .\setup.ps1 first." -ForegroundColor Red
    exit 1
}

# Make sure the Ollama server is up (the desktop app usually starts it).
try { Invoke-RestMethod http://localhost:11434/api/tags -TimeoutSec 3 | Out-Null }
catch {
    Write-Host "Starting Ollama..."
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
}

$env:PYTHONIOENCODING = "utf-8"
Write-Host "Andaaz Se is starting. Open http://localhost:8000 in Chrome or Edge. Press Ctrl+C to stop." -ForegroundColor Green
# Open the browser once the server answers (uvicorn takes a few seconds to start).
Start-Job {
    for ($i = 0; $i -lt 30; $i++) {
        try { Invoke-WebRequest http://localhost:8000/api/health -UseBasicParsing -TimeoutSec 2 | Out-Null; break }
        catch { Start-Sleep -Seconds 1 }
    }
    Start-Process "http://localhost:8000"
} | Out-Null
.\.venv\Scripts\python -m uvicorn app.server:app --port 8000
