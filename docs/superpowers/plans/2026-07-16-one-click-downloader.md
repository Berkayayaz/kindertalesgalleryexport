# One-Click Kindertales Downloader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the manual `server.py` + `fetchScript.js` gallery-download workflow into a single double-clickable `KindertalesDownloader.exe` that drives the user's installed Edge browser, needs no Python/console, and resumes by skipping already-downloaded files.

**Architecture:** A PyInstaller-bundled tkinter GUI app that uses Playwright to launch the user's real Edge, auto-detects an open Kindertales gallery, injects JS to walk it and return the media URL list, then downloads each file directly with `urllib` into the `Photos/` folder beside the exe. The localhost relay (`server.py`) is deleted — Python downloads server-side, so CORS no longer applies.

**Tech Stack:** Python 3.10+, Playwright (sync API, `channel="msedge"`), tkinter (stdlib), urllib/ssl (stdlib), PyInstaller (`--onefile --windowed`), pytest for the pure-logic core.

---

## File Structure

| File | Responsibility | Status |
|---|---|---|
| `requirements.txt` | Pin `playwright` and `pytest` | Create |
| `core.py` | Pure logic: `scan_existing`, `filter_skipped`, `download_file` (atomic), `make_ssl_ctx` | Create (TDD) |
| `tests/conftest.py` | pytest fixture: local HTTP server for download tests | Create |
| `tests/test_core.py` | Unit tests for `core.py` | Create (TDD) |
| `fetch_gallery.js` | Refactor of `fetchScript.js`: walks gallery, returns `[{url,filename}]` (no localhost POST) | Create |
| `app.py` | tkinter GUI + Playwright worker thread + orchestration + error handling; entry point | Create |
| `build.bat` | One-click PyInstaller build → `dist/KindertalesDownloader.exe` | Create |
| `server.py` | Old CORS relay — obsolete | **Delete** |
| `fetchScript.js` | Old in-page script — superseded by `fetch_gallery.js` | **Delete** |

**Deviation from spec, noted:** the spec lists `fetch_gallery.js` as a standalone file read at runtime. To survive PyInstaller `--onefile` packaging without `--add-data`/`_MEIPASS` path bugs, `app.py` reads it via a small `resource_path()` helper and `build.bat` bundles it with `--add-data`. This keeps it a real, editable `.js` file (good for diffs) while remaining robust when frozen.

---

## Task 1: Project setup, cleanup, test baseline

**Files:**
- Create: `requirements.txt`
- Create: `tests/conftest.py`
- Delete: `server.py`, `fetchScript.js`
- Create: `tests/__init__.py` (empty, so pytest treats `tests/` as a package)

- [ ] **Step 1: Initialize git**

```bash
cd "C:\Users\berka\Desktop\Websites\KindertalesPhotoFetcher"
git init
git add docs server.py fetchScript.js Photos
git commit -m "chore: snapshot existing manual workflow before refactor"
```

- [ ] **Step 2: Create `requirements.txt`**

```
playwright>=1.40
pytest>=7.0
```

- [ ] **Step 3: Install dev dependencies**

