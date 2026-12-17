param(
    [Parameter(Mandatory = $true)]
    [string]$ApiBaseUrl
)
$ErrorActionPreference = 'Stop'

$ApiBaseUrl = $ApiBaseUrl.TrimEnd('/')
if ($ApiBaseUrl -notmatch '^https://[^/]+/api/v1$') {
    Write-Error "ApiBaseUrl must look like https://<server>/api/v1 (release builds refuse plain http). Got: $ApiBaseUrl"
}

$mobileRoot = Split-Path -Parent $PSScriptRoot
Push-Location $mobileRoot
try {
    if (-not (Test-Path 'android\key.properties') -and -not $env:ANDROID_KEYSTORE_PATH) {
        Write-Error 'No upload key. Run tool\create-upload-key.ps1 first; Google Play rejects bundles signed with the debug key.'
    }
    if (-not (Test-Path 'android\app\google-services.json')) {
        Write-Warning 'android\app\google-services.json is missing: the app will have no push notifications.'
    } elseif (-not (Select-String -Quiet -Pattern '"package_name"\s*:\s*"ps\.constrix\.app"' 'android\app\google-services.json')) {
        Write-Warning 'google-services.json has no Android app for ps.constrix.app: the app will have no push notifications. Add it in the Firebase console and download the file again.'
    }

    $health = $ApiBaseUrl -replace '/api/v1$', '/health'
    Write-Host "Checking $health ..."
    try {
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 $health | Out-Null
        Write-Host 'Server is reachable.'
    } catch {
        Write-Warning "Could not reach $health. The build will continue, but the app cannot sign in until the server answers there."
    }

    $extraCas = @(Get-ChildItem -ErrorAction SilentlyContinue (Join-Path $mobileRoot '..\backend\secrets\ca\*.pem'))
    if ($extraCas.Count -gt 0 -and -not $env:JAVA_TOOL_OPTIONS) {
        $keytool = (Get-Command keytool -ErrorAction SilentlyContinue).Source
        if (-not $keytool -and $env:JAVA_HOME) { $keytool = Join-Path $env:JAVA_HOME 'bin\keytool.exe' }
        $trustStore = Join-Path $HOME '.android\constrix-truststore.p12'
        if ($keytool -and (Test-Path $keytool)) {
            if (-not (Test-Path $trustStore)) {
                $javaHome = Split-Path -Parent (Split-Path -Parent $keytool)
                New-Item -ItemType Directory -Force (Split-Path -Parent $trustStore) | Out-Null
                & $keytool -importkeystore -noprompt -srckeystore (Join-Path $javaHome 'lib\security\cacerts') -srcstorepass changeit -destkeystore $trustStore -deststoretype PKCS12 -deststorepass changeit | Out-Null
                foreach ($ca in $extraCas) {
                    & $keytool -importcert -noprompt -alias $ca.BaseName -file $ca.FullName -keystore $trustStore -storepass changeit | Out-Null
                }
            }
            $env:JAVA_TOOL_OPTIONS = "-Djavax.net.ssl.trustStore=$($trustStore -replace '\\', '/') -Djavax.net.ssl.trustStorePassword=changeit -Djavax.net.ssl.trustStoreType=PKCS12"
            Push-Location android; .\gradlew.bat --stop | Out-Null; Pop-Location
        }
    }

    flutter build appbundle --release "--dart-define=API_BASE_URL=$ApiBaseUrl"
    if ($LASTEXITCODE -ne 0) { Write-Error 'flutter build failed.' }

    $bundle = Join-Path $mobileRoot 'build\app\outputs\bundle\release\app-release.aab'
    Write-Host ''
    Write-Host "Bundle ready: $bundle"
    Write-Host 'Upload it in Play Console > Test and release > Closed testing.'
} finally {
    Pop-Location
}
