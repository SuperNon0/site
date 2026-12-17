# Installe (ou réinstalle) l'agent du panel pour un LOGICIEL sur un PC Windows (genre « logiciel »).
# Sans droits administrateur. Commande donnée par le hub (Nouveau site → Logiciel PC), dans PowerShell :
#   & ([scriptblock]::Create((irm {{ hub }}/agent/installer.ps1))) -Jeton <jeton> -Dossier '<dossier du logiciel>'
#
# Le dossier du logiciel est celui qui contient son passerelle.json. L'agent et ses fichiers vont dans
# %APPDATA%\MultiOutils\passerelle\ ; c'est le logiciel qui le lance (et l'arrête) avec lui.
# Le programme vient du hub, mais il n'est installé que si son empreinte SHA-256 est celle publiée sur GitHub
# (passerelle/agent/SHA256SUMS) : un hub modifié ne peut rien installer d'autre.
param(
  [Parameter(Mandatory = $true)][string]$Jeton,
  [Parameter(Mandatory = $true)][string]$Dossier
)
$ErrorActionPreference = "Stop"
$Hub = "{{ hub }}"
$Depot = "{{ depot }}"
$BrancheHub = "{{ branche_hub }}"
$Nom = "passerelle-agent-windows-amd64.exe"

function Rouge($t) { Write-Host $t -ForegroundColor Red }
function Bien($t) { Write-Host $t -ForegroundColor Cyan }

if ($Jeton -notmatch '^[A-Za-z0-9_-]{43}$') { Rouge "Jeton absent ou invalide : recopie la commande du hub en entier."; return }
if ($BrancheHub -notmatch '^[A-Za-z0-9/._-]+$' -or $BrancheHub.Contains('..')) { $BrancheHub = "main" }
$Dossier = [Environment]::ExpandEnvironmentVariables($Dossier)
if (-not (Test-Path -LiteralPath (Join-Path $Dossier "passerelle.json"))) {
  Rouge "Pas de passerelle.json dans « $Dossier » : donne le dossier du logiciel."; return
}
$Dossier = (Resolve-Path -LiteralPath $Dossier).Path

$Base = Join-Path $env:APPDATA "MultiOutils\passerelle"
New-Item -ItemType Directory -Force -Path $Base | Out-Null

Write-Host "1. Empreinte publiée sur GitHub"
$Sommes = (Invoke-WebRequest -UseBasicParsing "$Depot/$BrancheHub/passerelle/agent/SHA256SUMS").Content
$Attendue = ($Sommes -split "`n" | Where-Object { $_ -match "^([0-9a-f]{64})\s+\*?$([regex]::Escape($Nom))\s*$" } |
  ForEach-Object { $Matches[1] } | Select-Object -First 1)
if (-not $Attendue) { Rouge "$Nom absent de SHA256SUMS sur GitHub."; return }

Write-Host "2. Téléchargement de l'agent depuis le hub"
$Tmp = Join-Path $Base ".nouveau-agent.exe"
Invoke-WebRequest -UseBasicParsing "$Hub/agent/$Nom" -OutFile $Tmp
$Recue = (Get-FileHash -Algorithm SHA256 -LiteralPath $Tmp).Hash.ToLower()
if ($Recue -ne $Attendue) { Remove-Item -Force $Tmp; Rouge "Agent refusé : son empreinte n'est pas celle publiée sur GitHub."; Rouge "Mets la Passerelle à jour (Paramètres du hub → Mise à jour), puis relance cette commande."; return }
$Exe = Join-Path $Base "passerelle-agent.exe"
Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Exe } | Stop-Process -Force
Move-Item -Force -LiteralPath $Tmp -Destination $Exe

Write-Host "3. Configuration"
$Conf = @{ hub = $Hub; jeton = $Jeton; dossier = $Dossier; branche = "main" } | ConvertTo-Json
# UTF-8 sans BOM : l'agent lit du JSON strict.
[IO.File]::WriteAllText((Join-Path $Base "agent.json"), $Conf, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "4. Vérification"
& $Exe verifier
if ($LASTEXITCODE -ne 0) { Rouge "L'agent ne peut pas joindre le hub : voir le message ci-dessus."; return }
Bien "Agent installé : $Exe"
Bien "Le logiciel le lance à son démarrage et l'arrête en quittant (il apparaît allumé dans le panel)."
