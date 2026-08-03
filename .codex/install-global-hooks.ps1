param(
    [string]$Destination = (Join-Path $env:USERPROFILE ".codex\hooks.json")
)

if (Test-Path -LiteralPath $Destination) {
    throw "Global hook configuration already exists: $Destination"
}

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "AgentDeck virtual environment is missing: $python"
}

$configuration = Get-Content -LiteralPath (Join-Path $PSScriptRoot "hooks.example.json") -Raw |
    ConvertFrom-Json
$command = "powershell -NoProfile -Command '& `"$python`" -m agentdeck_bridge.hook'"
foreach ($event in $configuration.hooks.PSObject.Properties) {
    foreach ($group in $event.Value) {
        foreach ($handler in $group.hooks) {
            $handler.commandWindows = $command
        }
    }
}
$configuration.description = "Forward Codex lifecycle events from every local project to AgentDeck."

$directory = Split-Path -Parent $Destination
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$configuration | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $Destination -Encoding utf8
Write-Output "Created global AgentDeck hooks: $Destination"
