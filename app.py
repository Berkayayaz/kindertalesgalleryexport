"""Kindertales one-click downloader.

tkinter GUI + Playwright worker thread. Bundled with PyInstaller into a single
KindertalesDownloader.exe. The friend double-clicks, logs in, opens a gallery;
the app auto-detects it, walks the gallery, and downloads each photo/video the
instant it is discovered (before its short-lived CDN link can expire) into the
Photos/ folder beside the exe (skipping any that already exist).
"""
import os
import sys
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError

from core import scan_existing, download_one, make_ssl_ctx

LOGIN_URL = "https://app.kindertales.com/index.php?pg=dashboard"
GALLERY_TIMEOUT_MS = 10 * 60 * 1000  # 10 minutes to log in + open a gallery


def app_dir():
    """Directory the program lives in -- beside the frozen exe/app, or beside this file."""
    if getattr(sys, "frozen", False):
        # When frozen with PyInstaller --onefile on macOS, sys.executable is
        # inside the .app bundle (e.g. .../KindertalesDownloader.app/Contents/
        # MacOS/KindertalesDownloader). We want the Photos folder next to the
        # .app itself, so walk up to the bundle's parent directory.
        exe = os.path.dirname(sys.executable)
        if sys.platform == "darwin" and ".app/Contents/MacOS" in exe.replace("\\", "/"):
            return os.path.dirname(os.path.dirname(os.path.dirname(exe)))
        return exe
    return os.path.dirname(os.path.abspath(__file__))


def open_in_file_manager(path):
    """Open `path` in the OS file manager. Cross-platform (Win/Mac/Linux)."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def resource_path(relative):
    """Resolve a bundled resource (fetch_gallery.js, chromium) under PyInstaller
    _MEIPASS, or in the project dir during development."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def find_chromium_inside(folder):
    """Given the extracted Chromium payload root, find the browser executable
    across platforms/layouts. Playwright's folder name varies by version and
    arch (chrome-win, chrome-win64, chrome-mac, chrome-mac-arm64, chrome-linux),
    so we glob rather than hardcode.
    """
    root = Path(folder)
    if sys.platform == "win32":
        for cand in root.glob("chrome-win*/chrome.exe"):
            return str(cand)
    elif sys.platform == "darwin":
        # Any *.app bundle under any chrome-mac* dir
        for app in root.glob("chrome-mac*/*.app"):
            exe_dir = app / "Contents" / "MacOS"
            if exe_dir.is_dir():
                for f in exe_dir.iterdir():
                    return str(f)
    else:
        for cand in root.glob("chrome-linux*/chrome"):
            return str(cand)
    return None


def _harden_mac_bundle(extract_dir):
    """Make an extracted Chromium .app launchable on macOS.

    Two things can stop it from launching:
    1. Inherited quarantine flags (the payload was downloaded from the
       internet inside our app) -- strip them.
    2. Code-signature validation failure if anything about the bundle changed
       in transit -- re-sign ad-hoc (codesign --sign -), which needs no Apple
       developer account and makes the bundle self-consistent again.
    Best-effort: never raises.
    """
    if sys.platform != "darwin":
        return
    try:
        subprocess.run(
            ["xattr", "-dr", "com.apple.quarantine", extract_dir],
            capture_output=True, timeout=60,
        )
    except Exception:
        pass
    root = Path(extract_dir)
    for app_bundle in root.glob("chrome-mac*/*.app"):
        try:
            subprocess.run(
                ["codesign", "--force", "--deep", "--sign", "-", str(app_bundle)],
                capture_output=True, timeout=300,
            )
        except Exception:
            pass


def extract_payload(extract_dir):
    """Extract the bundled Chromium tarball into extract_dir.

    Returns True on success, False otherwise. On macOS also strips quarantine
    and re-signs the .app bundles (see _harden_mac_bundle).
    """
    payload = resource_path("chromium_payload.tar.gz")
    if not os.path.exists(payload):
        return False
    try:
        import tarfile
        os.makedirs(extract_dir, exist_ok=True)
        with tarfile.open(payload, "r:gz") as tf:
            try:
                tf.extractall(extract_dir, filter="data")
            except TypeError:  # Python < 3.12 has no filter kwarg
                tf.extractall(extract_dir)
        _harden_mac_bundle(extract_dir)
        return True
    except Exception:
        return False


# Bump whenever the payload format or extraction logic changes in a way that
# makes old caches unusable (e.g. the broken zip-based cache of v1). A stale
# cache is wiped and re-extracted automatically.
CACHE_VERSION = "tar-v2"


def get_chromium_exe():
    """Return the path to a usable Chromium executable.

    Frozen app: Chromium ships inside the app as chromium_payload.tar.gz; we
    extract it once into a versioned cache beside the app. If the cache is
    from an older payload format, it is wiped and rebuilt.
    Dev mode: use Playwright's default-installed Chromium (returns None).
    """
    if not getattr(sys, "frozen", False):
        return None  # dev: let Playwright resolve its own install

    cache_root = os.path.join(app_dir(), ".chromium_cache")
    marker = os.path.join(cache_root, "version.txt")
    extracted = os.path.join(cache_root, "chromium")

    def cache_is_current():
        try:
            with open(marker, "r", encoding="utf-8") as f:
                return f.read().strip() == CACHE_VERSION
        except OSError:
            return False

    if cache_is_current():
        exe = find_chromium_inside(extracted)
        if exe:
            return exe

    # Missing, incomplete, or stale-format cache: rebuild from scratch.
    shutil.rmtree(cache_root, ignore_errors=True)
    if not extract_payload(extracted):
        return None
    try:
        os.makedirs(cache_root, exist_ok=True)
        with open(marker, "w", encoding="utf-8") as f:
            f.write(CACHE_VERSION)
    except OSError:
        pass

    found = find_chromium_inside(extracted)
    if found and sys.platform != "win32":
        try:
            os.chmod(found, 0o755)
        except OSError:
            pass
    return found


