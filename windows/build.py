"""Build the portable 64-bit Windows executable with its own Python and Tk runtime."""

import os
import re
import sys
import sysconfig
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "linux"
OUT = ROOT / "windows" / "out"


def main():
    if sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Build this package with 64-bit Python on Windows (x64).")
    sys.path.insert(0, str(DESKTOP))
    from bank_ledger import __version__
    from bank_ledger.icon import write_windows_icon

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or __version__ != version:
        raise SystemExit("VERSION must match the desktop version.")
    icon = OUT / "BankSmsLedger.ico"
    write_windows_icon(icon)
    os.chdir(ROOT)
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx",
        "--name", f"BankSmsLedger-windows-x64-v{version}",
        "--icon", str(icon),
        "--distpath", str(OUT / "dist"),
        "--workpath", str(OUT / "build"),
        "--specpath", str(OUT),
        str(DESKTOP / "app.py"),
    ])


if __name__ == "__main__":
    main()
