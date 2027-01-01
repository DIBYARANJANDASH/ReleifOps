"""Which uploads are accepted, decided from the bytes and never from the client's claims."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FileType:
    content_type: str
    extension: str


def detect_file_type(data: bytes) -> FileType | None:
    if data.startswith(b"\xff\xd8\xff"):
        return FileType("image/jpeg", "jpg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileType("image/png", "png")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return FileType("image/webp", "webp")
    if data.startswith(b"%PDF-"):
        return FileType("application/pdf", "pdf")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    # Plain text only: no binary control characters, and nothing a browser would run.
    if not text.strip() or any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        return None
    if text.lstrip("\ufeff \r\n\t").startswith("<"):
        return None
    return FileType("text/plain", "txt")
