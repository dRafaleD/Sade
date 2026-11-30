![Sade — Windows local privacy cleanup](assets/sade-banner.webp)

# Sade

**English** · [Türkçe](README.tr.md)

Sade is a preview-first Windows utility for clearing supported browser caches
and old temporary files from the current user profile. It runs locally, without
administrator privileges. The cleanup and analysis tools use the Python standard library.

## Quick start

Requires Windows and Python 3.10 or later. Run the commands from the repository directory.

```powershell
git clone https://github.com/dRafaleD/Sade.git
cd Sade
py -3 .\sade.py all
```

Preview is the default. To remove the listed files, close the relevant browsers,
add `--apply`, and confirm the preview in the terminal.

```powershell
py -3 .\sade.py browser --apply
```

## Terminal dashboard

```powershell
py -3 .\sade.py
```

The dashboard shows system information and shortcuts for browser caches and
temporary files. Select 1-5 for a preview, 6 for analysis, ? for command help, or 0 to exit.
Use `--no-color` or the `NO_COLOR` environment variable for plain text.

## Windows desktop app

```powershell
py -3 .\sade.py --gui
```

The desktop app requires a Python installation with Tkinter. Select browsers,
set the temporary-file age and minimum size, then click **Run analysis**.
The tabs show category totals, age groups, and up to 250 of the largest eligible
files. File paths are relative to the current user's `AppData/Local` directory.

Use **Export audit JSON** to save aggregate results to a file. To review changes,
run an analysis with matching filters, then use **Compare with previous audit**
to open an earlier JSON report. The desktop app previews local files. For cleanup,
use the CLI with a target and `--apply`.

## Photo privacy before sharing

Check a JPEG or PNG for embedded metadata and export a separate clean copy.
The inspection displays metadata categories, such as EXIF and GPS, without
printing their values.

```powershell
py -3 -m pip install Pillow
py -3 .\sade.py photo inspect .\photo.jpg
py -3 .\sade.py photo clean .\photo.jpg --output .\photo-clean.jpg
```

In the desktop app, use **Photo privacy** to select an image, inspect the
metadata categories, and choose a destination. Sade preserves orientation
and PNG transparency. The output must be a new file with the same format.
JPEGs are recompressed, and colors may change if an embedded profile is removed.
Pillow is only needed for the photo tools.

## Link cleanup and file verification

```powershell
py -3 .\sade.py link 'https://example.org/?id=42&utm_source=newsletter'
Get-Content .\links.txt | py -3 .\sade.py link --stdin
py -3 .\sade.py hash .\document.pdf
```

Link cleanup removes recognized tracking parameters, such as `utm_source` and
`fbclid`. It keeps other query parameters and fragments, and leaves URLs with
recognized signature parameters intact. Batch mode reads one link per line.
Cleaned links go to standard output and warnings go to standard error.

For file verification, add `--expect SHA256` with a trusted 64-character hex
digest. A mismatch returns exit code `1`. Both tools work offline and are
available in the desktop app under **Sharing tools**, where you can copy
the cleaned link or checksum.

## Cleanup scope

| Target | Files eligible for preview |
| --- | --- |
| `browser` | Regular files directly under `Cache/Cache_Data` in Chrome, Edge, or Brave `Default` and `Profile N` profiles in their standard locations |
| `temp` | Regular `.tmp` files directly under the current user's `AppData/Local/Temp` folder, when last modified at least seven days ago |
| `all` | Both locations |

The supported folders exclude browsing history, cookies, passwords, bookmarks,
and session data. Sade skips linked files, changed candidates, and inaccessible
paths. Applications can recreate cache files after cleanup. For reviewing
information visible online, use the companion OSINT project [Mesa](https://github.com/dRafaleD/Mesa).

## Select browsers and temporary-file age

```powershell
py -3 .\sade.py browser --browser firefox
py -3 .\sade.py browser --browser chrome --browser edge --summary
py -3 .\sade.py all --browser firefox --min-age-days 30 --summary --json
```

Chrome, Edge, and Brave are selected by default. Add `--browser` to choose
one or more browsers. Firefox is available only when explicitly selected.
For Firefox, Sade looks for standard local profiles under
`AppData/Local/Mozilla/Firefox/Profiles` and includes only recognized disk-cache
entry files directly inside `cache2/entries`. Close Firefox before applying cleanup.

Use `--min-age-days` with `temp` or `all` to raise the minimum age above the
seven-day default. With `all`, the browser selector affects browser caches
and the age selector affects temporary files. JSON reports include the active
selection under `filters`.

## Language

English is the default. Pass `--lang en` or `--lang tr`, or set the
`SADE_LANG` environment variable to select a default.

```powershell
py -3 .\sade.py --lang tr temp
```

## Preview formats

```powershell
py -3 .\sade.py all --summary
py -3 .\sade.py browser --json
py -3 .\sade.py all --summary --json
```

The default preview lists eligible files and totals by browser or temporary files.
`--summary` hides individual paths. `--json` writes one versioned report to
standard output, with counts and sizes in bytes. The full JSON includes paths
relative to the current user's `AppData/Local` folder. Combine both options
to produce a shareable summary without file names.

Both options are preview-only. Run without them to review the file list
and confirm `--apply`.

| Exit code | Meaning |
| --- | --- |
| `0` | Completed, no eligible files, or confirmation declined |
| `1` | One or more eligible paths could not be inspected or processed |
| `2` | Invalid options, unsupported platform, or cleanup confirmation unavailable |

## Local footprint analysis

Run an aggregate analysis of supported browser-cache files and temporary
files eligible for cleanup. Use shortcut 6 in the dashboard or run:

```powershell
py -3 .\sade.py audit
py -3 .\sade.py audit --browser firefox --min-age-days 30 --json
```

The terminal lists categories by size and shows file age based on the last
modification timestamp. JSON includes overall age totals under
`age_by_last_modified` and category-level totals under `age_by_group`.
Audit output shows counts and sizes without file names, file contents, or
visited URLs. Use `all`, `browser`, or `temp` to preview individual candidates.

### Compare two local audits

```powershell
py -3 .\sade.py audit --json > sade-before.json
py -3 .\sade.py audit --baseline .\sade-before.json
```

For example, run the first command before cleanup and the second afterward, on
the same Windows profile. Use the same browser, age, and size filters in both
runs. Negative deltas mean fewer eligible files or fewer bytes than before.
If a scan cannot access a location, Sade leaves the comparison unavailable.

Add `--json` to the second command for machine-readable deltas under
`comparison`. Audit reports also show the largest category and its rounded
share of eligible bytes under `largest_group`.

## Find the largest eligible files

```powershell
py -3 .\sade.py all --min-size-kib 1024 --largest-first
```

`--min-size-kib 1024` includes files of 1 MiB or larger. `--largest-first`
orders individual files by size in text and JSON previews. Use the same
size filter with `--apply` to keep the cleanup limited to those candidates.
JSON includes an explicit size threshold under `filters.min_size_kib` and
a `sort` value of `size_desc` when the corresponding options are used.

## Development

```powershell
py -3 -m unittest -v
```

The tests use temporary fixtures. [MIT license](LICENSE).
