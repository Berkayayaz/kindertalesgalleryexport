"""Cross-platform PyInstaller build for KindertalesDownloader.

Runs on Windows (produces .exe) or macOS (produces .app). The app bundles its
own Chromium browser so it works on any machine regardless of what browsers
are installed (including Safari-only Macs).

The Chromium is bundled as a TAR.GZ payload. Two reasons:
1. PyInstaller must NOT process the raw binaries (fails on macOS arm64 with
   'Failed to process binary') -- a tarball is opaque data to it.
2. It must be TAR, not ZIP: Python's zipfile does not preserve Unix symlinks,
   and Chromium's macOS .app bundle contains critical symlinks (framework
   Versions/Current etc). A zip round-trip corrupts the bundle, macOS code
   signature validation then fails and the OS kills Chrome at framework load.
   tarfile preserves symlinks and permissions faithfully.

Usage:
    python build.py        # build for whatever OS you're on
"""
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# PyInstaller's --add-data separator differs by host OS.
SEP = ";" if sys.platform == "win32" else ":"

# Where Playwright will install Chromium during the build. We pin this to a
# project-local folder so we can bundle it deterministically.
CHROMIUM_DIR = ROOT / "chromium"
# The TAR.GZ payload we hand to PyInstaller (kept out of binary processing).
CHROMIUM_TARBALL = ROOT / "chromium_payload.tar.gz"

HIDDEN_IMPORTS = [
    "--hidden-import=tkinter",
    "--hidden-import=tkinter.ttk",
]


def clean():
    for d in ("build", "dist"):
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)
    for f in (CHROMIUM_TARBALL, ROOT / "chromium_payload.zip"):  # zip = legacy
        if f.exists():
            f.unlink()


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
    full = [d for d in candidates if "headless" not in d.name]
    if not full:
        raise SystemExit(f"No chromium-* directory found in {CHROMIUM_DIR}")
    return full[0]


def make_chromium_tarball():
    """Tar the Chromium install into a single payload file.

    MUST be tar (not zip): tarfile preserves symlinks and Unix permissions,
    which Chromium's macOS .app bundle needs for its code signature to stay
    valid. See module docstring.
    """
    cr_dir = find_chromium_subdir()
    print(f"Tarring {cr_dir} -> {CHROMIUM_TARBALL} ...")
    if CHROMIUM_TARBALL.exists():
        CHROMIUM_TARBALL.unlink()
    with tarfile.open(CHROMIUM_TARBALL, "w:gz", compresslevel=6) as tf:
        for path in cr_dir.rglob("*"):
            # recursive=False: rglob already walks everything; tarfile.add on a
            # symlink stores it as a symlink (dereference=False default).
            tf.add(path, arcname=str(path.relative_to(cr_dir)), recursive=False)
    return CHROMIUM_TARBALL


def build():
    install_chromium()
    make_chromium_tarball()

    add_data_flags = [
        f"--add-data=fetch_gallery.js{SEP}.",
        f"--add-data={CHROMIUM_TARBALL}{SEP}.",
    ]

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
