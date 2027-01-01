import pytest

from app.domain.files import detect_file_type
from app.providers.storage import LocalStorage


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\xff\xd8\xff\xe0rest", "image/jpeg"),
        (b"RIFF\x00\x00\x00\x00WEBPrest", "image/webp"),
        (b"%PDF-1.7", "application/pdf"),
        ("ବନ୍ୟା\nflood".encode(), "text/plain"),
    ],
)
def test_detected_from_content(data, expected):
    assert detect_file_type(data).content_type == expected


@pytest.mark.parametrize("data", [b"\x00\x01", b"   ", b"  <svg/>", b"\xef\xbb\xbf<html>"])
def test_refused(data):
    assert detect_file_type(data) is None


def test_storage_stays_in_its_folder_and_never_overwrites(tmp_path):
    storage = LocalStorage(tmp_path / "files")
    storage.put("a/b.txt", b"one")
    with pytest.raises(FileExistsError):
        storage.put("a/b.txt", b"two")
    for key in ("../outside.txt", "a/../../outside.txt"):
        with pytest.raises(ValueError):
            storage.put(key, b"x")
