# Instala IvyBells en Windows: entorno virtual, dependencias, la ventana y un acceso en el
# menu Inicio. No pide administrador ni toca el sistema: todo queda en esta carpeta y en el
# menu Inicio del usuario.
#
# Uso (en PowerShell, desde la carpeta del repositorio):
#   powershell -ExecutionPolicy Bypass -File install.ps1
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Exe C:\ruta\IvyBells.exe
#
# La ventana (IvyBells.exe) sale del release de GitHub de la version de pyproject.toml, con
# su SHA-256; -Exe usa un exe ya bajado. Solo caracteres ASCII: Windows PowerShell 5.1 lee
# los .ps1 sin BOM como ANSI.
param(
    [string]$Exe = "",
    [string]$Python = ""
)

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$Repo = "TheShimmyXD/IvyBells"
$Root = $PSScriptRoot
$Started = Get-Date
Set-Location $Root

function Fail([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    exit 1
}

function Invoke-Native([string]$What, [string]$File, [string[]]$Arguments) {
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { Fail "$What fallo (codigo $LASTEXITCODE)." }
}

function Test-Python([string]$Candidate) {
    if (-not $Candidate) { return $false }
    & $Candidate -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" *> $null
    return $LASTEXITCODE -eq 0
}

function Find-Python {
    if ($Python) {
        if (Test-Python $Python) { return $Python }
        return ""
    }
    # py -3 elige el Python 3 mas nuevo; python puede ser el alias de la Tienda (sale 9009).
    foreach ($candidate in @(@("py", "-3"), @("python"))) {
        if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
        $callArgs = @($candidate | Select-Object -Skip 1) + @("-c", "import sys; print(sys.executable)")
        $found = & $candidate[0] @callArgs 2> $null
        if ($LASTEXITCODE -eq 0 -and $found -and (Test-Python "$found".Trim())) {
            return "$found".Trim()
        }
    }
    return ""
}

$Py = Find-Python
if (-not $Py) {
    Fail ("IvyBells necesita Python 3.12 o superior. Instalalo desde python.org para tu " +
        "usuario (sin administrador) o indica otro con -Python C:\ruta\python.exe")
}
Write-Host "Python: $Py"

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Invoke-Native "Crear el entorno virtual" $Py @("-m", "venv", ".venv")
}
Invoke-Native "Actualizar pip" $VenvPy @("-m", "pip", "install", "--upgrade", "pip")
# Dependencias de pyproject.toml (cuBLAS y cuDNN incluidos, sin CUDA Toolkit); el codigo
# corre desde esta carpeta.
Invoke-Native "Instalar IvyBells" $VenvPy @("-m", "pip", "install", ".")
# API local de la ventana: jacck_common no se publica; va la copia de vendor/ (o la de al
# lado, editable, en la maquina del autor). Antes del extra web, que la pide.
if (Test-Path (Join-Path $Root "..\jacck_common")) {
    Invoke-Native "Instalar jacck_common" $VenvPy @("-m", "pip", "install", "-e", "..\jacck_common[webapi]")
} else {
    Invoke-Native "Instalar jacck_common" $VenvPy @("-m", "pip", "install", ".\vendor\jacck_common[webapi]")
}
Invoke-Native "Instalar la API de la ventana" $VenvPy @("-m", "pip", "install", ".[web]")

# La ventana: el exe busca la raiz subiendo desde su carpeta hasta la que tiene .venv.
$Bin = Join-Path $Root "desktop\bin"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
$Window = Join-Path $Bin "IvyBells.exe"
if ($Exe) {
    if (-not (Test-Path $Exe)) { Fail "No existe $Exe" }
    Copy-Item -Force $Exe $Window
} else {
    $Match = Select-String -Path (Join-Path $Root "pyproject.toml") -Pattern '^version = "(.+)"'
    if (-not $Match) { Fail "No se encontro la version en pyproject.toml" }
    $Version = $Match.Matches[0].Groups[1].Value
    $Base = "https://github.com/$Repo/releases/download/v$Version"
    $HashFile = Join-Path $Bin "IvyBells.exe.sha256"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try {
        Write-Host "Bajando la ventana de v$Version..."
        Invoke-WebRequest -UseBasicParsing -Uri "$Base/IvyBells.exe" -OutFile $Window
        Invoke-WebRequest -UseBasicParsing -Uri "$Base/IvyBells.exe.sha256" -OutFile $HashFile
    } catch {
        Fail ("No se pudo bajar la ventana de $Base. Bajala a mano desde " +
            "https://github.com/$Repo/releases y repite con -Exe C:\ruta\IvyBells.exe")
    }
    $Expected = ((Get-Content $HashFile -Raw).Trim() -split "\s+")[0]
    $Actual = (Get-FileHash -Algorithm SHA256 $Window).Hash
    Remove-Item $HashFile
    if ($Actual -ne $Expected) {
        Remove-Item $Window
        Fail "La ventana bajada no coincide con su SHA-256: se borro. Vuelve a intentarlo."
    }
}

# Acceso en el menu Inicio del usuario (sin administrador).
$Link = Join-Path ([Environment]::GetFolderPath("Programs")) "IvyBells.lnk"
$Shell = New-Object -ComObject WScript.Shell
$Shortcut = $Shell.CreateShortcut($Link)
$Shortcut.TargetPath = $Window
$Shortcut.WorkingDirectory = $Root
$Shortcut.IconLocation = "$Window,0"
$Shortcut.Description = "Transcripcion local en vivo"
$Shortcut.Save()

# Lo que no se instala con pip; solo se avisa.
if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "Aviso: no se encontro nvidia-smi. Sin una GPU NVIDIA con su driver, el motor corre en CPU (mas lento)."
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "Aviso: no se encontro la CLI de Claude Code; el modulo Agente no va a responder."
    Write-Host "La transcripcion funciona sin ella."
}

$Seconds = [math]::Round(((Get-Date) - $Started).TotalSeconds)
$Bytes = (Get-ChildItem -Path $Root -Recurse -File -Force -ErrorAction SilentlyContinue |
    Measure-Object -Property Length -Sum).Sum
Write-Host ""
Write-Host ("Listo en {0} s; la carpeta ocupa {1:N1} GB." -f $Seconds, ($Bytes / 1GB))
Write-Host "Abre IvyBells desde el menu Inicio o con:"
Write-Host "  desktop\bin\IvyBells.exe"
Write-Host "En la consola: .venv\Scripts\python.exe main.py --cli"
Write-Host "La primera vez descarga el modelo de Whisper (unos 1,6 GB) a la cache de Hugging Face."
