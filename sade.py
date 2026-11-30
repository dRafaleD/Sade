"""Preview and remove supported disposable files from the current Windows profile."""

import argparse
import os
import re
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from directory_guard import pinned_directories

TURKISH = {
    "Preview and remove supported disposable files from the current Windows profile.": "Windows profilindeki geçici dosyaları önizle ve temizle.",
    "Which locations to preview": "Önizlenecek konumlar",
    "Show counts and sizes without individual paths (preview only)": "Dosya yolları yerine sayı ve boyut özeti göster (yalnızca önizleme)",
    "--summary cannot be used with --apply.": "--summary ile --apply birlikte kullanılamaz.",
    "Temporary files": "Geçici dosyalar",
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

BROWSERS = (
    Path("Google/Chrome/User Data"),
    Path("Microsoft/Edge/User Data"),
    Path("BraveSoftware/Brave-Browser/User Data"),
)
GROUPS = {
    "chrome": "Chrome",
    "edge": "Edge",
    "brave": "Brave",
    "temp": "Temporary files",
}
GROUP_BY_ROOT = dict(zip((browser.parts[0].casefold() for browser in BROWSERS), GROUPS))
GROUP_BY_ROOT["temp"] = "temp"

PROFILE = re.compile(r"Default|Profile [0-9]+")
WEEK_SECONDS = 7 * 24 * 60 * 60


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


def plan_cleanup(local_data: Path, target: str, *, now: float) -> tuple[list[Candidate], list[Path]]:
    candidates = []
    failed = []
    locations = []
    if target in {"browser", "all"}:
        for browser in BROWSERS:
            root = local_data / browser
            try:
                with pinned_directories(root):
                    profiles = sorted(root.iterdir(), key=lambda path: path.name.casefold())
            except FileNotFoundError:
                continue
            except OSError:
                failed.append(root)
                continue
            locations.extend(
                (profile / "Cache" / "Cache_Data", False)
                for profile in profiles if PROFILE.fullmatch(profile.name)
            )
    if target in {"temp", "all"}:
        locations.append((local_data / "Temp", True))

    for directory, temp_only in locations:
        try:
            with pinned_directories(directory):
                for item in sorted(directory.iterdir(), key=lambda path: path.name.casefold()):
                    if temp_only and item.suffix.casefold() != ".tmp":
                        continue
                    try:
                        candidate = inspect_file(item)
                    except FileNotFoundError:
                        continue
                    except OSError:
                        failed.append(item)
                        continue
                    if candidate and (not temp_only or candidate.modified_ns / 1e9 <= now - WEEK_SECONDS):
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


def preview_groups(candidates: list[Candidate], root: Path) -> dict[str, dict[str, int]]:
    groups = {}
    for candidate in candidates:
        origin = candidate.path.relative_to(root).parts[0].casefold()
        values = groups.setdefault(GROUP_BY_ROOT[origin], {"count": 0, "bytes": 0})
        values["count"] += 1
        values["bytes"] += candidate.size
    return groups


def main(argv=None) -> int:
    arguments = sys.argv[1:] if argv is None else list(argv)
    language_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    language_parser.add_argument("--lang", choices=("en", "tr"), default=os.environ.get("SADE_LANG") or "en")
    language, _ = language_parser.parse_known_args(arguments)

    def tr(message, **values):
        template = TURKISH.get(message, message) if language.lang == "tr" else message
        return template.format(**values) if values else template

    parser = argparse.ArgumentParser(prog="sade", description=tr(__doc__), allow_abbrev=False)
    parser.add_argument("target", choices=("browser", "temp", "all"), help=tr("Which locations to preview"))
    parser.add_argument("--lang", choices=("en", "tr"), help=tr("Interface language"))
    parser.add_argument("--apply", action="store_true", help=tr("Ask for confirmation after showing the preview"))
    parser.add_argument("--summary", action="store_true", help=tr("Show counts and sizes without individual paths (preview only)"))
    args = parser.parse_args(arguments)
    if args.summary and args.apply:
        parser.error(tr("--summary cannot be used with --apply."))
    if os.name != "nt":
        parser.error(tr("Sade currently supports Windows only."))

    root = Path.home() / "AppData" / "Local"
    candidates, failed = plan_cleanup(root, args.target, now=time.time())
    groups = preview_groups(candidates, root)
    if not args.summary:
        for candidate in candidates:
            print(f"  {display_path(candidate.path, root)}  ({candidate.size:,} {tr('bytes')})")
        for path in failed:
            print(tr("Skipped inaccessible path: {path}", path=display_path(path, root)), file=sys.stderr)
    elif failed:
        print(tr("{count:,} inaccessible paths.", count=len(failed)), file=sys.stderr)
    for group, values in groups.items():
        print(tr("{group}: {count:,} files ({size:,} bytes)",
                 group=tr(GROUPS[group]), count=values["count"], size=values["bytes"]))
    print(tr("{count:,} eligible files ({size:,} bytes).", count=len(candidates),
             size=sum(values["bytes"] for values in groups.values())))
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
