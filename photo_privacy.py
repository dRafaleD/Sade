"""Inspect photo metadata and export a new, metadata-free image copy."""

import os
import warnings
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps


FORMATS = {"JPEG": {".jpg", ".jpeg"}, "PNG": {".png"}}
UNREADABLE = "Could not read the image. Use a valid JPEG or PNG file."
MULTIFRAME = "Only single-frame JPEG and PNG images are supported."
TOO_LARGE = "The image exceeds the safe decoding size."
OUTPUT_FORMAT = "Use an output extension that matches the input image format."
OUTPUT_PATH = "Choose a regular output filename."
OUTPUT_EXISTS = "The output already exists. Choose a new filename."
WRITE_ERROR = "Could not write the clean copy."


@contextmanager
def open_photo(path: Path):
    image = None
    try:
        if not path.is_file():
            raise ValueError(UNREADABLE)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(path, formats=tuple(FORMATS))
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError(MULTIFRAME)
            image.load()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        if image is not None:
            image.close()
        raise ValueError(TOO_LARGE) from exc
    except (OSError, SyntaxError) as exc:
        if image is not None:
            image.close()
        raise ValueError(UNREADABLE) from exc
    except ValueError:
        if image is not None:
            image.close()
        raise
    try:
        yield image
    finally:
        image.close()


def metadata_categories(image) -> list[str]:
    categories = []
    info = image.info
    exif = image.getexif()
    if exif or "exif" in info:
        categories.append("EXIF")
    if 0x8825 in exif:
        categories.append("GPS")
    if "xmp" in info or "XML:com.adobe.xmp" in info:
        categories.append("XMP")
    if "icc_profile" in info:
        categories.append("ICC profile")
    if "photoshop" in info:
        categories.append("Photoshop/IPTC")
    if "comment" in info or getattr(image, "text", {}):
        categories.append("Comments or text")
    return categories


def inspect_photo(source: Path) -> tuple[str, int, int, list[str]]:
    with open_photo(source) as image:
        return image.format, image.width, image.height, metadata_categories(image)


def write_clean_copy(source: Path, destination: Path) -> None:
    if os.name != "nt":
        raise ValueError(WRITE_ERROR)
    check_reserved = getattr(os.path, "isreserved", None)
    reserved = check_reserved(destination) if check_reserved is not None else destination.is_reserved()
    if ":" in destination.name or reserved:
        raise ValueError(OUTPUT_PATH)
    with open_photo(source) as image:
        image_format = image.format
        if destination.suffix.casefold() not in FORMATS[image_format]:
            raise ValueError(OUTPUT_FORMAT)
        with ImageOps.exif_transpose(image) as clean:
            options = {}
            if image_format == "JPEG":
                options["quality"] = 95
            elif "transparency" in clean.info:
                options["transparency"] = clean.info["transparency"]
            clean.info.clear()
            clean.getexif().clear()
            try:
                with TemporaryDirectory(prefix=".sade-photo-", dir=destination.parent) as directory:
                    staged = Path(directory) / "clean"
                    clean.save(staged, format=image_format, **options)
                    # On Windows rename fails if the destination already exists.
                    staged.rename(destination)
            except FileExistsError as exc:
                raise ValueError(OUTPUT_EXISTS) from exc
            except OSError as exc:
                raise ValueError(WRITE_ERROR) from exc
