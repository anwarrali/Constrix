$ErrorActionPreference = 'Stop'

$mobileRoot = Split-Path -Parent $PSScriptRoot
$keyDir = Join-Path $HOME 'constrix-keys'
$keystore = Join-Path $keyDir 'upload-keystore.jks'
$keyProperties = Join-Path $mobileRoot 'android\key.properties'

if (Test-Path $keystore) {
    Write-Error "$keystore already exists. Not overwriting the upload key."
}

$keytool = (Get-Command keytool -ErrorAction SilentlyContinue).Source
if (-not $keytool -and $env:JAVA_HOME) {
    $candidate = Join-Path $env:JAVA_HOME 'bin\keytool.exe'
    if (Test-Path $candidate) { $keytool = $candidate }
}
if (-not $keytool) {
    Write-Error 'keytool was not found. Install a JDK (Android Studio includes one) or set JAVA_HOME.'
}

$alphabet = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
$bytes = [byte[]]::new(32)
[System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
$password = -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })

New-Item -ItemType Directory -Force $keyDir | Out-Null
& $keytool -genkeypair -v `
    -keystore $keystore -storetype PKCS12 `
    -keyalg RSA -keysize 2048 -validity 10000 `
    -alias upload -storepass $password -keypass $password `
    -dname 'CN=Constrix, O=Constrix, C=PS'
if ($LASTEXITCODE -ne 0) { Write-Error 'keytool failed.' }

$storeFile = $keystore -replace '\\', '/'
@(
    "storeFile=$storeFile"
    "storePassword=$password"
    'keyAlias=upload'
    "keyPassword=$password"
) | Set-Content -Encoding ascii $keyProperties
Copy-Item $keyProperties (Join-Path $keyDir 'key.properties')

Write-Host ''
Write-Host "Upload key created: $keystore"
Write-Host "Signing settings:   $keyProperties (a copy is in $keyDir)"
Write-Host "Back up the folder $keyDir now."
