"""Preview and remove supported disposable files from the current Windows profile."""

import argparse
import json
import os
import re
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from audit_baseline import compare_baseline, read_baseline
from directory_guard import pinned_directories
from terminal_home import show_home
from sharing_tools import CHANGED_FILE, INVALID_DIGEST, INVALID_LINK, READ_ERROR
from sharing_tools import clean_link, expected_digest, sha256_file

TURKISH = {
    "Sharing tools: sade photo --help, sade link --help, sade hash --help": "Paylaşım araçları: sade photo --help, sade link --help, sade hash --help",
    "Remove known tracking parameters from a link": "Bağlantıdaki bilinen takip parametrelerini kaldır",
    "Read one link per line from standard input": "Standart girdiden satır başına bir bağlantı oku",
    "Choose a link argument or --stdin.": "Bir bağlantı argümanı veya --stdin seçin.",
    "Line {number}: {detail}": "Satır {number}: {detail}",
    "Link to clean": "Temizlenecek bağlantı",
    "Recognized signature. Link left unchanged.": "Tanınan imza bulundu. Bağlantı değiştirilmedi.",
    "Calculate or verify the SHA-256 of a file": "Dosyanın SHA-256 özetini hesapla veya doğrula",
    "File to hash": "Özeti hesaplanacak dosya",
    "Expected SHA-256": "Beklenen SHA-256",
    "SHA-256 matches.": "SHA-256 eşleşiyor.",
    "SHA-256 does not match.": "SHA-256 eşleşmiyor.",
    INVALID_LINK: "Boşluk içermeyen tam bir HTTP veya HTTPS bağlantısı girin.",
    INVALID_DIGEST: "Beklenen SHA-256 tam 64 onaltılık karakter içermeli.",
    READ_ERROR: "Normal bir dosya okunamadı.",
    CHANGED_FILE: "Dosya okunurken değişti. Yeniden deneyin.",
    "Inspect or remove embedded metadata from a photo": "Fotoğrafa gömülü bilgileri incele veya temizle",
    "Inspect metadata categories": "Gömülü bilgi türlerini incele",
    "Export a clean copy": "Temiz bir kopya oluştur",
    "Path to a JPEG or PNG photo": "JPEG veya PNG fotoğrafın yolu",
    "Path for the new copy": "Yeni kopyanın yolu",
    "Photo tools require Pillow. Install it with: py -3 -m pip install Pillow": "Fotoğraf araçları Pillow gerektirir. Kurmak için: py -3 -m pip install Pillow",
    "Image: {format}, {width} x {height} pixels": "Görsel: {format}, {width} x {height} piksel",
    "Detected metadata: {categories}": "Bulunan gömülü bilgiler: {categories}",
    "No supported metadata categories detected.": "Desteklenen gömülü bilgi türlerine rastlanmadı.",
    "Clean copy created.": "Temiz kopya oluşturuldu.",
    "ICC profile": "ICC renk profili",
    "Photoshop/IPTC": "Photoshop/IPTC",
    "Comments or text": "Yorum veya metin",
    "Could not read the image. Use a valid JPEG or PNG file.": "Görsel okunamadı. Geçerli bir JPEG veya PNG dosyası kullanın.",
    "Only single-frame JPEG and PNG images are supported.": "Tek kareli JPEG ve PNG görselleri desteklenir.",
    "The image exceeds the safe decoding size.": "Görsel güvenli çözümleme boyutunu aşıyor.",
    "Use an output extension that matches the input image format.": "Girdiyle aynı görsel biçimine ait bir çıktı uzantısı kullanın.",
    "Choose a regular output filename.": "Normal bir çıktı dosyası adı seçin.",
    "The output already exists. Choose a new filename.": "Çıktı zaten var. Yeni bir dosya adı seçin.",
    "Could not write the clean copy.": "Temiz kopya kaydedilemedi.",
    "Open the desktop audit window": "Masaüstü analiz penceresini aç",
    "--gui cannot be combined with terminal options.": "--gui terminal seçenekleriyle birlikte kullanılamaz.",
    "The desktop window requires Python with Tkinter.": "Masaüstü penceresi için Tkinter içeren bir Python kurulumu gerekir.",
    "Compare audit totals with an earlier Sade audit JSON file": "Analiz toplamlarını önceki bir Sade JSON raporuyla karşılaştır",
    "--baseline requires the audit target.": "--baseline seçeneği audit hedefini gerektirir.",
    "The baseline must be a valid Sade audit JSON report.": "Önceki rapor geçerli bir Sade audit JSON raporu olmalıdır.",
    "The baseline contains inaccessible locations. Use a complete audit report.": "Önceki raporda erişilemeyen konumlar var. Tam bir analiz raporu kullanın.",
    "The baseline uses different audit filters. Run with the same filters.": "Önceki rapor farklı filtrelerle alınmış. Aynı filtreleri kullanın.",
    "The baseline file could not be read.": "Önceki rapor dosyası okunamadı.",
    "Comparison unavailable: the current audit has inaccessible locations.": "Karşılaştırma yapılamadı. Bu analizde erişilemeyen konumlar var.",
    "Change since the previous audit": "Önceki analize göre değişim",
    "Total": "Toplam",
    "{group}: {count:+,} files, {size:+,} bytes": "{group}: {count:+,} dosya, {size:+,} bayt",
    "Location to preview, or audit for a local footprint analysis": "Önizlenecek konum veya yerel ayak izi analizi için audit",
    "Local footprint analysis": "Yerel dijital ayak izi analizi",
    "Local footprint analysis (eligible files)": "Yerel dijital ayak izi analizi (temizliğe uygun dosyalar)",
    "Largest category by size: {group} ({percent}%)": "Boyuta göre en büyük kategori: {group} (%{percent})",
    "Modified age": "Son değiştirilme yaşı",
    "Less than 7 days": "7 günden yeni",
    "7 to 29 days": "7-29 gün",
    "30 to 89 days": "30-89 gün",
    "90 days or more": "90 gün ve üzeri",
    "Future timestamp": "İleri tarihli zaman damgası",
    "--apply and --largest-first require a cleanup target.": "--apply ve --largest-first bir temizleme hedefi gerektirir.",
    "--browser requires the browser, all, or audit target.": "--browser seçeneği browser, all veya audit hedefini gerektirir.",
    "--min-age-days requires the temp, all, or audit target.": "--min-age-days seçeneği temp, all veya audit hedefini gerektirir.",
    "Local privacy cleanup": "Yerel gizlilik temizliği",
    "System": "Sistem",
    "Mode": "Mod",
    "Preview only": "Yalnızca önizleme",
    "Quick previews": "Hızlı önizlemeler",
    "All default locations": "Tüm varsayılan konumlar",
    "Chromium browser caches": "Chromium tarayıcı önbellekleri",
    "Firefox disk cache": "Firefox disk önbelleği",
    "All locations with Firefox": "Firefox dahil tüm konumlar",
    "Help": "Yardım",
    "Exit": "Çıkış",
    "Select a preview": "Bir önizleme seçin",
    "Choose 1-6, ? for help, or 0 to exit.": "1-6 arasında seçim yapın. Yardım için ?, çıkış için 0.",
    "Only include files at least this large (KiB)": "Yalnızca belirtilen KiB değerine eşit veya daha büyük dosyaları dahil et",
    "List the largest eligible files first": "En büyük uygun dosyaları önce listele",
    "--min-size-kib must be at least 1.": "--min-size-kib en az 1 olmalıdır.",
    "Disable terminal colors": "Terminal renklerini kapat",
    "Choose a target to use cleanup options.": "Temizleme seçenekleri için bir hedef seçin.",
    "Preview and remove supported disposable files from the current Windows profile.": "Windows profilindeki geçici dosyaları önizle ve temizle.",
    "Include only this browser cache (repeat to select multiple browsers)": "Yalnızca bu tarayıcının önbelleğini seç (birden fazlası için tekrarla)",
    "Minimum age in days for temporary files (default and minimum: 7)": "Geçici dosyaların gün cinsinden minimum yaşı (varsayılan ve alt sınır: 7)",
    "--min-age-days must be at least 7.": "--min-age-days en az 7 olmalıdır.",
    "Show counts and sizes without individual paths (preview only)": "Dosya yolları yerine sayı ve boyut özeti göster (yalnızca önizleme)",
    "Write the preview as JSON to standard output": "Önizlemeyi standart çıktıya JSON olarak yaz",
    "--summary and --json are preview-only. Omit them to use --apply.": "--summary ve --json yalnızca önizleme içindir. --apply için bu seçenekleri kaldırın.",
    "Temporary files": "Geçici dosyalar",
    "{group}: {count:,} file ({size:,} bytes)": "{group}: {count:,} dosya ({size:,} bayt)",
    "{count:,} eligible file ({size:,} bytes).": "{count:,} uygun dosya ({size:,} bayt).",
    "{group}: {count:,} files ({size:,} bytes)": "{group}: {count:,} dosya ({size:,} bayt)",
    "{count:,} inaccessible paths.": "{count:,} konuma erişilemedi.",
    "Delete the previewed temporary files? [y/N] ": "Listedeki geçici dosyalar silinsin mi? [e/H] ",
    "Ask for confirmation after showing the preview": "Önizlemeden sonra onay iste",
    "Interface language": "Arayüz dili",
    "Sade currently supports Windows only.": "Sade şu anda Windows destekliyor.",
    "bytes": "bayt",
    "Skipped inaccessible path: {path}": "Erişilemeyen konum atlandı: {path}",
    "{count:,} eligible files ({size:,} bytes).": "{count:,} uygun dosya ({size:,} bayt).",
    "Cleanup requires an interactive terminal.": "Temizleme için etkileşimli terminal gerekiyor.",
    "Close the selected browsers first. Delete the previewed files? [y/N] ": "Önce ilgili tarayıcıları kapatın. Listedeki dosyalar silinsin mi? [e/H] ",
    "Cancelled.": "İptal edildi.",
    "Skipped changed or inaccessible file: {path}": "Değişen veya erişilemeyen dosya atlandı: {path}",
    "Removed {removed:,} of {count:,} previewed files.": "Listelenen {count:,} dosyanın {removed:,} tanesi silindi.",
}

