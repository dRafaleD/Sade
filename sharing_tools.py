"""Offline helpers for links and file integrity checks."""

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote_plus, urlsplit


INVALID_LINK = "Enter a complete HTTP or HTTPS link without spaces."
INVALID_DIGEST = "Expected SHA-256 must contain exactly 64 hexadecimal characters."
READ_ERROR = "Could not read a regular file."
CHANGED_FILE = "The file changed while being read. Try again."

TRACKING_KEYS = frozenset({
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "twclid",
    "ttclid", "igshid", "mc_cid", "mc_eid",
})
SIGNED_KEYS = frozenset({"sig", "signature", "oauth_signature", "x-amz-signature", "x-goog-signature"})


@dataclass(frozen=True)
class CleanLink:
    url: str
    removed: int = 0
    signed: bool = False


def clean_link(url: str) -> CleanLink:
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        raise ValueError(INVALID_LINK)
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError
        _ = parts.port
    except ValueError as exc:
        raise ValueError(INVALID_LINK) from exc

    main, fragment_separator, fragment = url.partition("#")
    path, query_separator, query = main.partition("?")
    if not query_separator:
        return CleanLink(url)
    fields = query.split("&")
    keys = [unquote_plus(field.partition("=")[0]).casefold() for field in fields]
    if any(key in SIGNED_KEYS for key in keys):
        return CleanLink(url, signed=True)
    kept = [field for field, key in zip(fields, keys) if not (key.startswith("utm_") or key in TRACKING_KEYS)]
    removed = len(fields) - len(kept)
    if not removed:
        return CleanLink(url)
    suffix = "?" + "&".join(kept) if any(kept) else ""
    return CleanLink(path + suffix + fragment_separator + fragment, removed=removed)


def expected_digest(value: str) -> str:
    if re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise ValueError(INVALID_DIGEST)
    return value.lower()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        if not path.is_file():
            raise ValueError(READ_ERROR)
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError(READ_ERROR)
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise ValueError(READ_ERROR) from exc
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(CHANGED_FILE)
    return digest.hexdigest()
