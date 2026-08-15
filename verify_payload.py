"""Verify the bundled Chromium payload actually launches -- the real way.

Run by CI on real Windows/macOS runners. It extracts chromium_payload.tar.gz
exactly like the frozen app does, then launches it THROUGH PLAYWRIGHT with
executable_path= -- the identical code path the app uses at runtime. (Launching
chrome.exe raw with --version/--dump-dom is unreliable on Windows: GUI
subsystem + sandbox give false failures.)

On macOS this exercises the exact path that previously crashed (framework
loading after tarball extraction), so a regression fails the build instead of
the end user.

Exit 0 = browser launches and renders a page. Non-zero = broken payload.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import app


def main():
    tmp = Path(tempfile.mkdtemp(prefix="kt_verify_"))
    extract_dir = str(tmp / "chromium")
    try:
        if not app.extract_payload(extract_dir):
            print("FAIL: could not extract chromium_payload.tar.gz")
            return 1

        exe = app.find_chromium_inside(extract_dir)
        if not exe:
            print("FAIL: chromium executable not found after extraction")
            return 1

        print(f"Launching via Playwright: {exe}")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=exe)
            try:
                page = browser.new_page()
                page.goto("about:blank")
                html = page.content()
            finally:
                browser.close()

        if "<html" not in html.lower():
            print("FAIL: browser launched but rendered no content")
            return 1

        print(f"OK: bundled Chromium launches on {sys.platform} via Playwright")
        return 0
    except Exception as e:
        print(f"FAIL: {e}")
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
