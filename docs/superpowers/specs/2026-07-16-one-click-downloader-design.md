# One-Click Kindertales Downloader — Design

**Date:** 2026-07-16
**Status:** Draft (pending user approval)

## Problem

The existing workflow requires three manual, technical steps:

1. Run `server.py` (needs Python + standard library only, but still a "run a script" step).
2. Log into `app.kindertales.com`, navigate to a gallery.
3. Open the browser console and paste `fetchScript.js`.

A non-technical friend cannot do steps 1 and 3. We need a single double-clickable artifact (`.exe`) that handles everything after login, with no console and no Python install.

## Goals

- **One double-click.** The friend runs a single `.exe`. No Python, no libraries, no console.
- **No new installs.** Uses the friend's already-installed Edge (or Chrome) — nothing extra to download.
- **No console / no JS pasting.** A small GUI window guides them; the JS is injected automatically.
- **Fixed, predictable save location.** Downloads land in the `Photos` folder beside the `.exe`. That folder is auto-opened when finished.
- **Resumable.** Re-running skips files that already exist in `Photos`, so restarts (intentional or accidental) don't re-download everything.

## Non-Goals (YAGNI)

- Choosing a save folder per run — fixed `Photos` folder beside the exe, by user decision.
- Authentication automation — the friend logs in themselves; we never touch credentials.
- Parallel/concurrent downloads — sequential is simpler and avoids hammering the CDN.
- Fetching non-gallery media (profile icons, etc.) — gallery items only, as today.
- Cross-platform builds — Windows-only `.exe`; the friend is on Windows.

## Why the localhost relay disappears

The current `server.py` exists for one reason: the browser cannot download the `duploservices` CDN files directly due to cross-origin (CORS) restrictions, so `fetchScript.js` POSTs each URL to `localhost:8000` and Python downloads it via `urllib` (which is not subject to CORS).

Once Playwright is driving the browser, Python obtains the full list of media URLs directly and downloads them itself — no browser fetch involved, no CORS. The relay is therefore **removed entirely**. This removes a moving part, a port, and a failure mode.

## Architecture

A single Python application packaged with PyInstaller into `KindertalesDownloader.exe`. Three logical pieces live in one module (`downloader.py`):

```
KindertalesDownloader.exe (PyInstaller bundle)
├── tkinter GUI          — instructions, progress bar, status, "open folder"
├── Playwright driver    — launches Edge, navigates to login, injects JS
└── Direct downloader    — fetches each CDN URL via urllib → Photos/
```

### The friend's experience

1. Double-click `KindertalesDownloader.exe`.
2. GUI window: *"Opening Kindertales… please log in, then open a gallery."*
3. App launches **Edge** to `https://app.kindertales.com/index.php?pg=dashboard`.
4. Friend logs in normally and clicks into a gallery.
5. App **auto-detects** the gallery (polls the page for `#gallery_right` every ~1s). The moment it appears, fetching begins — no button to press.
6. GUI shows: *"Scanning gallery… found N items"* → then *"Downloading X of Y…"* (and *"Skipping Z already-downloaded"* when resuming).
7. On completion: *"Done! M files saved."* and the `Photos` folder opens automatically. Friend closes the window; browser and exe shut down.

## Components

### `downloader.py` (new, ~250–300 lines)

The whole app in one file. Responsibilities:

- **GUI (tkinter):** a fixed-size window with a status label, a progress bar (`ttk.Progressbar`), and an "Open Photos folder" button (enabled at the end). No menus, no settings.
- **Browser launch:** `p = playwright.chromium.launch(channel="msedge", headless=False, user_data_dir=<beside exe>)`. Falls back to `channel="chrome"` if Edge launch fails. `headless=False` so the friend can see and interact with the login/gallery.
- **Navigation + detection:** `page.goto(LOGIN_URL)`, then poll `page.wait_for_selector("#gallery_right", timeout=...)` (long, ~10 min, with a friendly message if it times out).
- **Gallery extraction:** inject `fetch_gallery.js` (below) via `page.evaluate(...)`. It walks the gallery exactly as today and returns `[{url, filename}, ...]`.
- **Resume filter:** read existing filenames in `Photos/` into a `set`; drop any extracted item whose `filename` is already present.
- **Download loop:** for each remaining item, `urllib.request` the URL (with `User-Agent`, SSL-ignored context as today) and write to `Photos/<filename>`. Update the progress bar per item.
- **Finish:** open the `Photos` folder via `os.startfile(...)`, show completion, close Playwright on window-close.

### `fetch_gallery.js` (refactored from `fetchScript.js`)

