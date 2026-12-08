param(
    [string]$OutputDirectory = (Join-Path (Split-Path -Parent $PSScriptRoot) 'submission')
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectName = 'Cehpoint-Multilingual-Helpdesk'
$outputRoot = [System.IO.Path]::GetFullPath($OutputDirectory)
$version = (Get-Content -LiteralPath (Join-Path $projectRoot 'VERSION') -Raw).Trim()
$archivePath = Join-Path $outputRoot "$projectName-v$version.zip"
if (Test-Path -LiteralPath $archivePath) {
    throw "Release archive already exists: $archivePath. Choose a new output directory or version."
}

New-Item -ItemType Directory -Force -Path $outputRoot | Out-Null
$stageParent = Join-Path $projectRoot (".release-stage-" + [guid]::NewGuid().ToString('N'))
$stageProject = Join-Path $stageParent $projectName
$verifyPath = Join-Path $stageParent 'verify-extract'
$projectRootPrefix = [System.IO.Path]::GetFullPath($projectRoot).TrimEnd('\') + '\'
New-Item -ItemType Directory -Path $stageProject | Out-Null

$includedRootFiles = @(
    '.gitignore', '.env.example', 'README.md', 'CHANGELOG.md', 'VERSION', 'requirements.txt',
    'ASSESSMENT_REQUIREMENTS.md', 'ASSESSMENT_COMPLETION_REPORT.md', 'REPLY_DRAFT_VALIDATION_REPORT.md'
)
foreach ($name in $includedRootFiles) {
    $source = Join-Path $projectRoot $name
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Missing release file: $name" }
    Copy-Item -LiteralPath $source -Destination (Join-Path $stageProject $name)
}

$allowedExtensions = @('.py', '.html', '.css', '.js', '.toml', '.jsonl', '.md', '.ps1')
$rootNames = @('app', 'config', 'data', 'tests', 'scripts', 'artifacts')
foreach ($file in Get-ChildItem -LiteralPath $projectRoot -Recurse -File -Force) {
    $relative = $file.FullName.Substring($projectRootPrefix.Length)
    $parts = $relative -split '[\\/]'
    if ($parts.Count -lt 2 -or $parts[0] -notin $rootNames) { continue }
    if ($parts | Where-Object { $_ -in @('__pycache__', '.pytest_cache', '.venv', 'venv', 'release', 'submission', '.git') }) { continue }
    if ($relative -match '\.(pyc|pyo|sqlite3?|db|log)$' -or $file.Name -eq '.env') { continue }
    if ($parts[0] -eq 'data' -and $relative -ne 'data\synthetic_tickets.jsonl' -and $relative -ne 'data/synthetic_tickets.jsonl') { continue }
    if ($parts[0] -eq 'artifacts' -and $relative -ne 'artifacts\accuracy_report.md' -and $relative -ne 'artifacts/accuracy_report.md') { continue }
    if ($file.Extension -notin $allowedExtensions) { continue }
    $destination = Join-Path $stageProject $relative
    $destinationDirectory = Split-Path -Parent $destination
    New-Item -ItemType Directory -Force -Path $destinationDirectory | Out-Null
    Copy-Item -LiteralPath $file.FullName -Destination $destination
}

$releasePython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $releasePython)) { $releasePython = 'python' }
& $releasePython (Join-Path $PSScriptRoot 'archive_release.py') --source $stageProject --archive $archivePath --project-name $projectName
if ($LASTEXITCODE -ne 0) { throw 'Archive creation/extraction verification failed.' }

$resolvedProjectPrefix = [System.IO.Path]::GetFullPath($projectRoot).TrimEnd('\') + '\'
$resolvedStage = [System.IO.Path]::GetFullPath($stageParent)
if (-not $resolvedStage.StartsWith($resolvedProjectPrefix, [System.StringComparison]::OrdinalIgnoreCase) -or
    (Split-Path -Leaf $resolvedStage) -notlike '.release-stage-*') {
    throw "Refusing to remove staging outside the project release staging directory: $resolvedStage"
}
Remove-Item -LiteralPath $resolvedStage -Recurse -Force
Get-Item -LiteralPath $archivePath | Select-Object FullName, Length

