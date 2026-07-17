"""Pure helpers for the Kindertales downloader.

Kept free of tkinter/Playwright so they can be unit-tested directly.
"""
import os
import ssl
import urllib.request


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


def download_one(item, photos_dir, existing, ctx, retries=1):
    """Download a single {url, filename} item, honoring resume.

    Returns a dict describing the outcome so the GUI can update:
      {"status": "skipped", "filename": ...}     -- already in existing
      {"status": "ok", "filename": ...}          -- downloaded
      {"status": "failed", "filename": ...}      -- retried, still failed
    """
    filename = item["filename"]
    if filename in existing:
        return {"status": "skipped", "filename": filename}

    attempts = retries + 1
    for _ in range(attempts):
        if download_file(item["url"], photos_dir, filename, ctx):
            existing.add(filename)
            return {"status": "ok", "filename": filename}
    return {"status": "failed", "filename": filename}
