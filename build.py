"""Cross-platform PyInstaller build for KindertalesDownloader.

Runs on Windows (produces .exe) or macOS (produces .app). The app bundles its
own Chromium browser so it works on any machine regardless of what browsers
are installed (including Safari-only Macs).

Usage:
    python build.py        # build for whatever OS you're on
"""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# PyInstaller's --add-data separator differs by host OS.
SEP = ";" if sys.platform == "win32" else ":"

# Where Playwright will install Chromium during the build. We pin this to a
# project-local folder so we can bundle it deterministically, and so the app
# finds it at runtime via the same env var.
CHROMIUM_DIR = ROOT / "chromium"

HIDDEN_IMPORTS = [
    "--hidden-import=tkinter",
    "--hidden-import=tkinter.ttk",
]


def clean():
    for d in ("build", "dist"):
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)


def install_chromium():
    """Install Playwright's Chromium into ./chromium (pinned, bundleable)."""
    env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(CHROMIUM_DIR))
    print(f"Installing Chromium into {CHROMIUM_DIR} ...")
    subprocess.check_call(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        env=env,
        cwd=ROOT,
    )


def find_chromium_subdir():
    """Playwright installs Chromium under a versioned dir like 'chromium-1228'.
    Return that subdirectory's path."""
    if not CHROMIUM_DIR.exists():
        raise SystemExit("Chromium not installed. Run install_chromium() first.")
    candidates = [d for d in CHROMIUM_DIR.iterdir() if d.is_dir() and d.name.startswith("chromium-")]
    # Prefer the full chromium (not chromium_headless_shell) if both exist.
    full = [d for d in candidates if "headless" not in d.name]
    if not full:
        raise SystemExit(f"No chromium-* directory found in {CHROMIUM_DIR}")
    return full[0]


def build():
    install_chromium()

    add_data_flags = [f"--add-data=fetch_gallery.js{SEP}."]
    # Bundle the chromium versioned subdir under _MEIPASS/chromium so the app's
    # find_bundled_chromium() resolves it. We add the versioned dir contents.
    cr_dir = find_chromium_subdir()
    # --add-data=SRC{SEP}DEST: SRC can be a directory. We map it to "chromium".
    add_data_flags.append(f"--add-data={cr_dir}{SEP}chromium")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", "KindertalesDownloader",
        "--collect-all", "playwright",
        *HIDDEN_IMPORTS,
        *add_data_flags,
        "app.py",
    ]
    print("Running:", " ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, cwd=ROOT)


def main():
    print(f"Building KindertalesDownloader on {platform.system()} {platform.release()}")
    print("Cleaning previous build...")
    clean()
    print("Building (this can take a few minutes)...")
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
