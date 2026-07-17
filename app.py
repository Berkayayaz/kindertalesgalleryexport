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
