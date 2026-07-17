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


import ssl
from core import download_file, make_ssl_ctx, download_one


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


def test_download_one_downloads_when_missing(file_server, tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    item = {"url": f"{file_server}/sample.bin", "filename": "pic.jpg"}
    result = download_one(item, str(dest), set(), make_ssl_ctx())

    assert result == {"status": "ok", "filename": "pic.jpg"}
    assert (dest / "pic.jpg").exists()


def test_download_one_skips_when_already_present(file_server, tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "pic.jpg").write_bytes(b"already-here")
    item = {"url": f"{file_server}/sample.bin", "filename": "pic.jpg"}
    result = download_one(item, str(dest), {"pic.jpg"}, make_ssl_ctx())

    assert result == {"status": "skipped", "filename": "pic.jpg"}
    # Not re-downloaded
    assert (dest / "pic.jpg").read_bytes() == b"already-here"


def test_download_one_fails_after_retries(file_server, tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    item = {"url": f"{file_server}/missing.bin", "filename": "pic.jpg"}
    result = download_one(item, str(dest), set(), make_ssl_ctx(), retries=1)

    assert result == {"status": "failed", "filename": "pic.jpg"}
    assert not (dest / "pic.jpg").exists()
