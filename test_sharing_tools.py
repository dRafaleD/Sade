import io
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



class SharingCliTests(unittest.TestCase):
    def test_turkish_signed_link_warning_stays_off_standard_output(self):
        url = "https://example.org/?sig=abc&utm_source=ads"
        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(["link", url, "--lang", "tr"]), 0)
        self.assertEqual(output.getvalue().strip(), url)
        self.assertIn("Bağlantı değiştirilmedi", error.getvalue())

    def test_hash_mismatch_returns_nonzero_and_prints_actual_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.txt"
            path.write_text("show me", encoding="utf8")
            with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["hash", str(path), "--expect", "0" * 64]), 1)
            self.assertEqual(output.getvalue().strip(), sha256_file(path))
            self.assertIn("SHA-256 does not match", error.getvalue())

    def test_stdin_batch_keeps_processing_without_echoing_invalid_input(self):
        lines = io.StringIO(
            "https://example.org/?utm_source=x\n"
            "private invalid text\n"
            "\n"
            "https://example.org/?sig=test&utm_medium=x\n"
        )
        with (
            patch("sade.sys.stdin", lines),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as error,
        ):
            self.assertEqual(main(["link", "--stdin", "--lang", "tr"]), 1)
        self.assertEqual(output.getvalue().splitlines(), [
            "https://example.org/", "https://example.org/?sig=test&utm_medium=x",
        ])
        self.assertIn("Satır 2:", error.getvalue())
        self.assertIn("Satır 4:", error.getvalue())
        self.assertNotIn("private invalid text", error.getvalue())
