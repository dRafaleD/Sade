![Sade — Windows local privacy cleanup](assets/sade-banner.webp)

# Sade

**English** · [Türkçe](README.tr.md)

Sade is a preview-first Windows utility for clearing supported browser caches
and old temporary files from the current user profile. It runs locally, without
administrator privileges or third-party Python dependencies.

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

## Language

English is the default. Pass `--lang en` or `--lang tr`, or set the
`SADE_LANG` environment variable to select a default.

```powershell
py -3 .\sade.py --lang tr temp
```

## Development

```powershell
py -3 -m unittest -v
```

The tests use temporary fixtures. [MIT license](LICENSE).
