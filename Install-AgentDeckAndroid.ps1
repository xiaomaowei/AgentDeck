$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot
$sdkPath = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$adbPath = Join-Path $sdkPath "platform-tools\adb.exe"
$javaHomePath = "C:\Program Files\Android\Android Studio\jbr"

if (-not (Test-Path -LiteralPath $adbPath)) {
    throw "找不到 Android SDK platform-tools：$adbPath"
}
if (-not (Test-Path -LiteralPath (Join-Path $javaHomePath "bin\java.exe"))) {
    throw "找不到 Android Studio JBR：$javaHomePath"
}

$env:ANDROID_HOME = $sdkPath
$env:JAVA_HOME = $javaHomePath
Push-Location ".\android-app"
try {
    & ".\gradlew.bat" testDebugUnitTest assembleDebug lintDebug
    if ($LASTEXITCODE -ne 0) { throw "Android build failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}

& $adbPath start-server | Out-Null
& $adbPath install -r ".\android-app\app\build\outputs\apk\debug\app-debug.apk"
if ($LASTEXITCODE -ne 0) { throw "APK installation failed with exit code $LASTEXITCODE" }
& ".\scripts\Watch-AgentDeckAndroidReverse.ps1"
& $adbPath shell am force-stop com.agentdeck.mobile
& $adbPath shell monkey -p com.agentdeck.mobile -c android.intent.category.LAUNCHER 1 | Out-Null

Write-Host "AgentDeck 已安裝並在 Android 裝置上啟動。"
