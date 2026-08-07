$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot
$adbPath = Join-Path $env:LOCALAPPDATA "Android\Sdk\platform-tools\adb.exe"
if (-not (Test-Path -LiteralPath $adbPath)) {
    throw "找不到 Android SDK platform-tools：$adbPath"
}

& $adbPath start-server | Out-Null
$connectedDevices = & $adbPath devices
if (-not ($connectedDevices -match "\sdevice$")) {
    throw "找不到已授權的 Android USB debugging 裝置。請解鎖手機並允許這台電腦。"
}

& ".\scripts\Watch-AgentDeckAndroidReverse.ps1"
& $adbPath shell monkey -p com.agentdeck.mobile -c android.intent.category.LAUNCHER 1 | Out-Null
$env:AGENTDECK_USB_ENABLED = "0"
$watcherPath = Join-Path $PSScriptRoot "scripts\Watch-AgentDeckAndroidReverse.ps1"
$reverseWatcher = Start-Job -ScriptBlock {
    param($scriptPath)
    & $scriptPath -Watch
} -ArgumentList $watcherPath

try {
    & ".\.venv\Scripts\python.exe" -m agentdeck_bridge
} finally {
    Stop-Job -Job $reverseWatcher -ErrorAction SilentlyContinue
    Remove-Job -Job $reverseWatcher -Force -ErrorAction SilentlyContinue
}
