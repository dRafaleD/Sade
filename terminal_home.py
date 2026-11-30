"""Sade's terminal dashboard and preview-only menu."""

import os
import platform
import shutil
import sys


WORDMARK = (
    "  ____    _    ____  _____",
    r" / ___|  / \  |  _ \| ____|",
    r" \___ \ / _ \ | | | |  _|",
    r"  ___) / ___ \| |_| | |___",
    r" |____/_/   \_\____/|_____|",
)

FILE_MARK = (
    "    +-------+",
    "  +-------+ |",
    "+------+  | +",
    "| . .  |  +     .",
    "+------+      .",
)

ACTIONS = {
    "1": ("All default locations", ("all",)),
    "2": ("Chromium browser caches", ("browser",)),
    "3": ("Firefox disk cache", ("browser", "--browser", "firefox")),
    "4": ("Temporary files", ("temp",)),
    "5": ("All locations with Firefox", (
        "all", "--browser", "chrome", "--browser", "edge", "--browser", "brave", "--browser", "firefox",
    )),
    "6": ("Local footprint analysis", ("audit",)),
}


def supports_color() -> bool:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return False
    return bool(os.name != "nt" or os.environ.get("WT_SESSION") or os.environ.get("ANSICON")
                or os.environ.get("COLORTERM") or os.environ.get("TERM", "").startswith("xterm"))


def render_home(tr, *, width: int, color: bool) -> str:
    def accent(text):
        return f"\033[92m{text}\033[0m" if color else text

    if width >= 58:
        header = [accent(f"{line:<31}{icon}") for line, icon in zip(WORDMARK, FILE_MARK)]
    elif width >= 28:
        header = [accent(line) for line in WORDMARK]
    else:
        header = [accent("SADE")]

    lines = [
        *header,
        tr("Local privacy cleanup"),
        "",
        f"{tr('System')}  {platform.system()} {platform.release()}",
        f"Python  {platform.python_version()}",
        f"{tr('Mode')}    {tr('Preview only')}",
        "",
        accent(tr("Quick previews")),
    ]
    lines.extend(f"  {accent(key)}  {tr(label)}" for key, (label, _) in ACTIONS.items())
    lines.append(f"  {accent('?')}  {tr('Help')}    {accent('0')}  {tr('Exit')}")
    return "\n".join(lines)


def show_home(tr, run_preview, *, no_color: bool) -> int:
    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(render_home(tr, width=width, color=not no_color and supports_color()))
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return 0

    while True:
        try:
            choice = input(f"\n{tr('Select a preview')} > ").strip()
        except EOFError:
            return 0
        except KeyboardInterrupt:
            print()
            return 130
        if choice in {"0", "q", "exit"}:
            return 0
        if choice == "?":
            run_preview(["--help"])
            continue
        if choice not in ACTIONS:
            print(tr("Choose 1-6, ? for help, or 0 to exit."))
            continue
        try:
            run_preview([*ACTIONS[choice][1], "--summary"])
        except KeyboardInterrupt:
            print()
            return 130
