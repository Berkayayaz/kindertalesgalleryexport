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
