# ArchGuard AI · one-step installation for Windows (PowerShell 5.1 or 7).
#   .\install.ps1                  full profile (six languages, API, encrypted vault)
#   .\install.ps1 --profile core   Go, TypeScript, Python, Java and contracts only
#   .\install.ps1 --check          check the prerequisites, install nothing
# Everything is installed inside this folder; nothing is installed system-wide and no administrator
# rights are needed. The work is done by tools\install.py; this script only finds Python 3.10+.
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\install.ps1
Set-Location -LiteralPath $PSScriptRoot
$check = "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
# The Python on PATH first (respects an active venv), then the py launcher.
foreach ($candidate in @("python", "py -3", "python3")) {
    $parts = $candidate.Split(" ")
    $exe = $parts[0]
    $rest = @($parts | Select-Object -Skip 1)
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    & $exe @rest -c $check 2>$null
    if ($LASTEXITCODE -eq 0) {
        & $exe @rest tools/install.py @args
        exit $LASTEXITCODE
    }
}
Write-Host "Python 3.10 or newer is required (Python 3.10 veya daha yenisi gerekli)."
Write-Host "  winget install Python.Python.3.13"
Write-Host "Then open a new PowerShell window and run .\install.ps1 again."
exit 1
