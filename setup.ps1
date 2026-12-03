# AexoEdits setup (Windows 10/11). Free tools only; run it as yourself, NOT as admin (winget asks for permission itself).
#   powershell -ExecutionPolicy Bypass -File setup.ps1          # everything
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -NoModels # skip the 6.7 GB of local models for now
# It asks before every large download. Safe to run again: finished steps are skipped.
param([switch]$NoModels, [switch]$Installed)  # -Installed: started by the installed app on its first run
$Repo = 'aexolabs/aexoedits'  # GitHub repo whose Releases hold the installer and the starter pack
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Ask($q) { (Read-Host "$q [y/N]") -match '^(y|yes)$' }
function Winget($id, $cmd, $what) {
  if (Have $cmd) { Write-Host "ok: $what"; return }
  if (-not (Have 'winget')) { throw "winget is missing: install 'App Installer' from the Microsoft Store, then run this again" }
  if (-not (Ask "Install $what with winget?")) { throw "$what is needed" }
  winget install --id $id -e --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw "Run this as yourself, not as admin (files made as admin can't be changed later)."
}

Step 'Requirements'
$os = [Environment]::OSVersion.Version
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$gpu = (Get-CimInstance Win32_VideoController | Where-Object Name -match 'NVIDIA' | Select-Object -First 1).Name
$freeGB = [math]::Round((Get-PSDrive ($root.Substring(0, 1))).Free / 1GB)
Write-Host "Windows $($os.Major).$($os.Build), $ramGB GB RAM, GPU: $(if ($gpu) { $gpu } else { 'no NVIDIA GPU (runs on the CPU, slower)' }), $freeGB GB free here"
if ($ramGB -lt 16) { Write-Warning 'Under 16 GB RAM: long videos will be slow.' }
if ($freeGB -lt 20) { Write-Warning 'Under 20 GB free: models (6.7 GB), the Python environment (2.3 GB) and renders need room.' }

Step 'Tools (ffmpeg, uv, Node.js, Ollama)'
Winget 'Gyan.FFmpeg' 'ffmpeg' 'ffmpeg (video engine)'
Winget 'astral-sh.uv' 'uv' 'uv (Python manager)'
$fromSource = Test-Path "$root\app\package.json"  # an installed copy ships the built app: no Node.js needed
if ($fromSource) { Winget 'OpenJS.NodeJS.LTS' 'npm' 'Node.js LTS (builds the app)' }
Winget 'Ollama.Ollama' 'ollama' 'Ollama (runs the local AI models)'

Step 'Python environment (about 2.3 GB)'
if (-not (Test-Path "$root\venv\Scripts\python.exe")) { uv venv venv --python 3.11 }
uv pip install --python "$root\venv\Scripts\python.exe" -r requirements.txt
if (-not $gpu) { Write-Host 'No NVIDIA GPU: speech-to-text runs on the CPU (int8).' }

Step 'Local models'
if ($NoModels) { Write-Host 'skipped (-NoModels): run this again later for the models' }
else {
  $have = (ollama list) -join "`n"
  foreach ($m in @(@{n = 'qwen3.5:4b'; s = '3.4 GB'; w = 'titles, hooks, the instruction box' }, @{n = 'gemma3:4b'; s = '3.3 GB'; w = 'describes footage frames for the planner' })) {
    if ($have -match [regex]::Escape($m.n)) { Write-Host "ok: $($m.n)" }
    else {
      if ($m.n -like 'gemma*') { Write-Host 'Gemma models come with Google''s Gemma Terms of Use: https://ai.google.dev/gemma/terms' }
      if (Ask "Download $($m.n) ($($m.s), $($m.w))?") { ollama pull $m.n }
    }
  }
  Write-Host 'Speech-to-text (whisper large-v3-turbo, about 1.6 GB) downloads on the first transcription.'
}

Step 'Starter pack (sounds, music, fonts: all free, no attribution)'
$work = (& "$root\venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'tools'); import paths; print(paths.WORK)").Trim()  # assets live in the work folder
Write-Host "work folder: $work"
$pack = Get-ChildItem $root -Filter 'AexoEdits-starter-pack*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $pack -and -not (Test-Path "$work\Assets\fonts\Archivo") -and (Ask "Download the starter pack (fonts, sounds, music; about 30 MB) from GitHub?")) {
  $dl = Join-Path $env:TEMP 'AexoEdits-starter-pack.zip'
  Invoke-WebRequest "https://github.com/$Repo/releases/latest/download/AexoEdits-starter-pack.zip" -OutFile $dl -UseBasicParsing
  $pack = Get-Item $dl
}
if ($pack) {
  & "$root\venv\Scripts\python.exe" -I -c "import sys, zipfile, pathlib; d = pathlib.Path(sys.argv[2]).resolve(); z = zipfile.ZipFile(sys.argv[1]); bad = [n for n in z.namelist() if not (d / n).resolve().is_relative_to(d)]; assert not bad, bad; z.extractall(d)" $pack.FullName $work
  Write-Host "unpacked $($pack.Name)"
}
if (-not (Test-Path "$work\Assets\sfx\starter")) { & "$root\venv\Scripts\python.exe" tools\starter.py build }
if (-not (Test-Path "$work\Assets\fonts\Archivo")) { Write-Warning 'Fonts come in the starter pack zip (release page): put it next to setup.ps1 and run this again.' }
& "$root\venv\Scripts\python.exe" tools\catalog.py

Step 'First profile'
Write-Host 'the app makes a General profile on its first start if there is none'

if ($fromSource) {
Step 'App'
Push-Location "$root\app"
npm install
if (-not (Test-Path 'node_modules\electron\dist\electron.exe')) { node node_modules\electron\install.js }
npm run build
Pop-Location
}

Step 'Check'
& "$root\venv\Scripts\python.exe" tools\pipeline.py test
if ($Installed) { Write-Host "`nDone. AexoEdits opens by itself; you can close this window." -ForegroundColor Green }
else { Write-Host "`nDone. Start AexoEdits with:  app\node_modules\electron\dist\electron.exe app" -ForegroundColor Green }
