# Restarts only the two backend instances (api-1 :8000, api-2 :8001) behind the gateway, e.g. after a code change.
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
foreach ($i in @(@{name = "api-1"; port = 8000 }, @{name = "api-2"; port = 8001 })) {
    Get-NetTCPConnection -LocalPort $i.port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    $env:INSTANCE_NAME = $i.name; $env:INSTANCE_URL = "http://127.0.0.1:$($i.port)"; $env:COOKIE_SECURE = "true"
    Start-Process -FilePath $Py -WorkingDirectory "$Root\backend" -WindowStyle Hidden `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $i.port, "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1", "--no-server-header" `
        -RedirectStandardOutput "$Root\backend\var\$($i.name).log" -RedirectStandardError "$Root\backend\var\$($i.name).log.err"
    Write-Host "Restarted $($i.name) on :$($i.port)"
}
