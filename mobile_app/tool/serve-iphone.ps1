[CmdletBinding()]
param(
  [int]$Port = 50081,
  [int]$ApiPort = 8000,
  [switch]$SkipBuild,
  [switch]$Stop
)

$ErrorActionPreference = 'Stop'
$mobile = Split-Path $PSScriptRoot -Parent
$root   = Split-Path $mobile -Parent

if ($Stop) {
  Push-Location $root
  try { docker compose --profile demo down mobile-web } finally { Pop-Location }
  Write-Host 'Stopped.' -ForegroundColor Green
  return
}

$ip = Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object {
    $_.IPAddress -notlike '127.*' -and
    $_.IPAddress -notlike '169.254.*' -and
    $_.InterfaceAlias -notmatch 'vEthernet|Loopback|VirtualBox|Default Switch'
  } |
  Sort-Object { if ($_.InterfaceAlias -match 'Wi-?Fi|WLAN') { 0 } else { 1 } } |
  Select-Object -First 1 -ExpandProperty IPAddress

if (-not $ip) { throw 'No Wi-Fi address found. Connect to Wi-Fi and run this again.' }

$api    = "http://${ip}:${ApiPort}/api/v1"
$origin = "http://${ip}:${Port}"

if (-not $SkipBuild) {
  Push-Location $mobile
  try {
    Write-Host "Building for $api ..." -ForegroundColor Cyan
    flutter build web --release --dart-define=API_BASE_URL=$api
    if ($LASTEXITCODE -ne 0) { throw 'flutter build web failed.' }
  } finally { Pop-Location }
}

Push-Location $root
try {
  $envFile = Join-Path $root '.env'
  $corsChanged = $false
  if (Test-Path $envFile) {
    $lines = Get-Content $envFile
    $out = foreach ($line in $lines) {
      if ($line -like 'CORS_ORIGINS=*' -and $line -notlike "*$origin*") {
        $corsChanged = $true
        "$line,$origin"
      } else { $line }
    }
    if ($corsChanged) {
      Set-Content -Path $envFile -Value $out -Encoding utf8
      Write-Host "Added $origin to CORS_ORIGINS." -ForegroundColor Cyan
    }
  }

  Write-Host 'Starting the server container ...' -ForegroundColor Cyan
  docker compose --profile demo up -d mobile-web
  if ($LASTEXITCODE -ne 0) { throw 'could not start the mobile-web container.' }

  if ($corsChanged) {
    Write-Host 'Recreating the backend so it reads the new origin ...' -ForegroundColor Cyan
    docker compose up -d --force-recreate backend | Out-Null
  }
} finally { Pop-Location }

Write-Host ''
Write-Host '────────────────────────────────────────────────────────────' -ForegroundColor DarkGray
Write-Host ' On the iPhone, on this same Wi-Fi, open:' -ForegroundColor Green
Write-Host "   $origin" -ForegroundColor White
Write-Host '   then Share → Add to Home Screen.' -ForegroundColor Green
Write-Host ''
Write-Host ' It keeps running in the background. To take it down:' -ForegroundColor DarkYellow
Write-Host '   pwsh mobile_app/tool/serve-iphone.ps1 -Stop' -ForegroundColor White
Write-Host ''
Write-Host ' If the phone still cannot connect, the Wi-Fi itself is isolating' -ForegroundColor DarkYellow
Write-Host ' its clients (common on university and guest networks). Share the' -ForegroundColor DarkYellow
Write-Host " iPhone's personal hotspot, join this machine to it, and re-run." -ForegroundColor DarkYellow
Write-Host '────────────────────────────────────────────────────────────' -ForegroundColor DarkGray
