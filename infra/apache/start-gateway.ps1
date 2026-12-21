# Starts the EarthScape production-style stack on one Windows machine:
#   two FastAPI instances (api-1 :8000, api-2 :8001) behind the Apache gateway (HTTPS :8443, HTTP :8080 -> HTTPS).
# Requires: XAMPP's Apache (C:\xampp\apache) or any Apache 2.4 with mod_ssl, mod_proxy_balancer, mod_proxy_hcheck,
# mod_proxy_wstunnel; MongoDB; and `npm run build` in frontend/ (the gateway serves frontend/dist).
# Usage:  powershell -ExecutionPolicy Bypass -File infra\apache\start-gateway.ps1 [-ApacheRoot C:\xampp\apache] [-Stop]
param([string]$ApacheRoot = "C:\xampp\apache", [switch]$Stop)
$ErrorActionPreference = "Continue"  # native tools (openssl, httpd -t) write progress to stderr
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path -replace '\\', '/'
$Conf = "$Root/infra/apache/earthscape-gateway.conf"
$Httpd = Join-Path $ApacheRoot "bin\httpd.exe"
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"

function Stop-Port($port) { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } }

if ($Stop) {
    $pidFile = "$Root/infra/apache/logs/httpd.pid"
    if (Test-Path $pidFile) { Stop-Process -Id (Get-Content $pidFile) -Force -ErrorAction SilentlyContinue }
    8443, 8080, 8000, 8001 | ForEach-Object { Stop-Port $_ }
    Write-Host "Gateway and backend instances stopped."; exit 0
}

# 1. Self-signed certificate for localhost (development). Use a CA-issued certificate in production.
$Certs = "$Root/infra/apache/certs"
New-Item -ItemType Directory -Force $Certs, "$Root/infra/apache/logs" | Out-Null
if (-not (Test-Path "$Certs/localhost.crt")) {
    & (Join-Path $ApacheRoot "bin\openssl.exe") req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=localhost" `
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" -addext "basicConstraints=critical,CA:FALSE" `
        -addext "keyUsage=critical,digitalSignature,keyEncipherment" -addext "extendedKeyUsage=serverAuth" -keyout "$Certs/localhost.key" -out "$Certs/localhost.crt" `
        -config (Join-Path $ApacheRoot "conf\openssl.cnf") 2>&1 | Out-Null
    Write-Host "Created self-signed certificate $Certs/localhost.crt"
}

# 2. Backend instances. Each has its own name and URL; they elect a leader through MongoDB.
foreach ($i in @(@{name = "api-1"; port = 8000 }, @{name = "api-2"; port = 8001 })) {
    Stop-Port $i.port
    $env:INSTANCE_NAME = $i.name
    $env:INSTANCE_URL = "http://127.0.0.1:$($i.port)"
    $env:COOKIE_SECURE = "true"
    $log = "$Root/backend/var/$($i.name).log"
    Start-Process -FilePath $Py -WorkingDirectory "$Root/backend" -WindowStyle Hidden `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $i.port, "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1", "--no-server-header" `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    Write-Host "Started backend $($i.name) on :$($i.port)"
}
Remove-Item Env:INSTANCE_NAME, Env:INSTANCE_URL, Env:COOKIE_SECURE -ErrorAction SilentlyContinue

# 3. Apache gateway (stand-alone process with this project's configuration).
$test = & $Httpd -d $ApacheRoot -f $Conf -C "Define APACHE_ROOT $($ApacheRoot -replace '\\','/')" -C "Define ES_ROOT $Root" -t 2>&1
Write-Host ($test -join "`n")
if ($LASTEXITCODE -ne 0) { throw "Apache configuration test failed" }
Stop-Port 8443; Stop-Port 8080
Start-Process -FilePath $Httpd -WindowStyle Hidden -ArgumentList "-d", $ApacheRoot, "-f", $Conf, "-C", "`"Define APACHE_ROOT $($ApacheRoot -replace '\\','/')`"", "-C", "`"Define ES_ROOT $Root`""
Write-Host "Apache gateway: https://localhost:8443  (balancer status: https://localhost:8443/balancer-manager)"
