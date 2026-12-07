param([string]$Python, [switch]$InstallVisionModel)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Check-Exit([string]$Step) { if ($LASTEXITCODE -ne 0) { throw "$Step failed (exit $LASTEXITCODE)" } }
if (-not $Python) {
    $candidates = @('.\.venv\Scripts\python.exe')
    if (-not (Test-Path '.venv\Scripts\python.exe') -and (Get-Command py -ErrorAction SilentlyContinue)) {
        $registered = (& py -0p) -join [Environment]::NewLine
        foreach ($version in @('-3.12','-3.11')) {
            if (-not $registered.Contains($version.TrimStart('-'))) { continue }
            $found = & py $version -c "import sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0) { $candidates += $found }
        }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            & $candidate -c "import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])"
            if ($LASTEXITCODE -eq 0) { $Python = $candidate; break }
        }
    }
}
if (-not $Python) { throw 'Install Python 3.12 or 3.11, or pass -Python with its executable path.' }
& $Python -c "import sys;sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])"
Check-Exit 'Python 3.11/3.12 version check'
& node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit((a===22&&b>=12)||a===24||a>=26?0:1)"
Check-Exit 'Node.js 22.12+, 24, or 26+ version check'
if (-not (Test-Path .venv\Scripts\python.exe)) { & $Python -m venv .venv; Check-Exit 'Virtual environment' }
& .\.venv\Scripts\python.exe -m pip install pip==26.3
Check-Exit 'Package installer update'
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Check-Exit 'Backend installation'
& npm.cmd --prefix frontend ci --no-audit --no-fund
Check-Exit 'Frontend installation'
if (-not (Test-Path .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
& npm.cmd --prefix frontend run build
Check-Exit 'Dashboard build'
& .\.venv\Scripts\python.exe -c "from backend.app.catalog import initialize;initialize()"
Check-Exit 'Database initialization'
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    & ollama --version
    if ($InstallVisionModel) { & ollama pull qwen3-vl:2b-instruct; Check-Exit 'Optional model installation' }
} else {
    & .\.venv\Scripts\python.exe -c "from backend.app.vision import diagnostics;s=diagnostics();print('Local Ollama online. Installed models: '+', '.join(s['models']) if s['ollama_running'] else 'Vision is optional. Install Ollama from https://ollama.com/download to use local image inference.')"
}
Write-Host 'Ready. Run .\scripts\start.ps1 and open http://localhost:5173 (or UI_PORT from .env).'