Run: `pip install -r requirements.txt && python -m playwright install chromium`
(Note: `playwright install chromium` is only needed on the dev machine so the `chrome` fallback works during local testing. The friend's exe uses their system Edge via `channel="msedge"` and needs no `playwright install`.)

- [ ] **Step 4: Create empty `tests/__init__.py`**

Empty file.

- [ ] **Step 5: Create `tests/conftest.py`** (HTTP server fixture for download tests)

```python
import functools
import http.server
import socketserver
import threading

import pytest


@pytest.fixture
def file_server(tmp_path):
    """Serve tmp_path over HTTP on a free localhost port.

    Yields a base URL (e.g. http://localhost:54321). The test writes files
    into tmp_path and fetches them via the returned URL.
    """
    (tmp_path / "sample.bin").write_bytes(b"kindertales-test-bytes")

    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(tmp_path)
    )
    httpd = socketserver.TCPServer(("localhost", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://localhost:{port}"
    yield base
    httpd.shutdown()
    httpd.server_close()
```

- [ ] **Step 6: Delete obsolete files**

```bash
rm server.py fetchScript.js
```

(Rationale, confirmed in the approved spec: `server.py` is the CORS relay that Python-direct downloads make obsolete; `fetchScript.js` is replaced by `fetch_gallery.js` in Task 4, which preserves all of its gallery-walking logic.)

- [ ] **Step 7: Verify pytest runs (no tests yet → collects 0)**

Run: `python -m pytest -q`
Expected: `no tests ran` (exit 5 is fine — collection works, zero tests).

- [ ] **Step 8: Commit**

```bash
git add requirements.txt tests/ 
git commit -m "chore: project setup, remove obsolete server.py and fetchScript.js"
```
(Run `git add -A` if the deletions need staging.)

---

## Task 2: Resume logic in `core.py` (TDD)

**Files:**
- Create: `core.py`
- Create: `tests/test_core.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_core.py`:

```python
from core import scan_existing, filter_skipped


def test_scan_existing_lists_all_files(tmp_path):
    (tmp_path / "20260101-1.jpg").write_bytes(b"x")
    (tmp_path / "20260101-2.mp4").write_bytes(b"y")
    assert scan_existing(str(tmp_path)) == {"20260101-1.jpg", "20260101-2.mp4"}


def test_scan_existing_missing_dir_returns_empty(tmp_path):
    assert scan_existing(str(tmp_path / "does-not-exist")) == set()


def test_filter_skipped_removes_items_whose_filename_exists(tmp_path):
    items = [
        {"url": "a", "filename": "20260101-1.jpg"},
        {"url": "b", "filename": "20260101-2.jpg"},  # already downloaded
        {"url": "c", "filename": "20260101-3.jpg"},
    ]
    to_download, skipped = filter_skipped(items, {"20260101-2.jpg"})
    assert [i["filename"] for i in to_download] == ["20260101-1.jpg", "20260101-3.jpg"]
    assert skipped == 1


def test_filter_skipped_keeps_all_when_none_exist():
    items = [{"url": "a", "filename": "x.jpg"}]
    to_download, skipped = filter_skipped(items, set())
    assert to_download == items
    assert skipped == 0


def test_leftover_part_file_does_not_count_as_complete(tmp_path):
    # A crashed previous run leaves '20260101-2.jpg.part'. The resume check
    # must NOT treat the photo as already downloaded.
    (tmp_path / "20260101-2.jpg.part").write_bytes(b"partial")
    items = [{"url": "b", "filename": "20260101-2.jpg"}]
    to_download, skipped = filter_skipped(items, scan_existing(str(tmp_path)))
    assert to_download == items
    assert skipped == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_core.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'core'`.

- [ ] **Step 3: Write minimal implementation**

`core.py`:

```python
"""Pure helpers for the Kindertales downloader.

Kept free of tkinter/Playwright so they can be unit-tested directly.
"""
import os


def scan_existing(photos_dir):
    """Return the set of filenames already present in photos_dir.

    Returns an empty set if the directory does not exist yet. Note that a
    leftover '.part' temp file (from an interrupted download) has a name like
    'x.jpg.part' and therefore will NOT match an item's 'x.jpg' filename --
    so crashed runs are safely re-downloaded rather than silently skipped.
    """
    if not os.path.isdir(photos_dir):
        return set()
    return set(os.listdir(photos_dir))


def filter_skipped(items, existing):
    """Split items into those still needing download.

    Returns (to_download, skipped_count). An item is skipped iff its
    'filename' is present in the existing set.
    """
    to_download = [it for it in items if it["filename"] not in existing]
    skipped = len(items) - len(to_download)
    return to_download, skipped
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_core.py -q`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add core.py tests/test_core.py
git commit -m "feat(core): resume logic -- scan existing and filter skipped items"
```

---

## Task 3: Atomic download in `core.py` (TDD)

**Files:**
- Modify: `core.py` (add `make_ssl_ctx`, `download_file`)
- Modify: `tests/test_core.py` (add tests)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_core.py`:

```python
import ssl
from core import download_file, make_ssl_ctx


def test_download_file_writes_content_and_leaves_no_part(file_server, tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    url = f"{file_server}/sample.bin"
    ok = download_file(url, str(dest), "pic.jpg", make_ssl_ctx())

    assert ok is True
    assert (dest / "pic.jpg").read_bytes() == b"kindertales-test-bytes"
    assert not (dest / "pic.jpg.part").exists()


def test_download_file_404_returns_false_and_cleans_part(file_server, tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    bad_url = f"{file_server}/missing.bin"
    ok = download_file(bad_url, str(dest), "pic.jpg", make_ssl_ctx())

    assert ok is False
    assert not (dest / "pic.jpg").exists()
    assert not (dest / "pic.jpg.part").exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_core.py -q`
Expected: FAIL with `ImportError: cannot import name 'download_file'`.

- [ ] **Step 3: Write minimal implementation**

Append to `core.py`:

```python
import urllib.request


def make_ssl_ctx():
    """SSL context that ignores cert errors (CDN URLs are sometimes oddly
    signed, as in the original server.py). Used for all downloads."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def download_file(url, photos_dir, filename, ctx):
    """Download `url` atomically into `photos_dir/filename`.

    Writes to '<filename>.part' first, then os.replace()s to the final name
    only on success. Returns True on success, False on any error (a leftover
    .part file is removed so the next resume run re-downloads it).
    """
    final_path = os.path.join(photos_dir, filename)
    part_path = final_path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, context=ctx) as response:
            data = response.read()
        with open(part_path, "wb") as out:
            out.write(data)
        os.replace(part_path, final_path)
        return True
    except Exception:
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
        return False
```

Also add `import ssl` to the top of `core.py` (next to the existing `import os`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_core.py -q`
Expected: PASS (7 passed).

- [ ] **Step 5: Commit**

```bash
git add core.py tests/test_core.py
git commit -m "feat(core): atomic download_file with .part temp + ssl helper"
```

---

## Task 4: Refactor `fetchScript.js` → `fetch_gallery.js`

The in-page gallery-walking logic is preserved verbatim (priority chain, smart-wait, loop-back detection, date/extension parsing). The ONLY change: instead of POSTing each URL to `localhost:8000`, we collect `{url, filename}` into an array and return it. Playwright's `page.evaluate()` awaits the returned Promise.

**Files:**
- Create: `fetch_gallery.js`

- [ ] **Step 1: Create `fetch_gallery.js`**

```javascript
// Walks the Kindertales gallery by clicking #gallery_right, detects the active
// media (image or video), and returns an array of {url, filename} for every
// item. Designed to be passed wholesale to Playwright's page.evaluate(), which
// awaits the returned Promise.
(async () => {
    const results = [];
    const globalDateCounters = {};
    let firstUrlBase = null;
    let previousUrlBase = null; // detects when the DOM actually updates

    // 1. visible video source -> 2. visible video anchor -> 3. large visible image
    function getActiveMedia() {
        const sources = Array.from(document.querySelectorAll('source[src*="duploservices"], video[src*="duploservices"]'));
        for (let src of sources) {
            if (src.offsetParent !== null || src.closest('[style*="display: block"]')) {
                return src.src;
            }
        }
        const anchors = Array.from(document.querySelectorAll('a.html5lightbox[href*="duploservices"], a[href*=".mp4"]'));
        for (let a of anchors) {
            if (a.offsetParent !== null || a.closest('[style*="display: block"]')) {
                return a.href;
            }
        }
        const images = Array.from(document.querySelectorAll('img[src*="duploservices"]'));
        for (let img of images) {
            if (img.offsetParent !== null && img.getBoundingClientRect().width > 100) {
                return img.src;
            }
        }
        return null;
    }

    while (true) {
        const nextButton = document.querySelector('#gallery_right');
        const dateDiv = document.querySelector('#gallery_center');
        if (!nextButton) break;

        let currentUrl = null;
        let waitTime = 0;
        const maxWait = 15000;

        // SMART WAIT: loop until on-screen media is definitively new
        while (waitTime < maxWait) {
            currentUrl = getActiveMedia();
            const currentBase = currentUrl ? currentUrl.split('?')[0] : null;
            if (currentUrl && currentBase !== previousUrlBase) break;
            await new Promise(resolve => setTimeout(resolve, 500));
            waitTime += 500;
        }

        if (!currentUrl || (currentUrl.split('?')[0] === previousUrlBase)) break;

        const baseUrl = currentUrl.split('?')[0];
        previousUrlBase = baseUrl;

        if (!firstUrlBase) {
            firstUrlBase = baseUrl;
        } else if (baseUrl === firstUrlBase) {
            break; // looped back to the very first item
        }

        let extension = 'jpg';
        if (currentUrl.includes('response-content-type=video%2Fmp4') || currentUrl.includes('video/mp4') || currentUrl.includes('.mp4')) {
            extension = 'mp4';
        } else if (currentUrl.includes('response-content-type=image%2Fpng') || currentUrl.includes('.png')) {
            extension = 'png';
        }

        let formattedDate = "UNKNOWN_DATE";
        if (dateDiv && dateDiv.innerText) {
            const dateMatch = dateDiv.innerText.match(/(\d{2})\/(\d{2})\/(\d{2})/);
            if (dateMatch) formattedDate = `20${dateMatch[3]}${dateMatch[1]}${dateMatch[2]}`;
        }

        globalDateCounters[formattedDate] = (globalDateCounters[formattedDate] || 0) + 1;
        const filename = `${formattedDate}-${globalDateCounters[formattedDate]}.${extension}`;
        results.push({ url: currentUrl, filename: filename });

        nextButton.click();
    }
    return results;
})()
```

- [ ] **Step 2: Verify it is valid JS (syntax check)**

Run: `node --check fetch_gallery.js`
Expected: no output, exit 0. (If `node` is not installed, skip — Playwright will surface any syntax error at runtime in Task 5/6.)

- [ ] **Step 3: Commit**

```bash
git add fetch_gallery.js
git commit -m "feat(js): fetch_gallery.js -- walk gallery, return url/filename list"
```

---

## Task 5: Build `app.py` (GUI + Playwright worker + orchestration)

Design notes baked in:
- Long work runs in a **background thread**; the GUI stays responsive and is updated via a `queue.Queue` polled with `root.after`.
- After extracting the URL list, the browser is **closed before downloading** (downloads use `urllib`, not the browser) so a long download doesn't leave a browser window lingering.
- Browser launch tries `channel="msedge"` first (preinstalled on all Windows 10/11), then `chrome`.
- `Photos/` is resolved **beside the exe** (`sys.executable` when frozen, `__file__` dir in dev) and created if missing.

**Files:**
- Create: `app.py`

- [ ] **Step 1: Create `app.py`**

```python
"""Kindertales one-click downloader.

tkinter GUI + Playwright worker thread. Bundled with PyInstaller into a single
KindertalesDownloader.exe. The friend double-clicks, logs in, opens a gallery;
the app auto-detects it, extracts all media URLs, and downloads them into the
Photos/ folder beside the exe (skipping any that already exist).
"""
import os
import sys
import queue
import threading
import tkinter as tk
from tkinter import ttk
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError

from core import scan_existing, filter_skipped, download_file, make_ssl_ctx

LOGIN_URL = "https://app.kindertales.com/index.php?pg=dashboard"
GALLERY_TIMEOUT_MS = 10 * 60 * 1000  # 10 minutes to log in + open a gallery


def app_dir():
    """Directory the program lives in -- beside the frozen exe, or beside this file."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(relative):
    """Resolve a bundled resource (fetch_gallery.js) under PyInstaller _MEIPASS,
    or in the project dir during development."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def launch_browser(playwright):
    """Try Edge (preinstalled on Win10/11), then Chrome. Returns browser or None."""
    for channel in ("msedge", "chrome"):
        try:
            return playwright.chromium.launch(channel=channel, headless=False)
        except Exception:
            continue
    return None


def run_worker(status_q):
    """Background thread: drive the browser, extract URLs, download. Posts
    (kind, *args) tuples to status_q for the GUI to render."""
    try:
        photos_dir = os.path.join(app_dir(), "Photos")
        os.makedirs(photos_dir, exist_ok=True)

        status_q.put(("status", "Starting browser..."))
        with sync_playwright() as p:
            browser = launch_browser(p)
            if browser is None:
                status_q.put(("fatal", "Could not start Microsoft Edge or Google Chrome.\nPlease make sure Edge is installed, then try again."))
                return
            page = browser.new_page()
            page.goto(LOGIN_URL)
            status_q.put(("status", "Browser open. Please LOG IN, then click into a gallery."))

            try:
                page.wait_for_selector("#gallery_right", timeout=GALLERY_TIMEOUT_MS)
            except PWTimeoutError:
                status_q.put(("fatal", "No gallery was opened in time.\nOpen a gallery in the browser, then run again."))
                browser.close()
                return

            status_q.put(("status", "Gallery detected. Scanning for photos and videos..."))
            js = Path(resource_path("fetch_gallery.js")).read_text(encoding="utf-8")
            try:
                items = page.evaluate(js)
            except Exception as e:
                status_q.put(("fatal", f"Could not read the gallery:\n{e}"))
                browser.close()
                return

            # We have every URL now; the browser is no longer needed.
            browser.close()

        existing = scan_existing(photos_dir)
        to_download, skipped = filter_skipped(items, existing)
        total = len(to_download)

        if total == 0:
            status_q.put(("done", 0, skipped, photos_dir))
            return

        status_q.put(("found", total, skipped))
        status_q.put(("status", f"Downloading {total} new file(s) (skipping {skipped} already saved)..."))

        ctx = make_ssl_ctx()
        saved = 0
        for i, item in enumerate(to_download, start=1):
            # one retry on failure, then move on
            ok = download_file(item["url"], photos_dir, item["filename"], ctx)
            if not ok:
                ok = download_file(item["url"], photos_dir, item["filename"], ctx)
            if ok:
                saved += 1
            status_q.put(("progress", i, total, item["filename"], saved))

        status_q.put(("done", saved, skipped, photos_dir))
    except Exception as e:
        status_q.put(("fatal", f"Unexpected error:\n{e}"))


class App:
    def __init__(self, root):
        self.root = root
        root.title("Kindertales Downloader")
        root.geometry("480x260")
        root.resizable(False, False)

        self.status = tk.StringVar(value="Starting...")
        tk.Label(root, textvariable=self.status, wraplength=450, justify="left").pack(pady=(20, 10), padx=20)

        self.bar = ttk.Progressbar(root, orient="horizontal", length=420, mode="indeterminate")
        self.bar.pack(pady=10)
        self.bar.start(15)

        self.detail = tk.StringVar(value="")
        tk.Label(root, textvariable=self.detail, wraplength=450, justify="left", fg="gray").pack(pady=5, padx=20)

        self.open_btn = tk.Button(root, text="Open Photos folder", state="disabled", command=self.open_folder)
        self.open_btn.pack(pady=10)
        self._final_dir = None

        self.q = queue.Queue()
        threading.Thread(target=run_worker, args=(self.q,), daemon=True).start()
        self.poll()

    def open_folder(self):
        if self._final_dir and os.path.isdir(self._final_dir):
            os.startfile(self._final_dir)

    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                self.handle(msg)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def handle(self, msg):
        kind = msg[0]
        if kind == "status":
            self.status.set(msg[1])
        elif kind == "found":
            total, skipped = msg[1], msg[2]
            self.bar.stop()
            self.bar.configure(mode="determinate", maximum=total, value=0)
        elif kind == "progress":
            i, total, filename, saved = msg[1], msg[2], msg[3], msg[4]
            self.bar["value"] = i
            self.detail.set(f"{i} / {total}   (saved {saved})   {filename}")
        elif kind == "done":
            saved, skipped, photos_dir = msg[1], msg[2], msg[3]
            self.bar.stop()
            self.bar.configure(mode="determinate", maximum=1, value=1)
            self.status.set(f"Done! {saved} file(s) saved. ({skipped} were already there.)")
            self.detail.set("You can close this window. Your files are in the Photos folder.")
            self._final_dir = photos_dir
            self.open_btn.configure(state="normal")
            # auto-open the folder so they see their pictures
            try:
                os.startfile(photos_dir)
            except Exception:
                pass
        elif kind == "fatal":
            self.bar.stop()
            self.status.set("Problem: " + msg[1])
            self.detail.set("You can close this window and try again.")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-test the GUI launches (no browser interaction needed yet)**

Run: `python app.py`
Expected: a 480x260 window titled "Kindertales Downloader" appears; status shows "Starting browser..." then "Browser open. Please LOG IN...". A real Edge window opens to the Kindertales login page. (You can close both windows — this just confirms the GUI + launch path works.)

- [ ] **Step 3: Full end-to-end manual test**

1. Run `python app.py`.
2. In the Edge window that opens, log in and click into a gallery.
3. Within 10 minutes the GUI should switch to "Scanning..." then show a determinate progress bar counting up as files download into `Photos/`.
4. Confirm files appear in `Photos/` with `{date}-{n}.{ext}` names.
5. Close the app, run `python app.py` again, log in, open the **same** gallery → GUI should report "skipping N already saved" and download 0 new.
Expected: first run downloads all items; second run skips them all (resume works).

- [ ] **Step 4: Commit**

```bash
git add app.py
git commit -m "feat(app): tkinter GUI + Playwright worker + resume download"
```

---

## Task 6: `build.bat` and PyInstaller packaging

**Files:**
- Create: `build.bat`

- [ ] **Step 1: Create `build.bat`**

```bat
@echo off
REM One-click build of KindertalesDownloader.exe.
REM Run this on the dev machine; hand the friend dist\KindertalesDownloader.exe
REM (plus an empty Photos folder, though the app creates one if missing).

echo Cleaning previous build...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul

echo Building KindertalesDownloader.exe (this can take a minute)...
pyinstaller --noconfirm --onefile --windowed ^
  --name KindertalesDownloader ^
  --add-data "fetch_gallery.js;." ^
  --collect-all playwright ^
  app.py

if errorlevel 1 (
  echo.
  echo BUILD FAILED. See messages above.
  pause
  exit /b 1
)

echo.
echo BUILD OK. Output: dist\KindertalesDownloader.exe
pause
```

- [ ] **Step 2: Run the build**

Run (in a regular cmd/terminal): `build.bat`
Expected: ends with `BUILD OK. Output: dist\KindertalesDownloader.exe`, and `dist\KindertalesDownloader.exe` exists.

- [ ] **Step 3: Verify the produced exe actually launches and drives a browser**

This is the critical PyInstaller/Playwright packaging check.
1. Double-click `dist\KindertalesDownloader.exe`. Note: `--onefile` takes ~5-10s to extract before the window appears.
2. The GUI window appears and an Edge window opens to the Kindertales login page.
3. (Optional but recommended) Log in + open a gallery and confirm at least a few files download, to prove the bundled `fetch_gallery.js` resolves correctly under `_MEIPASS`.

If the exe fails with a Playwright/driver error, add `--collect-submodules playwright` to the `pyinstaller` line in `build.bat` and rebuild.

- [ ] **Step 4: Hand-off package**

Copy `dist\KindertalesDownloader.exe` to a fresh folder (e.g. `KindertalesDownloader/`) and add an empty `Photos\` folder next to it. This is the artifact you give your friend. (The app creates `Photos\` itself if missing, but shipping it makes the save location obvious.)

- [ ] **Step 5: Commit**

```bash
git add build.bat
git commit -m "build: PyInstaller one-file windowed build with playwright collect-all"
```

---

## Done criteria

- `python -m pytest -q` → all core tests pass.
- `dist\KindertalesDownloader.exe` exists, launches with a double-click (no console), opens Edge, auto-detects a gallery, downloads into `Photos/`, auto-opens the folder when done.
- Re-running against the same gallery skips all already-downloaded files.
- `server.py` and `fetchScript.js` are gone; `Photos/` is the single save location beside the exe.

## Notes / known risks (from spec, carried forward)

- **PyInstaller + Playwright**: mitigated by `--collect-all playwright`; verified in Task 6 Step 3.
- **Kindertales DOM changes** would break `#gallery_right` / `getActiveMedia()` — out of our control; same selectors as the working original script.
- **`--onefile` startup latency** (~5-10s) is acceptable; the window appears after extraction.
