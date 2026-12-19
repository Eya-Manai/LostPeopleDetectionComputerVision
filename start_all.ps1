$root = $PSScriptRoot
$venv = Join-Path $root ".venv\Scripts\Activate.ps1"

function Open-Window($title, $cmd) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command",
        "`$host.UI.RawUI.WindowTitle='$title'; Set-Location '$root'; & '$venv'; $cmd"
}

docker compose up -d                                  # PostgreSQL + Redis
Open-Window "1 recognition" "uvicorn app:app --app-dir services\recognition --port 8001"
Start-Sleep -Seconds 8                                # let the AI model load first
Open-Window "2 api"          "uvicorn app.main:app --app-dir services\api --port 8000"
Open-Window "3 matcher"      "python services\matcher\matcher.py"
Open-Window "4 notifier"     "python services\notifier\notifier.py"
Open-Window "5 video-worker" "`$env:MODE='jobs'; python services\camera_worker\worker.py"
Open-Window "6 dashboard"    "Set-Location dashboard; npm run dev"
Write-Host "Started. Dashboard: http://localhost:5173   API docs: http://localhost:8000/docs"