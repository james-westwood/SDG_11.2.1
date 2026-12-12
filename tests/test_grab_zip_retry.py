"""FIX-09: data_ingest.grab_zip retries, checks status and Content-Length, and renames only when complete.

No network: requests.get and requests.Session are replaced with a scripted fake, and time.sleep is
recorded instead of run. Each scripted response is either a FakeResponse (its iter_content may raise
part way through) or an exception raised by the request itself.

Behaviour required (prd.json FIX-09, plus QA follow-up):
  - raise_for_status is honoured. 4xx is not retried (1 call). 5xx is retried (3 calls, then raise).
  - the body streams to `<zip>.part`; the final name appears only after a complete download.
  - up to 3 attempts in total, with a sleep between attempts.
  - a Content-Length mismatch is a failed attempt and is retried; the check uses wire bytes, so a
    gzip-encoded body whose Content-Length is the compressed size is accepted.
  - KeyboardInterrupt propagates immediately: no retry, no .part, no final file.
Resume via Range is out of scope (restart is acceptable) and is not tested.
"""

from __future__ import annotations

import gzip
import os
import time
from pathlib import Path

import pytest
import requests
from requests.structures import CaseInsensitiveDict

import data_ingest as di

REPO_ROOT = Path(__file__).resolve().parent.parent
URL = "https://example.test/bods-timetable.zip"
FILE_NM = "bus_timetable_test"

# Deterministic 1 MB payload covering every byte value, so a wrong byte or a dropped chunk shows.
GOOD = bytes(range(256)) * 4000


def _split(data: bytes, size: int) -> list[bytes]:
    return [data[i:i + size] for i in range(0, len(data), size)]


class FakeRaw:
    """Stand-in for urllib3's response.raw. tell() reports wire (undecoded) bytes read."""

    def __init__(self, wire_bytes: int):
        self._wire_bytes = wire_bytes

    def tell(self) -> int:
        return self._wire_bytes


class FakeResponse:
    """Stand-in for requests.Response in streaming mode.

    chunks: the decoded body pieces yielded by iter_content, in order.
    wire_bytes: bytes on the wire (raw.tell()). Defaults to the total of chunks.
    error: if set, raised after the last chunk (a connection dropped mid-body).
    on_chunk: optional callable run before each chunk is yielded (used to inspect the disk mid-stream).
    """

    def __init__(self, chunks, status_code=200, headers=None, error=None, on_chunk=None,
                 wire_bytes=None):
        self.chunks = list(chunks)
        self.status_code = status_code
        self.headers = CaseInsensitiveDict(headers or {})
        self.error = error
        self.on_chunk = on_chunk
        self.closed = False
        if wire_bytes is None:
            wire_bytes = sum(len(c) for c in self.chunks)
        self.raw = FakeRaw(wire_bytes)

    def raise_for_status(self):
        if 400 <= self.status_code < 600:
            raise requests.HTTPError(f"{self.status_code} Error", response=self)

    def iter_content(self, chunk_size=1, decode_unicode=False):
        for chunk in self.chunks:
            if self.on_chunk is not None:
                self.on_chunk()
            yield chunk
        if self.error is not None:
            raise self.error

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False


class FakeHTTP:
    """Scripted replacement for requests.get / requests.Session().get."""

    def __init__(self, script):
        self._script = list(script)
        self.calls = []

    def get(self, url, *args, **kwargs):
        self.calls.append((url, kwargs))
        if not self._script:
            raise AssertionError(f"more requests than scripted (call {len(self.calls)})")
        item = self._script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def session(self):
        return FakeSession(self)


class FakeSession:
    def __init__(self, http):
        self._http = http
        self.headers = CaseInsensitiveDict()

    def get(self, url, *args, **kwargs):
        return self._http.get(url, *args, **kwargs)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list:
    """Record every time.sleep call instead of waiting. Backoff tests assert on this list."""
    recorded: list = []
    monkeypatch.setattr(time, "sleep", lambda seconds: recorded.append(seconds))
    return recorded


@pytest.fixture
def install_http(monkeypatch: pytest.MonkeyPatch):
    """Route requests.get and requests.Session to a FakeHTTP built from a script."""

    def _install(script) -> FakeHTTP:
        http = FakeHTTP(script)
        monkeypatch.setattr(requests, "get", http.get)
        monkeypatch.setattr(requests, "Session", lambda *a, **k: http.session())
        return http

    return _install


@pytest.fixture
def zip_path(tmp_path: Path) -> Path:
    return tmp_path / "bus_timetable.zip"


def _part(zip_path: Path) -> Path:
    return zip_path.with_name(zip_path.name + ".part")


