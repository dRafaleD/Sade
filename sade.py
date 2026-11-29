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

BROWSERS = (
    Path("Google/Chrome/User Data"),
    Path("Microsoft/Edge/User Data"),
    Path("BraveSoftware/Brave-Browser/User Data"),
)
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sade", description=__doc__)
    parser.add_argument("target", choices=("browser", "temp", "all"), help="Which locations to preview")
    parser.add_argument("--apply", action="store_true", help="Ask for confirmation after showing the preview")
    args = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("Sade currently supports Windows only.")

    root = Path.home() / "AppData" / "Local"
    candidates, failed = plan_cleanup(root, args.target, now=time.time())
    for candidate in candidates:
        print(f"  {display_path(candidate.path, root)}  ({candidate.size:,} bytes)")
    for path in failed:
        print(f"Skipped inaccessible path: {display_path(path, root)}", file=sys.stderr)
    print(f"{len(candidates):,} eligible files ({sum(item.size for item in candidates):,} bytes).")
    if not args.apply or not candidates:
        return int(bool(failed))

    if not sys.stdin.isatty():
        print("Cleanup requires an interactive terminal.", file=sys.stderr)
        return 2
    try:
        confirmed = input("Close the selected browsers first. Delete the previewed files? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        print()
        return 2
    if confirmed.strip().casefold() not in {"y", "yes"}:
        print("Cancelled.")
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
        print(f"Skipped changed or inaccessible file: {display_path(candidate.path, root)}", file=sys.stderr)
    print(f"Removed {removed:,} of {len(candidates):,} previewed files.")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
