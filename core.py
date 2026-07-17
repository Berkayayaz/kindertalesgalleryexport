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
