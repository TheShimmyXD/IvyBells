"""`install.ps1` baja lo que el CI sube al release y Windows PowerShell lo puede leer.

El instalador de Windows no corre en Linux; aquí se comprueba lo que puede romperse sin
avisar: el nombre de los archivos del release (los escribe el CI y los baja el script), el
repositorio (el mismo del README), que el archivo sea ASCII (Windows PowerShell 5.1 lee un
.ps1 sin BOM como ANSI) y, en Windows, que PowerShell lo analice sin errores.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "install.ps1"
ASSETS = ("IvyBells.exe", "IvyBells.exe.sha256")


def test_the_script_downloads_what_the_ci_uploads_to_the_release():
    script = SCRIPT.read_text(encoding="utf-8")
    upload = next(
        line
        for line in (ROOT / ".github" / "workflows" / "ci.yml").read_text().splitlines()
        if "gh release upload" in line
    )
    for asset in ASSETS:
        assert f"$Base/{asset}" in script
        assert f" {asset}" in upload
    assert "releases/download/v$Version" in script


def test_the_repository_is_the_one_in_the_readme():
    repo = re.search(r'^\$Repo = "(.+)"$', SCRIPT.read_text(encoding="utf-8"), re.M)
    assert repo
    assert f"github.com/{repo.group(1)}.git" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_script_is_ascii():
    bad = [n for n, line in enumerate(SCRIPT.read_bytes().splitlines(), 1) if not line.isascii()]
    assert not bad, f"líneas con caracteres fuera de ASCII: {bad}"


@pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"), reason="Windows PowerShell"
)
def test_powershell_parses_the_script():
    command = (
        "$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{SCRIPT}', [ref]$null, [ref]$e); $e | ForEach-Object {{ $_.Message }}; "
        "exit $e.Count"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
