# Start HEALTHHALO on this computer: powershell -File scripts/start.ps1 [-Port 8765]
param([int]$Port = 8765)
Set-Location (Split-Path $PSScriptRoot)
if (Test-Path .env) {
    foreach ($line in Get-Content .env) {
        if ($line -match '^\s*(HEALTHHALO_\w+)\s*=\s*([^#]*?)\s*(#.*)?$') { [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2]) }
    }
}
uv run python -m healthhalo serve --port $Port
