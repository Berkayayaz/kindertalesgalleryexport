# Kindertales Gallery Downloader

A one-click app to download all photos and videos from a Kindertales childcare
gallery. Built for a non-technical friend: double-click, log in, open a gallery,
and it saves everything to a `Photos/` folder beside the app.

## For end users (your friend)

You only need **one file** — the app for your operating system. Download it from
the [GitHub Actions builds](../../actions) (see "Downloading a build" below).

- **Windows:** `KindertalesDownloader.exe` + an empty `Photos/` folder next to it.
- **macOS:** unzip `KindertalesDownloader-macos.zip`, then drag
  `KindertalesDownloader.app` next to an empty `Photos/` folder.

Requirements: **None!** The app bundles its own Chromium browser, so it works
on any Windows or macOS machine regardless of what browsers are installed
(including Safari-only Macs). No Python, no console, no setup.

> The app is large (~230 MB) because it includes a full browser. This is the
> trade-off for "works on any machine, no installs."

### How to use it

1. Double-click the app.
2. It opens your browser to the Kindertales login page. **Log in.**
3. **Open a gallery** (click into any one).
4. The app auto-detects the gallery and starts saving every photo/video to
   `Photos/` immediately, as it walks through the gallery.
5. When done, the `Photos/` folder opens automatically. Close the app.

**Re-running skips already-downloaded files** — safe to restart if interrupted.

> **First launch is slow (~5–10 seconds).** A one-file app has to unpack itself
> before the window appears. It's not frozen — just wait.
>
> **Windows SmartScreen** may warn the first time. Click *More info → Run anyway*.
> This is normal for any unsigned app a friend sends you.

---

## Downloading a build (GitHub Actions)

The compiled apps are **not** stored in this repo — GitHub builds them fresh on
real Windows and macOS machines in the cloud.

1. Go to the **[Actions tab](../../actions)** of this repo.
2. Click the most recent **"Build KindertalesDownloader"** run.
3. Scroll to the **Artifacts** section at the bottom.
4. Download `KindertalesDownloader-windows` and/or `KindertalesDownloader-macos`.
5. Unzip the downloaded file.

---

## For developers

### Run from source

```bash
pip install -r requirements.txt
python -m playwright install chromium   # only needed once
python app.py
```

### Build locally (produces .exe on Windows, .app on macOS)

```bash
pip install pyinstaller
python build.py
```

Output lands in `dist/`. The `--add-data` separator is handled automatically
(`;` on Windows, `:` on macOS).

### Run tests

```bash
python -m pytest -q
```

### How it works

- `app.py` — tkinter GUI + Playwright worker. Launches a Chromium browser
  **bundled with the app** (no dependency on a system Edge/Chrome/Safari),
  auto-detects an open gallery, and exposes a `window.downloadItem(url,
  filename)` callback to the page.
- `fetch_gallery.js` — injected into the gallery page. Walks the gallery by
  clicking `#gallery_right`, and for each item **immediately** asks Python to
  download it (before its short-lived CDN link can expire), then advances.
- `core.py` — pure, tested helpers: resume logic, atomic downloads, SSL context.

### Project layout

```
app.py              # GUI + Playwright orchestration (entry point)
core.py             # Pure helpers (scan_existing, download_one, ...)
fetch_gallery.js    # Injected gallery-walker
build.py            # Cross-platform PyInstaller build
tests/              # pytest unit tests for core.py
.github/workflows/  # CI: builds Windows + macOS on every push
```
