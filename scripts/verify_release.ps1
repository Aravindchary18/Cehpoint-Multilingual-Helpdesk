param(
    [Parameter(Mandatory = $true)]
    [string]$ArchivePath,
    [string]$WorkingRoot = $env:RUNNER_TEMP
)

$ErrorActionPreference = 'Stop'
$archive = Get-Item -LiteralPath $ArchivePath
$extractRoot = Join-Path $WorkingRoot 'cehpoint-clean-release-install'
if (Test-Path -LiteralPath $extractRoot) {
    Remove-Item -LiteralPath $extractRoot -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $extractRoot | Out-Null
Expand-Archive -LiteralPath $archive.FullName -DestinationPath $extractRoot
$project = Join-Path $extractRoot 'Cehpoint-Multilingual-Helpdesk'
if (-not (Test-Path -LiteralPath (Join-Path $project 'README.md'))) {
    throw 'The extracted release does not contain its project README.'
}

Push-Location $project
$server = $null
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install.ps1
    if ($LASTEXITCODE -ne 0) { throw 'The README install script failed.' }

    $python = Join-Path $project '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'The clean install did not create its virtual environment.' }

    & $python -m compileall -q app scripts tests
    if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed in the extracted release.' }

    & $python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw 'The extracted release test suite failed.' }

    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'The extracted release has inconsistent dependencies.' }

    $dotenv = @{}
    foreach ($line in Get-Content -LiteralPath '.env') {
        $parts = $line -split '=', 2
        if ($parts.Count -eq 2 -and -not $parts[0].Trim().StartsWith('#')) {
            $dotenv[$parts[0].Trim()] = $parts[1].Trim()
        }
    }
    if (-not $dotenv['DEMO_AGENT_USERNAME'] -or -not $dotenv['DEMO_AGENT_PASSWORD']) {
        throw 'The installer did not generate the initial agent credentials.'
    }

    # Exercise the existing-.env migration used by a candidate who already has qwen3:4b locally.
    $envPath = Join-Path $project '.env'
    $envText = [System.IO.File]::ReadAllText($envPath)
    $envText = [regex]::Replace($envText, '(?m)^LLM_MODEL=.*$', 'LLM_MODEL=qwen3:4b-instruct')
    [System.IO.File]::WriteAllText($envPath, $envText, (New-Object System.Text.UTF8Encoding($false)))

    $ollamaStubDir = Join-Path $WorkingRoot 'ollama-migration-test'
    New-Item -ItemType Directory -Force -Path $ollamaStubDir | Out-Null
    $ollamaStub = Join-Path $ollamaStubDir 'ollama.cmd'
    @'
