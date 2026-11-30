import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from sade import main

try:
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    from photo_privacy import inspect_photo, write_clean_copy
except ImportError:
    Image = None


@unittest.skipUnless(Image is not None and os.name == "nt", "Photo feature needs Windows and Pillow")
class PhotoPrivacyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_jpeg_copy_preserves_display_orientation_but_omits_exif_gps(self):
        source = self.root / "source.jpg"
        output = self.root / "clean.jpg"
        exif = Image.Exif()
        exif[0x0112] = 6
        exif[0x010F] = "Example camera"
        exif[0x8825] = {1: "N", 2: (0.0, 0.0, 0.0)}
        Image.new("RGB", (24, 12)).save(source, exif=exif)
        original = source.read_bytes()
        self.assertEqual(inspect_photo(source), ("JPEG", 24, 12, ["EXIF", "GPS"]))
        write_clean_copy(source, output)
        self.assertEqual(inspect_photo(output), ("JPEG", 12, 24, []))
        self.assertEqual(source.read_bytes(), original)

    def test_png_copy_removes_text_and_retains_palette_transparency(self):
        source = self.root / "source.png"
        output = self.root / "clean.png"
        info = PngInfo()
        info.add_text("Comment", "Fixture text")
        info.add_itxt("XML:com.adobe.xmp", "Fixture XMP")
        image = Image.new("P", (5, 5))
        image.putpalette([0, 0, 0, 255, 255, 255])
        image.putpixel((1, 1), 1)
        image.save(source, pnginfo=info, transparency=0)

        self.assertEqual(inspect_photo(source)[3], ["XMP", "Comments or text"])
        write_clean_copy(source, output)
        self.assertEqual(inspect_photo(output)[3], [])
        with Image.open(source) as original, Image.open(output) as clean:
            self.assertEqual(original.convert("RGBA").tobytes(), clean.convert("RGBA").tobytes())

    def test_existing_destination_and_original_are_never_overwritten(self):
        source = self.root / "source.png"
        output = self.root / "existing.png"
        Image.new("RGB", (4, 4)).save(source)
        original = source.read_bytes()
        output.write_bytes(b"keep me")
        for destination in (output, source):
            with self.subTest(destination=destination), self.assertRaisesRegex(ValueError, "already exists"):
                write_clean_copy(source, destination)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(output.read_bytes(), b"keep me")
        self.assertEqual(set(self.root.iterdir()), {source, output})

    def test_photo_copy_rejects_alternate_data_stream_destinations(self):
        source = self.root / "photo.png"
        Image.new("RGB", (4, 4)).save(source)
        for name in ("photo.png:other.png", "NUL.png"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "regular output"):
                write_clean_copy(source, self.root / name)
        self.assertEqual(set(self.root.iterdir()), {source})

    def test_corrupt_input_leaves_no_output(self):
        source = self.root / "invalid.png"
        output = self.root / "clean.png"
        source.write_bytes(b"not an image")
        with self.assertRaisesRegex(ValueError, "Could not read"):
            write_clean_copy(source, output)
        self.assertEqual(set(self.root.iterdir()), {source})

    def test_cli_inspects_categories_and_creates_a_clean_copy_in_turkish(self):
        source = self.root / "photo.png"
        output = self.root / "public.png"
        info = PngInfo()
        info.add_text("Author", "private fixture")
        Image.new("RGB", (5, 5)).save(source, pnginfo=info)
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(["--lang", "tr", "photo", "inspect", str(source)]), 0)
        self.assertIn("Yorum veya metin", stdout.getvalue())
        self.assertNotIn("private fixture", stdout.getvalue())
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(["photo", "clean", str(source), "--lang", "tr", "--output", str(output)]), 0)
        self.assertIn("Temiz kopya oluşturuldu.", stdout.getvalue())
        self.assertEqual(inspect_photo(output)[3], [])

    def test_animated_png_is_rejected_before_copying(self):
        source = self.root / "animation.png"
        output = self.root / "clean.png"
        Image.new("RGB", (5, 5), "black").save(
            source, save_all=True, append_images=[Image.new("RGB", (5, 5), "white")],
        )
        with self.assertRaisesRegex(ValueError, "single-frame"):
            write_clean_copy(source, output)
        self.assertFalse(output.exists())



@unittest.skipUnless(os.name == "nt", "Sade currently supports Windows")
class PhotoCliDependencyTests(unittest.TestCase):
    def test_photo_reports_optional_dependency_without_affecting_help(self):
        with patch.dict("sys.modules", {"photo_privacy": None}):
            with redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(main(["photo", "inspect", "irrelevant.jpg"]), 1)
            self.assertIn("pip install Pillow", stderr.getvalue())
            with self.assertRaises(SystemExit) as result, redirect_stdout(io.StringIO()) as output:
                main(["photo", "--help"])
            self.assertEqual(result.exception.code, 0)
            self.assertIn("inspect", output.getvalue())


if __name__ == "__main__":
    unittest.main()
