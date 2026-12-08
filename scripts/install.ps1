$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Python 3.11 or later is required. Install Python and retry.'
}
$pythonVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$versionParts = $pythonVersion.Split('.') | ForEach-Object { [int]$_ }
if ($versionParts[0] -lt 3 -or ($versionParts[0] -eq 3 -and $versionParts[1] -lt 11)) {
    throw "Python 3.11 or later is required. Found $pythonVersion."
}

$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & python -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the project virtual environment.' }
}
& $venvPython -m pip install --disable-pip-version-check -r (Join-Path $projectRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check the Python package index/network and retry.' }

$envFile = Join-Path $projectRoot '.env'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

if (-not (Test-Path -LiteralPath $envFile)) {
    $secret = & $venvPython -c "import secrets; print(secrets.token_urlsafe(48))"
    $adminPassword = & $venvPython -c "import secrets; print(secrets.token_urlsafe(24))"
    $agentPassword = & $venvPython -c "import secrets; print(secrets.token_urlsafe(24))"
    $contents = Get-Content -LiteralPath (Join-Path $projectRoot '.env.example') -Raw
    $contents = $contents.Replace('APP_SECRET_KEY=replace-with-a-random-secret-before-deployment', "APP_SECRET_KEY=$secret")
    $contents = $contents.Replace('DEMO_ADMIN_PASSWORD=replace-with-a-random-admin-password', "DEMO_ADMIN_PASSWORD=$adminPassword")
    $contents = $contents.Replace('DEMO_AGENT_PASSWORD=replace-with-a-random-agent-password', "DEMO_AGENT_PASSWORD=$agentPassword")
    [System.IO.File]::WriteAllText($envFile, $contents, $utf8NoBom)
    Write-Host 'Created .env with a fresh signing secret and unique initial agent passwords.'
}
else {
    Write-Host 'Keeping the existing .env configuration.'

    # Reuse qwen3:4b when it is already installed locally.
    $ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
    if ($null -ne $ollamaCommand) {
        $installedModelsText = (& ollama list 2>$null | Out-String)
        $ollamaExitCode = $LASTEXITCODE
        $installedModelNames = @(
            $installedModelsText -split '\r?\n' |
                ForEach-Object { ($_ -split '\s+')[0] } |
                Where-Object { $_ -and $_ -ne 'NAME' }
        )
        if ($ollamaExitCode -eq 0 -and ($installedModelNames -contains 'qwen3:4b' -or $installedModelNames -contains 'qwen3:4b:latest')) {
            $envLines = [System.IO.File]::ReadAllLines($envFile)
            $changedModel = $false
            for ($index = 0; $index -lt $envLines.Length; $index++) {
                if ($envLines[$index] -eq 'LLM_MODEL=qwen3:4b-instruct') {
                    $envLines[$index] = 'LLM_MODEL=qwen3:4b'
                    $changedModel = $true
                }
            }
            if ($changedModel) {
                [System.IO.File]::WriteAllLines($envFile, $envLines, $utf8NoBom)
                Write-Host 'Updated the old default to qwen3:4b because that model is already installed locally.'
            }
        }
    }
}

Write-Host ''
Write-Host 'Install complete. Start the helpdesk with:'
Write-Host '  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000'
Write-Host 'Then open http://127.0.0.1:8000'
