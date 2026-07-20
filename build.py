"""Cross-platform PyInstaller build for KindertalesDownloader.

Runs on Windows (produces .exe) or macOS (produces .app). The only OS-specific
part is the --add-data separator: ';' on Windows, ':' on macOS/Linux.

Usage:
    python build.py        # build for whatever OS you're on
"""
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# PyInstaller's --add-data separator differs by host OS.
SEP = ";" if sys.platform == "win32" else ":"

# tkinter isn't always detected automatically; include it explicitly.
HIDDEN_IMPORTS = [
    "--hidden-import=tkinter",
    "--hidden-import=tkinter.ttk",
]


def clean():
    for d in ("build", "dist"):
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)


def build():
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", "KindertalesDownloader",
        f"--add-data=fetch_gallery.js{SEP}.",
        "--collect-all", "playwright",
        *HIDDEN_IMPORTS,
        "app.py",
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=ROOT)


def main():
    print(f"Building KindertalesDownloader on {platform.system()} {platform.release()}")
    print("Cleaning previous build...")
    clean()
    print("Building (this can take a minute)...")
    build()

    if sys.platform == "win32":
        out = ROOT / "dist" / "KindertalesDownloader.exe"
    else:
        out = ROOT / "dist" / "KindertalesDownloader.app"
    print()
    if out.exists():
        print(f"BUILD OK. Output: {out}")
    else:
        print("BUILD FAILED -- output not found. See messages above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
