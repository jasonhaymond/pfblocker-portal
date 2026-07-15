param([string]$PfSenseHost = "192.168.1.1")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "Docker is required." }
if (-not (Get-Command ssh-keygen -ErrorAction SilentlyContinue)) { throw "OpenSSH Client is required." }
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
New-Item -ItemType Directory -Force data, secrets | Out-Null
(Get-Content .env -Raw).Replace("PFSENSE_HOSTS=192.168.1.1", "PFSENSE_HOSTS=$PfSenseHost") | Set-Content .env -NoNewline
function New-RandomSecret([int]$Bytes = 48) {
    $buffer = New-Object byte[] $Bytes
    [Security.Cryptography.RandomNumberGenerator]::Fill($buffer)
    return [Convert]::ToBase64String($buffer).Replace('+','-').Replace('/','_').TrimEnd('=')
}
$secrets = @{
    "app_secret_key" = New-RandomSecret 64
    "blacklist_feed_token" = New-RandomSecret 48
    "webhook_secret" = New-RandomSecret 48
    "smtp_password" = ""
}
foreach ($entry in $secrets.GetEnumerator()) {
    $path = Join-Path secrets $entry.Key
    if (-not (Test-Path $path)) { Set-Content -Path $path -Value $entry.Value -NoNewline }
}
if (-not (Test-Path secrets/pfsense_ssh_key)) {
    & ssh-keygen -q -t ed25519 -N "" -C pfblocker-portal -f secrets/pfsense_ssh_key
}
if (Get-Command ssh-keyscan -ErrorAction SilentlyContinue) {
    & ssh-keyscan -H $PfSenseHost 2>$null | Set-Content secrets/pfsense_known_hosts
}
Write-Host "Deployment files created successfully."
Write-Host "Continue with DEPLOYMENT.md, Part 2, Step 5."
Write-Host "1. Edit .env and keep APP_INTEGRATION_MODE=mock."
Write-Host "2. Run: docker compose up -d --build"
Write-Host "3. Open http://PORTAL_IP:8080/setup from the staff subnet."
Write-Host "4. Finish mock-mode testing before enabling live pfSense writes."
Write-Host "Dedicated pfSense public key: secrets/pfsense_ssh_key.pub"
Write-Host "Do not commit .env, data, secrets, certificates, or database files."