def launch_browser(playwright):
    """Launch the Chromium bundled with the app (no dependency on a system Edge
    or Chrome). The build bundles Playwright's Chromium so this works on any
    machine regardless of what browsers are installed (including Safari-only Macs).
    """
    try:
        exe = get_chromium_exe()
        if exe:
            return playwright.chromium.launch(headless=False, executable_path=exe)
        # Dev fallback: use Playwright's default installed Chromium.
        return playwright.chromium.launch(headless=False)
    except Exception as e:
        raise RuntimeError(f"Could not start the bundled Chromium browser: {e}") from e


def run_worker(status_q):
    """Background thread: drive the browser and download each item in real time.

    Architecture note: downloads happen INSIDE the gallery walk, not after it.
    The CDN links Kindertales serves are short-lived, so each URL must be
    fetched the moment it appears. We expose window.downloadItem(url, filename)
    to the page via Playwright; the injected JS awaits it per item before
    clicking "next". Posts (kind, *args) tuples to status_q for the GUI.
    """
    log_path = os.path.join(app_dir(), "debug.log")
    def log(msg):
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    try:
        log("worker start")
        photos_dir = os.path.join(app_dir(), "Photos")
        os.makedirs(photos_dir, exist_ok=True)
        log(f"photos_dir={photos_dir}")

        existing = scan_existing(photos_dir)
        ctx = make_ssl_ctx()
        counters = {"ok": 0, "skipped": 0, "failed": 0, "seen": 0}

        status_q.put(("status", "Starting browser..."))
        with sync_playwright() as p:
            browser = launch_browser(p)
            log("browser launched")
            page = browser.new_page()

            # Expose a Python callback the gallery JS calls PER ITEM. Returning
            # a string status lets the JS classify the result. This runs on a
            # Playwright-managed thread, so we only touch thread-safe state
            # (the counters dict, existing set, status_q).
            def download_item(url, filename):
                counters["seen"] += 1
                log(f"download_item #{counters['seen']} {filename} {url[:80]}...")
                try:
                    result = download_one(
                        {"url": url, "filename": filename},
                        photos_dir, existing, ctx, retries=1,
                    )
                except Exception as e:
                    log(f"  download_one raised: {e}")
                    result = {"status": "failed", "filename": filename}

                st = result["status"]
                counters[st] = counters.get(st, 0) + 1
                status_q.put(("item", counters["seen"], filename, st,
                              counters["ok"], counters["skipped"], counters["failed"]))
                log(f"  -> {st}")
                # Map to the value the JS expects: 'skipped' | True (ok) | False (failed)
                return "skipped" if st == "skipped" else (st == "ok")

            page.expose_function("downloadItem", download_item)
            log("exposed window.downloadItem")

            page.goto(LOGIN_URL)
            status_q.put(("status", "Browser open. Please LOG IN, then click into a gallery."))
            log(f"navigated to {LOGIN_URL}")

            try:
                page.wait_for_selector("#gallery_right", timeout=GALLERY_TIMEOUT_MS)
            except PWTimeoutError:
                status_q.put(("fatal", "No gallery was opened in time.\nOpen a gallery in the browser, then run again."))
                browser.close()
                return

            log("gallery detected, injecting JS")
            status_q.put(("status", "Gallery detected. Downloading as it walks... (each item saved immediately)"))
            status_q.put(("walking", len(existing)))  # switch bar to determinate-ish

            js = Path(resource_path("fetch_gallery.js")).read_text(encoding="utf-8")
            try:
                summary = page.evaluate(js)
            except Exception as e:
                log(f"evaluate raised: {e}")
                status_q.put(("fatal", f"Could not read the gallery:\n{e}"))
                browser.close()
                return

            log(f"walk done: {summary}")
            status_q.put(("done", summary.get("ok", counters["ok"]),
                          summary.get("skipped", counters["skipped"]),
                          summary.get("failed", counters["failed"]),
                          photos_dir))
            browser.close()
    except Exception as e:
        log(f"worker fatal: {e}")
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
            open_in_file_manager(self._final_dir)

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
        elif kind == "walking":
            # Gallery walk has started. We don't know the total up front
            # (items are discovered one at a time), so show an indeterminate
            # "working" bar and a running counter via 'item' messages.
            self.bar.stop()
            self.bar.configure(mode="indeterminate")
            self.bar.start(15)
        elif kind == "item":
            i, filename, st, ok, skipped, failed = msg[1], msg[2], msg[3], msg[4], msg[5], msg[6]
            self.detail.set(
                f"#{i}  {filename}  [{st}]   |  saved {ok} · skipped {skipped} · failed {failed}"
            )
        elif kind == "done":
            saved, skipped, failed, photos_dir = msg[1], msg[2], msg[3], msg[4]
            self.bar.stop()
            self.bar.configure(mode="determinate", maximum=1, value=1)
            extra = f" ({failed} failed)" if failed else ""
            self.status.set(f"Done! {saved} file(s) saved. ({skipped} were already there.){extra}")
            self.detail.set("You can close this window. Your files are in the Photos folder.")
            self._final_dir = photos_dir
            self.open_btn.configure(state="normal")
            # auto-open the folder so they see their pictures
            open_in_file_manager(photos_dir)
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
