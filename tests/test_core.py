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