@pytest.mark.parametrize(
    "status, expected_calls, expected_sleeps",
    [
        (403, 1, 0),  # client errors are not retried
        (404, 1, 0),
        (500, 3, 2),  # server errors are retried: 3 attempts in total, 2 backoff sleeps
        (503, 3, 2),
    ],
)
def test_http_error_status_raises_with_retry_rule_and_leaves_no_files(
        install_http, zip_path, sleeps, status, expected_calls, expected_sleeps):
    # An error page is an HTML/text body, not a zip. It must raise and never be saved as the zip.
    # Three copies are scripted, so a too-eager retry is caught by the exact call count.
    http = install_http([
        FakeResponse([b"<html>error page</html>"], status_code=status) for _ in range(3)
    ])

    with pytest.raises(requests.HTTPError):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == expected_calls, f"HTTP {status}: wrong number of attempts"
    assert len(sleeps) == expected_sleeps, f"HTTP {status}: wrong number of backoff sleeps"
    assert not zip_path.exists(), "an HTTP error page was saved as the final zip"
    assert not _part(zip_path).exists(), "a .part file was left behind after an HTTP error"


def test_truncated_stream_then_good_stream_gives_full_file_and_no_part(install_http, zip_path):
    # Attempt 1 streams a prefix then the connection drops. Attempt 2 delivers the whole body.
    # While attempt 1 is streaming, the final name must not exist yet.
    final_seen_mid_stream = []

    def probe():
        final_seen_mid_stream.append(zip_path.exists())

    http = install_http([
        FakeResponse(_split(GOOD[:300_000], 100_000),
                     error=requests.exceptions.ChunkedEncodingError("Connection broken"),
                     on_chunk=probe),
        FakeResponse(_split(GOOD, 300_000)),
    ])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert final_seen_mid_stream, "probe never ran, so the mid-stream check did not happen"
    assert not any(final_seen_mid_stream), "final zip name existed before the download finished"
    assert zip_path.read_bytes() == GOOD, "final zip is not the exact bytes of the good attempt"
    assert not _part(zip_path).exists(), ".part file left behind after success"
    assert len(http.calls) == 2


def test_three_failed_attempts_raise_and_leave_no_final_or_part(install_http, zip_path, sleeps):
    # Every attempt drops after a partial body. Three attempts in total, then a raise.
    # The partial bytes from the failed attempts must not survive under either name.
    http = install_http([
        FakeResponse(_split(GOOD[:300_000], 100_000),
                     error=requests.exceptions.ChunkedEncodingError("Connection broken"))
        for _ in range(3)
    ])

    with pytest.raises(requests.exceptions.RequestException):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 3, "expected exactly 3 attempts"
    assert not zip_path.exists(), "a partial zip was renamed to the final name"
    assert not _part(zip_path).exists(), ".part file left behind after final failure"
    assert len(sleeps) == 2, "expected one backoff sleep between each pair of attempts"
    assert all(s > 0 for s in sleeps)


def test_content_length_mismatch_counts_as_failure_and_retries(install_http, zip_path):
    # The server promises len(GOOD) bytes but the first stream ends early with no exception.
    # That must be a failed attempt. The second attempt delivers everything.
    headers = {"Content-Length": str(len(GOOD))}
    http = install_http([
        FakeResponse(_split(GOOD[:500_000], 100_000), headers=headers),
        FakeResponse(_split(GOOD, 200_000), headers=headers),
    ])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 2, "a Content-Length mismatch was not retried"
    assert zip_path.read_bytes() == GOOD
    assert not _part(zip_path).exists()


def test_content_length_mismatch_on_every_attempt_raises_incomplete_download_and_leaves_no_files(
        install_http, zip_path):
    headers = {"Content-Length": str(len(GOOD))}
    http = install_http([
        FakeResponse(_split(GOOD[:500_000], 100_000), headers=headers) for _ in range(3)
    ])

    with pytest.raises(di.IncompleteDownload):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 3
    assert not zip_path.exists()
    assert not _part(zip_path).exists()


def test_gzip_encoded_body_checked_against_wire_bytes_succeeds_first_try(install_http, zip_path, sleeps):
    # Content-Length is the compressed size on the wire, while iter_content yields the decoded
    # body, which is larger. The length check must use raw wire bytes, so this is not a mismatch.
    wire = gzip.compress(GOOD)
    assert len(wire) < len(GOOD), "fixture must compress, or the test proves nothing"
    headers = {"Content-Length": str(len(wire)), "Content-Encoding": "gzip"}
    http = install_http([
        FakeResponse(_split(GOOD, 300_000), headers=headers, wire_bytes=len(wire)),
    ])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 1, "a gzip body was treated as a Content-Length mismatch"
    assert sleeps == []
    assert zip_path.read_bytes() == GOOD
    assert not _part(zip_path).exists()


def test_success_on_first_try_writes_exact_bytes(install_http, zip_path, sleeps):
    headers = {"Content-Length": str(len(GOOD))}
    http = install_http([FakeResponse(_split(GOOD, 300_000), headers=headers)])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert zip_path.read_bytes() == GOOD
    assert len(http.calls) == 1
    assert not _part(zip_path).exists()
    assert sleeps == [], "a first-try success should not back off"


def test_stream_without_content_length_is_accepted_when_complete(install_http, zip_path):
    # Content-Length is checked only when the server gives one.
    http = install_http([FakeResponse(_split(GOOD, 300_000))])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert zip_path.read_bytes() == GOOD
    assert len(http.calls) == 1


