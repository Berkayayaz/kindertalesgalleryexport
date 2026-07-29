"""Cross-platform PyInstaller build for KindertalesDownloader.

Runs on Windows (produces .exe) or macOS (produces .app). The app bundles its
own Chromium browser so it works on any machine regardless of what browsers
are installed (including Safari-only Macs).

The Chromium is bundled as a ZIP payload so PyInstaller does NOT try to process
its binaries (which fails on macOS arm64 with 'Failed to process binary'). The
app unzips it on first run.

Usage:
    python build.py        # build for whatever OS you're on
"""
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# PyInstaller's --add-data separator differs by host OS.
SEP = ";" if sys.platform == "win32" else ":"

# Where Playwright will install Chromium during the build. We pin this to a
# project-local folder so we can bundle it deterministically.
CHROMIUM_DIR = ROOT / "chromium"
# The ZIP payload we hand to PyInstaller (kept out of binary processing).
CHROMIUM_ZIP = ROOT / "chromium_payload.zip"

HIDDEN_IMPORTS = [
    "--hidden-import=tkinter",
    "--hidden-import=tkinter.ttk",
]


def clean():
    for d in ("build", "dist"):
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)
    if CHROMIUM_ZIP.exists():
        CHROMIUM_ZIP.unlink()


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


def make_chromium_zip():
    """Zip the Chromium install into a single payload file.

    We bundle Chromium as a ZIP (not as --add-data on the raw folder) because
    PyInstaller tries to re-sign/re-process every Mach-O / PE binary it sees in
    --add-data, and that fails for Chromium's binary on macOS arm64. A ZIP is
    treated as opaque data and skipped by binary processing. The app unzips it
    into a writable cache dir on first run.
    """
    cr_dir = find_chromium_subdir()
    print(f"Zipping {cr_dir} -> {CHROMIUM_ZIP} ...")
    if CHROMIUM_ZIP.exists():
        CHROMIUM_ZIP.unlink()
    # archive the contents so they extract cleanly into one folder
    with zipfile.ZipFile(CHROMIUM_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in cr_dir.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(cr_dir))
    return CHROMIUM_ZIP


def build():
    install_chromium()
    make_chromium_zip()

    add_data_flags = [
        f"--add-data=fetch_gallery.js{SEP}.",
        f"--add-data={CHROMIUM_ZIP}{SEP}.",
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