BROWSER_PATHS = {
    "chrome": Path("Google/Chrome/User Data"),
    "edge": Path("Microsoft/Edge/User Data"),
    "brave": Path("BraveSoftware/Brave-Browser/User Data"),
}
DEFAULT_BROWSERS = tuple(BROWSER_PATHS)
BROWSER_PATHS["firefox"] = Path("Mozilla/Firefox/Profiles")
GROUPS = {"chrome": "Chrome", "edge": "Edge", "brave": "Brave", "firefox": "Firefox", "temp": "Temporary files"}
GROUP_BY_ROOT = {path.parts[0].casefold(): browser for browser, path in BROWSER_PATHS.items()}
GROUP_BY_ROOT["temp"] = "temp"

CHROMIUM_PROFILE = re.compile(r"Default|Profile [0-9]+")
FIREFOX_PROFILE = re.compile(r"[a-zA-Z0-9]{8}\..+")
FIREFOX_ENTRY = re.compile(r"[0-9A-F]{40}", re.IGNORECASE)
DEFAULT_TEMP_MIN_AGE_DAYS = 7
DAY_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Candidate:
    path: Path
    device: int
    inode: int
    size: int
    modified_ns: int
    created_ns: int


def inspect_file(path: Path) -> Candidate | None:
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or info.st_nlink != 1
    ):
        return None
    return Candidate(path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def plan_cleanup(
    local_data: Path,
    target: str,
    *,
    now: float,
    browsers: tuple[str, ...] | None = None,
    min_age_days: int = DEFAULT_TEMP_MIN_AGE_DAYS,
) -> tuple[list[Candidate], list[Path]]:
    candidates = []
    failed = []
    locations = []
    if target in {"browser", "all"}:
        selected = DEFAULT_BROWSERS if browsers is None else browsers
        for name, browser_path in BROWSER_PATHS.items():
            if name not in selected:
                continue
            root = local_data / browser_path
            try:
                with pinned_directories(root):
                    profiles = sorted(root.iterdir(), key=lambda path: path.name.casefold())
            except FileNotFoundError:
                continue
            except OSError:
                failed.append(root)
                continue
            profile_pattern = FIREFOX_PROFILE if name == "firefox" else CHROMIUM_PROFILE
            cache = Path("cache2/entries") if name == "firefox" else Path("Cache/Cache_Data")
            locations.extend(
                (profile / cache, name) for profile in profiles if profile_pattern.fullmatch(profile.name)
            )
    if target in {"temp", "all"}:
        locations.append((local_data / "Temp", "temp"))

    oldest_eligible_time_ns = int(now * 1_000_000_000) - min_age_days * DAY_SECONDS * 1_000_000_000
    for directory, group in locations:
        temp_only = group == "temp"
        try:
            with pinned_directories(directory):
                for item in sorted(directory.iterdir(), key=lambda path: path.name.casefold()):
                    if temp_only and item.suffix.casefold() != ".tmp":
                        continue
                    if group == "firefox" and not FIREFOX_ENTRY.fullmatch(item.name):
                        continue
                    try:
                        candidate = inspect_file(item)
                    except FileNotFoundError:
                        continue
                    except OSError:
                        failed.append(item)
                        continue
                    if candidate and (not temp_only or candidate.modified_ns <= oldest_eligible_time_ns):
                        candidates.append(candidate)
        except FileNotFoundError:
            continue
        except OSError:
            failed.append(directory)
    return candidates, failed


def remove_candidate(candidate: Candidate) -> bool:
    with pinned_directories(candidate.path.parent):
        if inspect_file(candidate.path) != candidate:
            return False
        candidate.path.unlink()
    return True


def display_path(path: Path, root: Path) -> str:
    return repr(path.relative_to(root).as_posix())


def candidate_group(candidate: Candidate, root: Path) -> str:
    origin = candidate.path.relative_to(root).parts[0].casefold()
    return GROUP_BY_ROOT[origin]


def preview_groups(candidates: list[Candidate], root: Path) -> dict[str, dict[str, int]]:
    groups = {}
    for candidate in candidates:
        values = groups.setdefault(candidate_group(candidate, root), {"count": 0, "bytes": 0})
        values["count"] += 1
        values["bytes"] += candidate.size
    return groups


AGE_LABELS = {
    "future": "Future timestamp",
    "under_7_days": "Less than 7 days",
    "days_7_29": "7 to 29 days",
    "days_30_89": "30 to 89 days",
    "days_90_plus": "90 days or more",
}


def new_age_buckets() -> dict[str, dict[str, int]]:
    return {key: {"count": 0, "bytes": 0} for key in AGE_LABELS}


def analyze_ages(candidates: list[Candidate], root: Path, *, now: float):
    now_ns = int(now * 1_000_000_000)
    day_ns = DAY_SECONDS * 1_000_000_000
    limits = (0, 7 * day_ns, 30 * day_ns, 90 * day_ns)
    keys = tuple(AGE_LABELS)
    totals = new_age_buckets()
    by_group = {}
    for candidate in candidates:
        age_ns = now_ns - candidate.modified_ns
        key = keys[sum(age_ns >= limit for limit in limits)]
        group = candidate_group(candidate, root)
        if group not in by_group:
            by_group[group] = new_age_buckets()
        for tally in (totals[key], by_group[group][key]):
            tally["count"] += 1
            tally["bytes"] += candidate.size
    return totals, by_group


def largest_group(groups: dict[str, dict[str, int]], total_bytes: int) -> dict | None:
    if not total_bytes:
        return None
    group = min(groups, key=lambda key: (-groups[key]["bytes"], key))
    share = (groups[group]["bytes"] * 100 + total_bytes // 2) // total_bytes
    return {"group": group, "share_percent": share}


def print_tally(tr, group, count, size):
    line = "{group}: {count:,} file ({size:,} bytes)" if count == 1 else "{group}: {count:,} files ({size:,} bytes)"
    print(tr(line, group=group, count=count, size=size))


def preview_report(target, root, candidates, failed, groups, *, summary):
    report = {
        "schema_version": 1,
        "target": target,
        "eligible_count": len(candidates),
        "eligible_bytes": sum(values["bytes"] for values in groups.values()),
        "inaccessible_count": len(failed),
        "groups": groups,
    }
    if not summary:
        report["files"] = [
            {"path": candidate.path.relative_to(root).as_posix(), "bytes": candidate.size}
            for candidate in candidates
        ]
        report["inaccessible_paths"] = [path.relative_to(root).as_posix() for path in failed]
    return report


def audit_fields(candidates, root, groups, now):
    ages, ages_by_group = analyze_ages(candidates, root, now=now)
    total_bytes = sum(values["bytes"] for values in groups.values())
    return {
        "age_by_last_modified": ages,
        "age_by_group": ages_by_group,
        "largest_group": largest_group(groups, total_bytes),
    }


def select_by_size(candidates, min_size_kib):
    if min_size_kib is None:
        return candidates
    minimum_bytes = min_size_kib * 1024
    return [candidate for candidate in candidates if candidate.size >= minimum_bytes]


def desktop_scan(browsers, min_age_days, min_size_kib):
    root = Path.home() / "AppData" / "Local"
    now = time.time()
    candidates, failed = plan_cleanup(root, "all", now=now, browsers=browsers, min_age_days=min_age_days)
    candidates = select_by_size(candidates, min_size_kib)
    groups = preview_groups(candidates, root)
    report = preview_report("audit", root, candidates, failed, groups, summary=True)
    report.update(audit_fields(candidates, root, groups, now))
    report["filters"] = {"browsers": list(browsers), "temp_min_age_days": min_age_days}
    if min_size_kib is not None:
        report["filters"]["min_size_kib"] = min_size_kib
    largest = sorted(candidates, key=lambda item: -item.size)[:250]
    files = [(item.path.relative_to(root).as_posix(), item.size) for item in largest]
    return report, files


def run_photo(arguments, tr) -> int:
    parser = argparse.ArgumentParser(
        prog="sade photo", description=tr("Inspect or remove embedded metadata from a photo"), allow_abbrev=False,
    )
    actions = parser.add_subparsers(dest="action", required=True)
    inspect = actions.add_parser("inspect", help=tr("Inspect metadata categories"), allow_abbrev=False)
    clean = actions.add_parser("clean", help=tr("Export a clean copy"), allow_abbrev=False)
    for action in (inspect, clean):
        action.add_argument("source", type=Path, help=tr("Path to a JPEG or PNG photo"))
    clean.add_argument("--output", type=Path, required=True, help=tr("Path for the new copy"))
    args = parser.parse_args(arguments)
    if os.name != "nt":
        parser.error(tr("Sade currently supports Windows only."))

    try:
        from photo_privacy import inspect_photo, write_clean_copy
    except ImportError:
        print(tr("Photo tools require Pillow. Install it with: py -3 -m pip install Pillow"), file=sys.stderr)
        return 1

    try:
        if args.action == "inspect":
            image_format, width, height, categories = inspect_photo(args.source)
            print(tr("Image: {format}, {width} x {height} pixels", format=image_format, width=width, height=height))
            if categories:
                print(tr("Detected metadata: {categories}", categories=", ".join(tr(label) for label in categories)))
            else:
                print(tr("No supported metadata categories detected."))
        else:
            write_clean_copy(args.source, args.output)
            print(tr("Clean copy created."))
    except ValueError as exc:
        print(tr(str(exc)), file=sys.stderr)
        return 1
    return 0


def print_clean_link(url, tr, *, line_number=None) -> int:
    def warn(message):
        text = tr(message)
        if line_number is not None:
            text = tr("Line {number}: {detail}", number=line_number, detail=text)
        print(text, file=sys.stderr)

    try:
        link = clean_link(url)
    except ValueError as exc:
        warn(str(exc))
        return 1
    print(link.url)
    if link.signed:
        warn("Recognized signature. Link left unchanged.")
    return 0


def run_sharing_tool(command, arguments, tr) -> int:
    if command == "link":
        parser = argparse.ArgumentParser(prog="sade link",
            description=tr("Remove known tracking parameters from a link"), allow_abbrev=False)
        parser.add_argument("url", nargs="?", help=tr("Link to clean"))
        parser.add_argument("--stdin", action="store_true", help=tr("Read one link per line from standard input"))
        args = parser.parse_args(arguments)
        if args.stdin == (args.url is not None):
            parser.error(tr("Choose a link argument or --stdin."))
        if not args.stdin:
            return print_clean_link(args.url, tr)
        status = 0
        for line_number, line in enumerate(sys.stdin, start=1):
            url = line.strip()
            if url:
                status |= print_clean_link(url, tr, line_number=line_number)
        return status

    parser = argparse.ArgumentParser(prog="sade hash",
        description=tr("Calculate or verify the SHA-256 of a file"), allow_abbrev=False)
    parser.add_argument("file", type=Path, help=tr("File to hash"))
    parser.add_argument("--expect", metavar="SHA256", help=tr("Expected SHA-256"))
    args = parser.parse_args(arguments)
    try:
        expected = expected_digest(args.expect) if args.expect is not None else None
        digest = sha256_file(args.file)
    except ValueError as exc:
        print(tr(str(exc)), file=sys.stderr)
        return 1
    print(digest)
    if expected is None:
        return 0
    matched = expected == digest
    print(tr("SHA-256 matches." if matched else "SHA-256 does not match."), file=sys.stderr)
    return int(not matched)


def main(argv=None) -> int:
    arguments = sys.argv[1:] if argv is None else list(argv)
    language_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    language_parser.add_argument("--lang", choices=("en", "tr"), default="tr" if os.environ.get("SADE_LANG", "").strip().lower() == "tr" else "en")
    language, remaining = language_parser.parse_known_args(arguments)

    def tr(message, **values):
        template = TURKISH.get(message, message) if language.lang == "tr" else message
        return template.format(**values) if values else template

    if remaining:
        command = remaining[0]
        if command == "photo":
            return run_photo(remaining[1:], tr)
        if command in {"link", "hash"}:
            return run_sharing_tool(command, remaining[1:], tr)

    parser = argparse.ArgumentParser(prog="sade", description=tr(__doc__), allow_abbrev=False,
                                     epilog=tr("Sharing tools: sade photo --help, sade link --help, sade hash --help"))
    parser.add_argument("target", nargs="?", choices=("browser", "temp", "all", "audit"), help=tr("Location to preview, or audit for a local footprint analysis"))
    parser.add_argument("--lang", choices=("en", "tr"), help=tr("Interface language"))
    parser.add_argument("--browser", action="append", choices=tuple(BROWSER_PATHS),
                        help=tr("Include only this browser cache (repeat to select multiple browsers)"))
    parser.add_argument("--min-age-days", type=int, metavar="DAYS",
                        help=tr("Minimum age in days for temporary files (default and minimum: 7)"))
    parser.add_argument("--min-size-kib", type=int, metavar="KIB", help=tr("Only include files at least this large (KiB)"))
    parser.add_argument("--largest-first", action="store_true", help=tr("List the largest eligible files first"))
    parser.add_argument("--baseline", type=Path, metavar="FILE",
                        help=tr("Compare audit totals with an earlier Sade audit JSON file"))
    parser.add_argument("--gui", action="store_true", help=tr("Open the desktop audit window"))
    parser.add_argument("--no-color", action="store_true", help=tr("Disable terminal colors"))
    parser.add_argument("--apply", action="store_true", help=tr("Ask for confirmation after showing the preview"))
    parser.add_argument("--summary", action="store_true", help=tr("Show counts and sizes without individual paths (preview only)"))
    parser.add_argument("--json", action="store_true", help=tr("Write the preview as JSON to standard output"))
    args = parser.parse_args(arguments)
    if os.name != "nt":
        parser.error(tr("Sade currently supports Windows only."))
    if args.gui:
        if any(option != "--gui" for option in remaining):
            parser.error(tr("--gui cannot be combined with terminal options."))
        try:
            from desktop import launch
        except ImportError:
            print(tr("The desktop window requires Python with Tkinter."), file=sys.stderr)
            return 1
        return launch(desktop_scan, language.lang,
                      {key: tr(label) for key, label in GROUPS.items()},
                      {key: tr(label) for key, label in AGE_LABELS.items()},
                      DEFAULT_BROWSERS, DEFAULT_TEMP_MIN_AGE_DAYS, translate=tr)
    if args.target is None:
        if any(option != "--no-color" for option in remaining):
            parser.error(tr("Choose a target to use cleanup options."))

        def run_preview(options):
            if options == ["--help"]:
                parser.print_help()
            else:
                main([*options, "--lang", language.lang])

        return show_home(tr, run_preview, no_color=args.no_color)
    if args.browser and args.target == "temp":
        parser.error(tr("--browser requires the browser, all, or audit target."))
    if args.min_age_days is not None:
        if args.target == "browser":
            parser.error(tr("--min-age-days requires the temp, all, or audit target."))
        if args.min_age_days < DEFAULT_TEMP_MIN_AGE_DAYS:
            parser.error(tr("--min-age-days must be at least 7."))
    if args.min_size_kib is not None and args.min_size_kib < 1:
        parser.error(tr("--min-size-kib must be at least 1."))
    audit = args.target == "audit"
    if args.baseline is not None and not audit:
        parser.error(tr("--baseline requires the audit target."))
    if audit and (args.apply or args.largest_first):
        parser.error(tr("--apply and --largest-first require a cleanup target."))
    if args.apply and (args.summary or args.json):
        parser.error(tr("--summary and --json are preview-only. Omit them to use --apply."))

    root = Path.home() / "AppData" / "Local"
    browsers = tuple(dict.fromkeys(args.browser)) if args.browser else DEFAULT_BROWSERS
    min_age_days = args.min_age_days or DEFAULT_TEMP_MIN_AGE_DAYS
    filters = {
        "browsers": list(browsers) if args.target != "temp" else [],
        "temp_min_age_days": min_age_days if args.target != "browser" else None,
    }
    if args.min_size_kib is not None:
        filters["min_size_kib"] = args.min_size_kib
    baseline = None
    if args.baseline is not None:
        try:
            baseline = read_baseline(args.baseline, filters)
        except ValueError as exc:
            parser.error(tr(str(exc)))
    now = time.time()
    candidates, failed = plan_cleanup(root, "all" if audit else args.target, now=now,
                                      browsers=browsers, min_age_days=min_age_days)
    candidates = select_by_size(candidates, args.min_size_kib)
    if args.largest_first:
        candidates.sort(key=lambda candidate: candidate.size, reverse=True)
    groups = preview_groups(candidates, root)
    total_bytes = sum(values["bytes"] for values in groups.values())
    fields = audit_fields(candidates, root, groups, now) if audit else {}
    largest = fields.get("largest_group")
    comparison = compare_baseline(baseline, groups, incomplete=bool(failed)) if baseline is not None else None
    if args.json:
        report = preview_report(args.target, root, candidates, failed, groups, summary=args.summary or audit)
        report["filters"] = filters
        if args.largest_first:
            report["sort"] = "size_desc"
        report.update(fields)
        if comparison is not None:
            report["comparison"] = comparison
        print(json.dumps(report, indent=2))
        return int(bool(failed))
    if audit:
        print(tr("Local footprint analysis (eligible files)"))
    if not (args.summary or audit):
        for candidate in candidates:
            print(f"  {display_path(candidate.path, root)}  ({candidate.size:,} {tr('bytes')})")
        for path in failed:
            print(tr("Skipped inaccessible path: {path}", path=display_path(path, root)), file=sys.stderr)
    elif failed:
        print(tr("{count:,} inaccessible paths.", count=len(failed)), file=sys.stderr)
    group_rows = groups.items()
    if audit:
        group_rows = sorted(group_rows, key=lambda row: (-row[1]["bytes"], row[0]))
    for group, values in group_rows:
        print_tally(tr, tr(GROUPS[group]), values["count"], values["bytes"])
    if audit and candidates:
        print()
        print(tr("Modified age"))
        for key, values in fields["age_by_last_modified"].items():
            if values["count"]:
                print_tally(tr, tr(AGE_LABELS[key]), values["count"], values["bytes"])
    if largest is not None:
        print(tr("Largest category by size: {group} ({percent}%)",
                 group=tr(GROUPS[largest["group"]]), percent=largest["share_percent"]))
    total_label = "{count:,} eligible file ({size:,} bytes)." if len(candidates) == 1 else "{count:,} eligible files ({size:,} bytes)."
    print(tr(total_label, count=len(candidates), size=total_bytes))
    if comparison is not None:
        print()
        if comparison["status"] == "incomplete":
            print(tr("Comparison unavailable: the current audit has inaccessible locations."))
        else:
            print(tr("Change since the previous audit"))
            delta = "{group}: {count:+,} files, {size:+,} bytes"
            print(tr(delta, group=tr("Total"), count=comparison["count_delta"], size=comparison["bytes_delta"]))
            for group, change in comparison["groups"].items():
                print(tr(delta, group=tr(GROUPS[group]), count=change["count_delta"], size=change["bytes_delta"]))
    if not args.apply or not candidates:
        return int(bool(failed))

    if not sys.stdin.isatty():
        print(tr("Cleanup requires an interactive terminal."), file=sys.stderr)
        return 2
    try:
        prompt = (
            "Close the selected browsers first. Delete the previewed files? [y/N] "
            if any(group != "temp" for group in groups)
            else "Delete the previewed temporary files? [y/N] "
        )
        confirmed = input(tr(prompt))
    except (EOFError, KeyboardInterrupt):
        print()
        return 2
    if confirmed.strip().casefold() not in ({"e", "evet", "y", "yes"} if language.lang == "tr" else {"y", "yes"}):
        print(tr("Cancelled."))
        return 0

    removed = 0
    for candidate in candidates:
        try:
            if remove_candidate(candidate):
                removed += 1
                continue
        except OSError:
            pass
        failed.append(candidate.path)
        print(tr("Skipped changed or inaccessible file: {path}", path=display_path(candidate.path, root)), file=sys.stderr)
    print(tr("Removed {removed:,} of {count:,} previewed files.", removed=removed, count=len(candidates)))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