def test_keyboard_interrupt_during_stream_propagates_without_retry(install_http, zip_path, sleeps):
    # Ctrl-C is not a network fault. It must stop the run at once, with no retry and no files.
    http = install_http([
        FakeResponse(_split(GOOD[:300_000], 100_000), error=KeyboardInterrupt()),
        FakeResponse(_split(GOOD, 300_000)),
    ])

    with pytest.raises(KeyboardInterrupt):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 1, "KeyboardInterrupt was retried"
    assert sleeps == []
    assert not zip_path.exists()
    assert not _part(zip_path).exists()


def test_failed_download_does_not_overwrite_existing_zip(install_http, zip_path):
    # The rename is the only write to the final name, so a failed fetch must leave an old zip alone.
    zip_path.write_bytes(b"OLD ZIP CONTENTS")
    install_http([
        FakeResponse([b"gateway"], status_code=502) for _ in range(3)
    ])

    with pytest.raises(requests.HTTPError):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert zip_path.read_bytes() == b"OLD ZIP CONTENTS"
    assert not _part(zip_path).exists()


def test_limitations_entry_for_bus_download_retry_is_removed():
    # Acceptance criterion: the limitations entry for this task is removed once the fix lands.
    text = (REPO_ROOT / "docs" / "limitations.md").read_text(encoding="utf-8")
    assert "The bus timetable download has no retry" not in text


def test_gzip_body_with_fewer_wire_bytes_than_content_length_is_incomplete_after_three_attempts(
        install_http, zip_path, sleeps):
    # The server promises the compressed size, but the wire carried fewer bytes than promised.
    # Every attempt is short, so after 3 attempts IncompleteDownload is raised and nothing is left.
    wire = gzip.compress(GOOD)
    headers = {"Content-Length": str(len(wire)), "Content-Encoding": "gzip"}
    http = install_http([
        FakeResponse(_split(GOOD, 300_000), headers=headers, wire_bytes=len(wire) - 1000)
        for _ in range(3)
    ])

    with pytest.raises(di.IncompleteDownload):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 3
    assert len(sleeps) == 2
    assert not zip_path.exists()
    assert not _part(zip_path).exists()


def test_os_error_during_cleanup_of_404_does_not_mask_the_original_http_error(
        install_http, zip_path, monkeypatch):
    # Deleting the .part file fails with OSError. The HTTPError that caused the failure must win.
    attempted = []

    def _fail(path, *args, **kwargs):
        attempted.append(path)
        raise OSError(f"simulated cleanup failure for {path}")

    monkeypatch.setattr(os, "remove", _fail)
    install_http([FakeResponse([b"not found"], status_code=404)])

    with pytest.raises(requests.HTTPError) as excinfo:
        di.grab_zip(FILE_NM, URL, zip_path)

    assert attempted, "the cleanup path was never reached, so the test proves nothing"
    assert type(excinfo.value) is requests.HTTPError, "original error was replaced"


def test_os_error_during_cleanup_after_three_stream_failures_keeps_the_original_error_type(
        install_http, zip_path, monkeypatch):
    attempted = []

    def _fail(path, *args, **kwargs):
        attempted.append(path)
        raise OSError(f"simulated cleanup failure for {path}")

    monkeypatch.setattr(os, "remove", _fail)
    install_http([
        FakeResponse(_split(GOOD[:300_000], 100_000),
                     error=requests.exceptions.ChunkedEncodingError("Connection broken"))
        for _ in range(3)
    ])

    with pytest.raises(requests.exceptions.ChunkedEncodingError) as excinfo:
        di.grab_zip(FILE_NM, URL, zip_path)

    assert attempted, "the cleanup path was never reached, so the test proves nothing"
    assert type(excinfo.value) is requests.exceptions.ChunkedEncodingError, "original error was replaced"


@pytest.mark.parametrize("transient", [
    requests.exceptions.ConnectionError("connection reset before headers"),
    requests.exceptions.Timeout("read timed out"),
])
def test_connection_level_failure_on_first_request_is_retried_and_succeeds(
        install_http, zip_path, sleeps, transient):
    headers = {"Content-Length": str(len(GOOD))}
    http = install_http([
        transient,
        FakeResponse(_split(GOOD, 300_000), headers=headers),
    ])

    di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 2
    assert len(sleeps) == 1
    assert zip_path.read_bytes() == GOOD
    assert not _part(zip_path).exists()


@pytest.mark.parametrize("bad_request", [
    requests.exceptions.InvalidURL("not a valid URL"),
    requests.exceptions.MissingSchema("no scheme supplied"),
])
def test_permanent_request_errors_are_not_retried(install_http, zip_path, sleeps, bad_request):
    # A malformed URL cannot succeed on a second try. The scripted good response would be used
    # only if the code retried, so a retry would turn this into a success and fail the test.
    http = install_http([
        bad_request,
        FakeResponse(_split(GOOD, 300_000)),
    ])

    with pytest.raises(type(bad_request)):
        di.grab_zip(FILE_NM, URL, zip_path)

    assert len(http.calls) == 1, "a permanent request error was retried"
    assert sleeps == []
    assert not zip_path.exists()
    assert not _part(zip_path).exists()