Same robust gallery-walking logic — `getActiveMedia()` priority chain (video source → video anchor → large visible image), the "smart wait" loop that detects when the DOM actually updates to a new item, loop-back-to-first detection, date parsing, and extension detection.

**One change:** instead of POSTing each URL to `localhost:8000` inside the loop, it pushes `{url, filename}` onto a results array and continues. At the end it `return`s the array. Everything after that is Python's job.

Filename scheme is **unchanged**: `{date}-{counter}.{ext}` → e.g. `20260716-1.jpg`. This stability is what makes resume safe (same photo → same filename, deterministically).

### `build.bat` (new)

One-click build for the developer (you). Runs:

```
pyinstaller --noconfirm --onefile --windowed ^
  --name KindertalesDownloader ^
  --collect-all playwright ^
  downloader.py
```

- `--windowed` so no console window pops up for the friend.
- `--collect-all playwright` ensures the Playwright Node driver + subprocess bits are bundled (this is the known PyInstaller/Playwright gotcha).
- Output: `dist/KindertalesDownloader.exe`. You hand the friend that single file plus a `Photos` folder (or the app creates `Photos` on first run if missing).

### What gets deleted

- `server.py` — the localhost relay; obsolete now that Python downloads directly.
- `fetchScript.js` — superseded by `fetch_gallery.js` (the in-page logic is preserved, only the transport changes).

## Key Technical Decisions

| Decision | Rationale |
|---|---|
| Playwright over Selenium | Modern, MIT-licensed, simpler async API, clean `evaluate()` for JS injection. |
| `channel="msedge"` with Chrome fallback | Edge is preinstalled on all Windows 10/11 → friend installs nothing. Chrome is the fallback. |
| `headless=False` | The friend must log in and open the gallery themselves; they need to see the page. |
| Dedicated `user_data_dir` beside the exe | Login may persist across runs (bonus convenience). Not guaranteed, never required. |
| Direct `urllib` download (no relay) | Removes `server.py`, a port, and a CORS work-around that no longer applies. |
| Fixed `Photos/` beside exe | Predictable; nothing to misconfigure. App creates it if missing. |
| `--onefile` PyInstaller | One artifact to hand over. Larger and slower to start than `--onedir`, but the friend gets a single file. |

## Resume Logic (added per user request)

- At startup, before downloading, `os.listdir(Photos)` → set of existing filenames.
- For each item returned by the gallery scan, if `item.filename` is in that set, skip it.
- Progress messaging distinguishes skipped vs. downloaded: *"Skipping 23 already-downloaded · Downloading 24 new."*
- Safe because the filename is deterministic per photo: the gallery order is stable (chronological), and the counter increments in that same order, so the same photo always maps to the same `{date}-{counter}` name.
- **Edge case — partial file from an interrupted previous run:** a half-written file would have the final name and be wrongly skipped. Mitigation: download to a `.part` temp file in `Photos/`, then `os.replace` to the final name only on success. A crashed run leaves a `.part` file, which the resume check ignores (final name absent).

## Error Handling

- **Edge and Chrome both missing / launch fails:** GUI shows a clear message: *"Could not start your browser. Please install Microsoft Edge."* Exit cleanly.
- **Gallery not opened within timeout (~10 min):** GUI shows *"Didn't detect a gallery. Open a gallery in the browser, then try again."* Keep the browser open so they can retry.
- **Single image download fails:** retry once after a short delay; if it still fails, log/skip and continue (don't abort the whole run).
- **Browser closed by the friend mid-run:** Playwright throws; caught, GUI shows *"Browser was closed. Run again to resume."* Already-downloaded files are skipped on the next run (resume).
- **`Photos/` missing or not writable:** create it; if creation/writes fail, show the OS error message in the GUI.

## Open Questions

None remaining. All design decisions confirmed with the user:
- Automation level: fully automatic (one exe).
- Interface: simple tkinter GUI.
- Save location: fixed `Photos/` beside exe, auto-opened on completion.
- Resume: yes, skip already-downloaded files (with `.part`-file safety).

## Risks

- **PyInstaller + Playwright packaging** can be finicky; the known fix (`--collect-all playwright`) is built into `build.bat`. Must verify the produced `.exe` actually launches a browser before declaring done.
- **Gallery DOM changes by Kindertales** would break `#gallery_right` detection and `getActiveMedia()`. Out of our control; the selector-based approach is the same as the working script today.
- **`--onefile` startup time** (5–10s to extract to temp) — acceptable; the GUI can show "Starting…" immediately via a splash/early window if it proves annoying.
