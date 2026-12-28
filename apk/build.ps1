# Build the debug APK. Toolchain paths are read from environment variables.
# Set JAVA_HOME, ANDROID_HOME and GRADLE_HOME to your local JDK17 / Android SDK / Gradle before running.
$ErrorActionPreference = "Stop"

if (-not $env:JAVA_HOME)    { throw "JAVA_HOME is not set (point to JDK 17)" }
if (-not $env:ANDROID_HOME) { throw "ANDROID_HOME is not set (point to Android SDK)" }
if (-not $env:GRADLE_HOME)  { throw "GRADLE_HOME is not set (point to Gradle 8.1.1)" }

$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH

$proj = Split-Path -Parent $MyInvocation.MyCommand.Path
$gradle = Join-Path $env:GRADLE_HOME "bin\gradle.bat"

& $gradle -p $proj --no-daemon assembleDebug

$apk  = Join-Path $proj "app\build\outputs\apk\debug\app-debug.apk"
$copy = Join-Path $proj "..\yushu-bridge-debug.apk"
Copy-Item $apk $copy -Force
Write-Output "APK ready: $copy"