@echo off
if "%1"=="list" (
  echo NAME ID SIZE MODIFIED
  echo qwen3:4b 123 2.5GB 1 hour ago
  exit /b 0
)
exit /b 1
'@ | Set-Content -LiteralPath $ollamaStub -Encoding ASCII
    $originalPath = $env:PATH
    try {
        $env:PATH = "$ollamaStubDir;$originalPath"
        & powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install.ps1
        if ($LASTEXITCODE -ne 0) { throw 'The installer failed while testing existing .env model migration.' }
    }
    finally {
        $env:PATH = $originalPath
    }
    $migratedEnvText = [System.IO.File]::ReadAllText($envPath)
    if ($migratedEnvText -notmatch '(?m)^LLM_MODEL=qwen3:4b\s*$') {
        throw 'The installer did not migrate the old default to the qwen3:4b model already present on the machine.'
    }
    if ($migratedEnvText -match '(?m)^LLM_MODEL=qwen3:4b-instruct\s*$') {
        throw 'The old, unavailable qwen3:4b-instruct default remains after migration.'
    }
    Write-Output 'OLLAMA_CONFIG_MIGRATION_PASS: Existing .env was migrated to the installed qwen3:4b model without replacing other settings.'

    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()

    # Exercise the existing-.env migration used by a candidate who already has qwen3:4b locally.
    $envPath = Join-Path $project '.env'
    $envText = [System.IO.File]::ReadAllText($envPath)
    $envText = [regex]::Replace($envText, '(?m)^LLM_MODEL=.*    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()

    $env:DATABASE_PATH = Join-Path $WorkingRoot 'cehpoint-clean-release.sqlite3'
    $env:APP_SECRET_KEY = 'ci-only-cehpoint-clean-release-secret-0123456789'
    $env:COOKIE_SECURE = 'false'
    $env:PUBLIC_RATE_LIMIT = '500'
    $stdout = Join-Path $WorkingRoot 'cehpoint-clean-release-stdout.log'
    $stderr = Join-Path $WorkingRoot 'cehpoint-clean-release-stderr.log'
    $server = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port") -WorkingDirectory $project -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $baseUrl = "http://127.0.0.1:$port"
    $ready = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        if ($server.HasExited) {
            $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
            throw "The clean-install server exited early. $diagnostics"
        }
        try {
            $health = Invoke-RestMethod -Uri "$baseUrl/health" -TimeoutSec 5
            if ($health.status -eq 'ok' -and $health.sample_tickets -eq 600) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $ready) {
        $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
        throw "Clean-install health check failed or 600 samples were not loaded. $diagnostics"
    }

    $homePage = Invoke-WebRequest -Uri "$baseUrl/" -UseBasicParsing -TimeoutSec 10
    if ($homePage.StatusCode -ne 200) { throw 'The public helpdesk page did not return HTTP 200.' }

    $ticketBody = @{
        customer_name = 'CI Reviewer'
        customer_email = 'reviewer@example.test'
        subject = 'Invoice help'
        body = 'I need help with my invoice.'
    } | ConvertTo-Json -Compress
    $ticket = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/tickets/import" -ContentType 'application/json' -Body $ticketBody -TimeoutSec 10
    if (-not $ticket.ticket_number) { throw 'JSON ticket intake did not return a ticket number.' }

    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    Invoke-WebRequest -Method Post -Uri "$baseUrl/login" -UseBasicParsing -Body @{ username = $dotenv['DEMO_AGENT_USERNAME']; password = $dotenv['DEMO_AGENT_PASSWORD'] } -WebSession $session -MaximumRedirection 5 -TimeoutSec 10 | Out-Null
    $workspace = Invoke-WebRequest -Uri "$baseUrl/agent" -UseBasicParsing -WebSession $session -TimeoutSec 10
    if ($workspace.StatusCode -ne 200) { throw 'The agent workspace did not return HTTP 200 after login.' }

    Write-Output "CLEAN_INSTALL_PASS: ZIP extracted; README installer created the environment; compile, tests and pip check passed; 600 samples loaded; public page, JSON import, agent login and workspace passed. Ticket: $($ticket.ticket_number)."
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
    Pop-Location
}
, 'LLM_MODEL=qwen3:4b-instruct')
    [System.IO.File]::WriteAllText($envPath, $envText, (New-Object System.Text.UTF8Encoding($false)))

    $ollamaStubDir = Join-Path $WorkingRoot 'ollama-migration-test'
    New-Item -ItemType Directory -Force -Path $ollamaStubDir | Out-Null
    $ollamaStub = Join-Path $ollamaStubDir 'ollama.cmd'
    @'
