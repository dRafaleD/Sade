import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from sade import main
from sharing_tools import CleanLink, clean_link, expected_digest, sha256_file


class LinkTests(unittest.TestCase):
    def test_only_tracking_keys_are_removed_and_other_encoding_stays_intact(self):
        result = clean_link("https://example.org/p?UTM_source=x&q=a%20b&x=1&fbclid=y&x=2#part")
        self.assertEqual(result, CleanLink("https://example.org/p?q=a%20b&x=1&x=2#part", removed=2))

    def test_encoded_keys_are_detected_and_empty_query_can_be_removed(self):
        self.assertEqual(clean_link("https://example.org/?%75tm_medium=email#top"),
                         CleanLink("https://example.org/#top", removed=1))

    def test_recognized_signed_links_are_preserved(self):
        url = "https://example.org/?utm_source=x&X-Amz-Signature=sample&key=1"
        self.assertEqual(clean_link(url), CleanLink(url, signed=True))

    def test_invalid_urls_are_rejected(self):
        for url in ("file:///secret", "https:///secret", "https://example.org:bad/?q=1", "https://example.org/\n"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                clean_link(url)


class FileHashTests(unittest.TestCase):
    def test_known_sha256_and_expected_validation(self):
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "file.dat"
            path.write_bytes(b"abc")
            self.assertEqual(sha256_file(path), digest)
            self.assertEqual(path.read_bytes(), b"abc")
            with self.assertRaises(ValueError):
                sha256_file(Path(tmp))
        self.assertEqual(expected_digest(digest.upper()), digest)
        with self.assertRaises(ValueError):
            expected_digest("123")