@echo off
if "%1"=="list" (
  echo NAME ID SIZE MODIFIED
  echo qwen3:4b 123 2.5GB 1 hour ago
  exit /b 0
)
exit /b 1
'@ | Set-Content -LiteralPath $ollamaStub -Encoding ASCII
    $originalPath = $env:PATH
    try {
        $env:PATH = "$ollamaStubDir;$originalPath"
        & powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install.ps1
        if ($LASTEXITCODE -ne 0) { throw 'The installer failed while testing existing .env model migration.' }
    }
    finally {
        $env:PATH = $originalPath
    }
    $migratedEnvText = [System.IO.File]::ReadAllText($envPath)
    if ($migratedEnvText -notmatch '(?m)^LLM_MODEL=qwen3:4b\s*    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()

    $env:DATABASE_PATH = Join-Path $WorkingRoot 'cehpoint-clean-release.sqlite3'
    $env:APP_SECRET_KEY = 'ci-only-cehpoint-clean-release-secret-0123456789'
    $env:COOKIE_SECURE = 'false'
    $env:PUBLIC_RATE_LIMIT = '500'
    $stdout = Join-Path $WorkingRoot 'cehpoint-clean-release-stdout.log'
    $stderr = Join-Path $WorkingRoot 'cehpoint-clean-release-stderr.log'
    $server = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port") -WorkingDirectory $project -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $baseUrl = "http://127.0.0.1:$port"
    $ready = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        if ($server.HasExited) {
            $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
            throw "The clean-install server exited early. $diagnostics"
        }
        try {
            $health = Invoke-RestMethod -Uri "$baseUrl/health" -TimeoutSec 5
            if ($health.status -eq 'ok' -and $health.sample_tickets -eq 600) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $ready) {
        $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
        throw "Clean-install health check failed or 600 samples were not loaded. $diagnostics"
    }

    $homePage = Invoke-WebRequest -Uri "$baseUrl/" -UseBasicParsing -TimeoutSec 10
    if ($homePage.StatusCode -ne 200) { throw 'The public helpdesk page did not return HTTP 200.' }

    $ticketBody = @{
        customer_name = 'CI Reviewer'
        customer_email = 'reviewer@example.test'
        subject = 'Invoice help'
        body = 'I need help with my invoice.'
    } | ConvertTo-Json -Compress
    $ticket = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/tickets/import" -ContentType 'application/json' -Body $ticketBody -TimeoutSec 10
    if (-not $ticket.ticket_number) { throw 'JSON ticket intake did not return a ticket number.' }

    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    Invoke-WebRequest -Method Post -Uri "$baseUrl/login" -UseBasicParsing -Body @{ username = $dotenv['DEMO_AGENT_USERNAME']; password = $dotenv['DEMO_AGENT_PASSWORD'] } -WebSession $session -MaximumRedirection 5 -TimeoutSec 10 | Out-Null
    $workspace = Invoke-WebRequest -Uri "$baseUrl/agent" -UseBasicParsing -WebSession $session -TimeoutSec 10
    if ($workspace.StatusCode -ne 200) { throw 'The agent workspace did not return HTTP 200 after login.' }

    Write-Output "CLEAN_INSTALL_PASS: ZIP extracted; README installer created the environment; compile, tests and pip check passed; 600 samples loaded; public page, JSON import, agent login and workspace passed. Ticket: $($ticket.ticket_number)."
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
    Pop-Location
}
) {
        throw 'The installer did not migrate the old default to the qwen3:4b model already present on the machine.'
    }
    if ($migratedEnvText -match '(?m)^LLM_MODEL=qwen3:4b-instruct\s*    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()

    $env:DATABASE_PATH = Join-Path $WorkingRoot 'cehpoint-clean-release.sqlite3'
    $env:APP_SECRET_KEY = 'ci-only-cehpoint-clean-release-secret-0123456789'
    $env:COOKIE_SECURE = 'false'
    $env:PUBLIC_RATE_LIMIT = '500'
    $stdout = Join-Path $WorkingRoot 'cehpoint-clean-release-stdout.log'
    $stderr = Join-Path $WorkingRoot 'cehpoint-clean-release-stderr.log'
    $server = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port") -WorkingDirectory $project -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $baseUrl = "http://127.0.0.1:$port"
    $ready = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        if ($server.HasExited) {
            $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
            throw "The clean-install server exited early. $diagnostics"
        }
        try {
            $health = Invoke-RestMethod -Uri "$baseUrl/health" -TimeoutSec 5
            if ($health.status -eq 'ok' -and $health.sample_tickets -eq 600) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $ready) {
        $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
        throw "Clean-install health check failed or 600 samples were not loaded. $diagnostics"
    }

    $homePage = Invoke-WebRequest -Uri "$baseUrl/" -UseBasicParsing -TimeoutSec 10
    if ($homePage.StatusCode -ne 200) { throw 'The public helpdesk page did not return HTTP 200.' }

    $ticketBody = @{
        customer_name = 'CI Reviewer'
        customer_email = 'reviewer@example.test'
        subject = 'Invoice help'
        body = 'I need help with my invoice.'
    } | ConvertTo-Json -Compress
    $ticket = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/tickets/import" -ContentType 'application/json' -Body $ticketBody -TimeoutSec 10
    if (-not $ticket.ticket_number) { throw 'JSON ticket intake did not return a ticket number.' }

    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    Invoke-WebRequest -Method Post -Uri "$baseUrl/login" -UseBasicParsing -Body @{ username = $dotenv['DEMO_AGENT_USERNAME']; password = $dotenv['DEMO_AGENT_PASSWORD'] } -WebSession $session -MaximumRedirection 5 -TimeoutSec 10 | Out-Null
    $workspace = Invoke-WebRequest -Uri "$baseUrl/agent" -UseBasicParsing -WebSession $session -TimeoutSec 10
    if ($workspace.StatusCode -ne 200) { throw 'The agent workspace did not return HTTP 200 after login.' }

    Write-Output "CLEAN_INSTALL_PASS: ZIP extracted; README installer created the environment; compile, tests and pip check passed; 600 samples loaded; public page, JSON import, agent login and workspace passed. Ticket: $($ticket.ticket_number)."
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
    Pop-Location
}
) {
        throw 'The old, unavailable qwen3:4b-instruct default remains after migration.'
    }
    Write-Output 'OLLAMA_CONFIG_MIGRATION_PASS: Existing .env was migrated to the installed qwen3:4b model without replacing other settings.'

    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()

    $env:DATABASE_PATH = Join-Path $WorkingRoot 'cehpoint-clean-release.sqlite3'
    $env:APP_SECRET_KEY = 'ci-only-cehpoint-clean-release-secret-0123456789'
    $env:COOKIE_SECURE = 'false'
    $env:PUBLIC_RATE_LIMIT = '500'
    $stdout = Join-Path $WorkingRoot 'cehpoint-clean-release-stdout.log'
    $stderr = Join-Path $WorkingRoot 'cehpoint-clean-release-stderr.log'
    $server = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port") -WorkingDirectory $project -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $baseUrl = "http://127.0.0.1:$port"
    $ready = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        if ($server.HasExited) {
            $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
            throw "The clean-install server exited early. $diagnostics"
        }
        try {
            $health = Invoke-RestMethod -Uri "$baseUrl/health" -TimeoutSec 5
            if ($health.status -eq 'ok' -and $health.sample_tickets -eq 600) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $ready) {
        $diagnostics = Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
        throw "Clean-install health check failed or 600 samples were not loaded. $diagnostics"
    }

    $homePage = Invoke-WebRequest -Uri "$baseUrl/" -UseBasicParsing -TimeoutSec 10
    if ($homePage.StatusCode -ne 200) { throw 'The public helpdesk page did not return HTTP 200.' }

    $ticketBody = @{
        customer_name = 'CI Reviewer'
        customer_email = 'reviewer@example.test'
        subject = 'Invoice help'
        body = 'I need help with my invoice.'
    } | ConvertTo-Json -Compress
    $ticket = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/tickets/import" -ContentType 'application/json' -Body $ticketBody -TimeoutSec 10
    if (-not $ticket.ticket_number) { throw 'JSON ticket intake did not return a ticket number.' }

    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    Invoke-WebRequest -Method Post -Uri "$baseUrl/login" -UseBasicParsing -Body @{ username = $dotenv['DEMO_AGENT_USERNAME']; password = $dotenv['DEMO_AGENT_PASSWORD'] } -WebSession $session -MaximumRedirection 5 -TimeoutSec 10 | Out-Null
    $workspace = Invoke-WebRequest -Uri "$baseUrl/agent" -UseBasicParsing -WebSession $session -TimeoutSec 10
    if ($workspace.StatusCode -ne 200) { throw 'The agent workspace did not return HTTP 200 after login.' }

    Write-Output "CLEAN_INSTALL_PASS: ZIP extracted; README installer created the environment; compile, tests and pip check passed; 600 samples loaded; public page, JSON import, agent login and workspace passed. Ticket: $($ticket.ticket_number)."
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
    Pop-Location
}
