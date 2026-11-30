import io
import json
import os
import stat
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from sade import BROWSER_PATHS, DAY_SECONDS, desktop_scan, inspect_file, largest_group, main, plan_cleanup, remove_candidate

from terminal_home import FILE_MARK, render_home, show_home


class AuditSummaryTests(unittest.TestCase):
    def test_zero_size_has_no_largest_category(self):
        self.assertIsNone(largest_group({"temp": {"count": 1, "bytes": 0}}, 0))

    def test_equal_sizes_choose_a_stable_category(self):
        groups = {"temp": {"count": 1, "bytes": 5}, "edge": {"count": 1, "bytes": 5}}
        self.assertEqual(largest_group(groups, 10), {"group": "edge", "share_percent": 50})


class TerminalHomeTests(unittest.TestCase):
    def test_wide_home_shows_wordmark_and_file_icon_and_compact_home_uses_title(self):
        identity = lambda message: message
        wide = render_home(identity, width=80, color=False)
        compact = render_home(identity, width=24, color=False)
        self.assertIn(FILE_MARK[0], wide)
        self.assertTrue(compact.startswith("SADE"))
        self.assertNotIn(FILE_MARK[0], compact)
        self.assertIn("Preview only", wide)

    def test_menu_dispatches_fixed_preview_options(self):
        output = io.StringIO()
        output.isatty = lambda: True
        run_preview = Mock()
        with (
            patch("terminal_home.sys.stdin", Mock(isatty=lambda: True)),
            patch("builtins.input", side_effect=["--apply", "3", "6", "?", "0"]),
            redirect_stdout(output),
        ):
            self.assertEqual(show_home(lambda message: message, run_preview, no_color=True), 0)
        self.assertEqual([call.args[0] for call in run_preview.call_args_list], [
            ["browser", "--browser", "firefox", "--summary"], ["audit", "--summary"], ["--help"],
        ])
        self.assertIn("Choose 1-6", output.getvalue())
        self.assertNotIn(chr(27), output.getvalue())


@unittest.skipUnless(os.name == "nt", "Windows file cleanup")
class CleanupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.now = time.time()

    def create(self, relative, content="fixture"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_redirected_home_is_turkish_and_does_not_scan_or_prompt(self):
        with (
            patch("sade.plan_cleanup") as plan,
            patch("builtins.input") as prompt,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["--lang", "tr", "--no-color"]), 0)
        self.assertIn("Hızlı önizlemeler", output.getvalue())
        self.assertNotIn(chr(27), output.getvalue())
        plan.assert_not_called()
        prompt.assert_not_called()

    def test_apply_requires_an_explicit_target(self):
        with patch("sade.show_home") as home, self.assertRaises(SystemExit) as error:
            main(["--apply"])
        self.assertEqual(error.exception.code, 2)
        home.assert_not_called()

    def test_gui_launch_uses_requested_language_without_scanning(self):
        launch = Mock(return_value=0)
        with patch.dict("sys.modules", {"desktop": Mock(launch=launch)}), patch("sade.plan_cleanup") as plan:
            self.assertEqual(main(["--lang", "tr", "--gui"]), 0)
        self.assertEqual(launch.call_args.args[1], "tr")
        self.assertEqual(launch.call_args.args[2]["temp"], "Geçici dosyalar")
        plan.assert_not_called()

    def test_gui_does_not_accept_cleanup_flags(self):
        launch = Mock()
        with patch.dict("sys.modules", {"desktop": Mock(launch=launch)}), self.assertRaises(SystemExit) as error:
            main(["--gui", "temp", "--apply"])
        self.assertEqual(error.exception.code, 2)
        launch.assert_not_called()

    def test_browser_plan_targets_cache_files_without_other_profile_data(self):
        profile = BROWSER_PATHS['chrome'] / "Default"
        cache = self.create(profile / "Cache/Cache_Data/entry")
        self.create(profile / "History")
        self.create(profile / "Network/Cookies")
        self.create(profile / "Cache/Cache_Data/nested/entry")
        self.create(BROWSER_PATHS['chrome'] / "Arbitrary folder/Cache/Cache_Data/entry")

        candidates, errors = plan_cleanup(self.root, "browser", now=self.now)

        self.assertFalse(errors)
        self.assertEqual([item.path for item in candidates], [cache])
        self.assertTrue(cache.is_file())

    def test_repeated_browser_selection_applies_only_to_the_chosen_browser(self):
        base = Path("AppData/Local")
        cache = Path("Default/Cache/Cache_Data/entry")
        chrome = self.create(base / BROWSER_PATHS["chrome"] / cache)
        edge = self.create(base / BROWSER_PATHS["edge"] / cache)
        brave = self.create(base / BROWSER_PATHS["brave"] / cache)
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.sys.stdin", Mock(isatty=lambda: True)),
            patch("builtins.input", return_value="yes"),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["browser", "--browser", "edge", "--browser", "edge", "--apply"]), 0)
        self.assertFalse(edge.exists())
        self.assertTrue(chrome.exists() and brave.exists())
        self.assertIn("Edge: 1 file", output.getvalue())

    def test_browser_filter_is_invalid_for_temp_target(self):
        with patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
            main(["temp", "--browser", "edge"])
        self.assertEqual(error.exception.code, 2)
        plan.assert_not_called()

    def test_firefox_opt_in_only_previews_recognizable_disk_cache_entries(self):
        base = Path("AppData/Local")
        profile = base / BROWSER_PATHS["firefox"] / "acbd1234.default-release"
        entry = self.create(profile / "cache2/entries" / ("A1" * 20), "disk cache")
        others = [
            self.create(profile / "cache2/index"),
            self.create(profile / "cache2/entries/notes.txt"),
            self.create(profile / "cache2/entries/nested" / ("B2" * 20)),
            self.create(profile / "places.sqlite"),
            self.create(profile / "cookies.sqlite"),
            self.create("AppData/Roaming/Mozilla/Firefox/Profiles/example/cache2/entries/" + "C3" * 20),
        ]
        with (
            patch("sade.Path.home", return_value=self.root),
            redirect_stdout(io.StringIO()) as default_output,
        ):
            self.assertEqual(main(["all", "--json"]), 0)
        self.assertEqual(json.loads(default_output.getvalue())["eligible_count"], 0)
        with (
            patch("sade.Path.home", return_value=self.root),
            redirect_stdout(io.StringIO()) as selected_output,
        ):
            self.assertEqual(main(["browser", "--browser", "firefox", "--json"]), 0)
        report = json.loads(selected_output.getvalue())
        relative = entry.relative_to(self.root / base).as_posix()
        self.assertEqual(report["files"], [{"path": relative, "bytes": 10}])
        self.assertEqual(report["groups"], {"firefox": {"count": 1, "bytes": 10}})
        self.assertTrue(entry.exists() and all(path.exists() for path in others))

    def test_temp_requires_old_top_level_regular_tmp(self):
        old = self.create("Temp/old.tmp")
        self.create("Temp/new.tmp")
        self.create("Temp/sub/old.tmp")
        self.create("Temp/old.txt")
        age = self.now - (7 * DAY_SECONDS) - 60
        for path in (old, self.root / "Temp/sub/old.tmp", self.root / "Temp/old.txt"):
            os.utime(path, (age, age))

        candidates, errors = plan_cleanup(self.root, "temp", now=self.now)

        self.assertFalse(errors)
        self.assertEqual([item.path for item in candidates], [old])

    def test_minimum_age_leaves_newer_temp_files_and_does_not_filter_browser_cache(self):
        base = Path("AppData/Local")
        old = self.create(base / "Temp/old.tmp")
        recent = self.create(base / "Temp/recent.tmp")
        cache = self.create(base / BROWSER_PATHS["chrome"] / "Default/Cache/Cache_Data/entry")
        now = int(self.now)
        for path, days in ((old, 30), (recent, 10)):
            timestamp_ns = (now - days * DAY_SECONDS) * 1_000_000_000
            os.utime(path, ns=(timestamp_ns, timestamp_ns))
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.time.time", return_value=now),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["all", "--browser", "chrome", "--min-age-days", "30", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["eligible_count"], 2)
        self.assertEqual(report["filters"], {"browsers": ["chrome"], "temp_min_age_days": 30})
        self.assertIn("Temp/old.tmp", [item["path"] for item in report["files"]])
        self.assertTrue(cache.exists() and recent.exists() and old.exists())

    def test_invalid_minimum_age_is_rejected_before_planning(self):
        for args in (["temp", "--min-age-days", "6"], ["browser", "--min-age-days", "30"]):
            with self.subTest(args=args), patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 2)
            plan.assert_not_called()

    def test_reparse_points_and_shared_files_are_not_candidates(self):
        target = self.root / "example"
        for attributes, links in ((stat.FILE_ATTRIBUTE_REPARSE_POINT, 1), (0, 2)):
            metadata = Mock(st_mode=stat.S_IFREG, st_file_attributes=attributes, st_nlink=links)
            with patch.object(Path, "lstat", return_value=metadata):
                self.assertIsNone(inspect_file(target))

    def test_changed_file_is_kept_and_matching_candidate_can_be_removed(self):
        target = self.create("Temp/cache.tmp")
        age = self.now - (7 * DAY_SECONDS) - 60
        os.utime(target, (age, age))
        candidates, _ = plan_cleanup(self.root, "temp", now=self.now)
        target.write_text("changed", encoding="utf-8")
        self.assertFalse(remove_candidate(candidates[0]))
        self.assertEqual(target.read_text(encoding="utf-8"), "changed")

        os.utime(target, (age, age))
        candidates, _ = plan_cleanup(self.root, "temp", now=self.now)
        self.assertTrue(remove_candidate(candidates[0]))
        self.assertFalse(target.exists())

    def test_turkish_preview_and_confirmation(self):
        target = self.create("AppData/Local/Temp/sample.tmp")
        age = self.now - (7 * DAY_SECONDS) - 60
        os.utime(target, (age, age))
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.sys.stdin", Mock(isatty=lambda: True)),
            patch("builtins.input", return_value="evet") as confirm,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["temp", "--lang", "tr", "--apply"]), 0)
        self.assertIn("1 uygun dosya", output.getvalue())
        self.assertIn("[e/H]", confirm.call_args.args[0])
        self.assertFalse(target.exists())

    def test_summary_groups_eligible_files_without_showing_paths(self):
        base = Path("AppData/Local")
        cache = self.create(base / BROWSER_PATHS['chrome'] / "Default/Cache/Cache_Data/hidden-cache", "abc")
        old = self.create(base / "Temp/hidden-temp.tmp", "12345")
        age = self.now - (7 * DAY_SECONDS) - 60
        os.utime(old, (age, age))
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["all", "--lang", "en", "--summary"]), 0)
        preview = output.getvalue()
        self.assertIn("Chrome: 1 file (3 bytes)", preview)
        self.assertIn("Temporary files: 1 file (5 bytes)", preview)
        self.assertIn("2 eligible files (8 bytes)", preview)
        self.assertNotIn("hidden-", preview)
        self.assertTrue(cache.exists() and old.exists())

    def test_summary_cannot_authorize_file_removal(self):
        with patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
            main(["temp", "--summary", "--apply"])
        self.assertEqual(error.exception.code, 2)
        plan.assert_not_called()

    def test_json_preview_uses_local_relative_paths_and_stable_keys(self):
        target = self.create("AppData/Local/Temp/örnek.tmp", "data")
        age = self.now - (7 * DAY_SECONDS) - 60
        os.utime(target, (age, age))
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["temp", "--lang", "tr", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["eligible_count"], 1)
        self.assertEqual(report["groups"], {"temp": {"count": 1, "bytes": 4}})
        self.assertEqual(report["files"], [{"path": "Temp/örnek.tmp", "bytes": 4}])
        self.assertTrue(target.exists())

    def test_json_summary_reports_scan_error_without_exposing_paths(self):
        root = self.root / "AppData" / "Local"
        blocked = root / "Temp" / "private.tmp"
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.plan_cleanup", return_value=([], [blocked])),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as error,
        ):
            self.assertEqual(main(["temp", "--json", "--summary"]), 1)
        self.assertEqual(error.getvalue(), "")
        report = json.loads(output.getvalue())
        self.assertEqual(report["inaccessible_count"], 1)
        self.assertNotIn("files", report)
        self.assertNotIn("inaccessible_paths", report)
        self.assertNotIn("private.tmp", output.getvalue())

    def test_size_preview_starts_with_largest_file_and_includes_exact_minimum(self):
        base = Path("AppData/Local/Temp")
        small = self.create(base / "small.tmp", "x" * 1023)
        equal = self.create(base / "a-equal.tmp", "x" * 1024)
        large = self.create(base / "z-large.tmp", "x" * 2048)
        age = self.now - (7 * DAY_SECONDS) - 60
        for path in (small, equal, large):
            os.utime(path, (age, age))
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["temp", "--min-size-kib", "1", "--largest-first", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["filters"]["min_size_kib"], 1)
        self.assertEqual(report["sort"], "size_desc")
        self.assertEqual(report["eligible_bytes"], 3072)
        self.assertEqual([item["path"] for item in report["files"]], ["Temp/z-large.tmp", "Temp/a-equal.tmp"])
        self.assertTrue(small.exists() and equal.exists() and large.exists())

    def test_apply_uses_the_same_size_filter_as_preview(self):
        base = Path("AppData/Local/Temp")
        small = self.create(base / "small.tmp", "short")
        eligible = self.create(base / "eligible.tmp", "x" * 1024)
        age = self.now - (7 * DAY_SECONDS) - 60
        for path in (small, eligible):
            os.utime(path, (age, age))
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.sys.stdin", Mock(isatty=lambda: True)),
            patch("builtins.input", return_value="yes"),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["temp", "--lang", "en", "--min-size-kib", "1", "--apply"]), 0)
        self.assertNotIn("small.tmp", output.getvalue())
        self.assertTrue(small.exists())
        self.assertFalse(eligible.exists())

    def test_invalid_size_filter_does_not_start_scan(self):
        with patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
            main(["temp", "--min-size-kib", "0"])
        self.assertEqual(error.exception.code, 2)
        plan.assert_not_called()

    def test_json_cannot_authorize_file_removal(self):
        with patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
            main(["temp", "--json", "--apply"])
        self.assertEqual(error.exception.code, 2)
        plan.assert_not_called()

    def test_audit_reports_age_boundary_totals_without_file_names_or_contents(self):
        base = Path("AppData/Local")
        cache = base / BROWSER_PATHS["chrome"] / "Default/Cache/Cache_Data"
        now = int(self.now)
        fixtures = [
            (self.create(cache / "secret-future", "xx"), -1),
            (self.create(cache / "secret-recent", "xxx"), 6),
            (self.create(base / "Temp/secret-week.tmp", "xxxx"), 7),
            (self.create(base / "Temp/secret-month.tmp", "xxxxx"), 30),
            (self.create(base / "Temp/secret-old.tmp", "xxxxxx"), 90),
            (self.create(base / "Temp/secret-too-new.tmp", "ignored"), 6),
        ]
        for path, days in fixtures:
            timestamp_ns = (now - days * DAY_SECONDS) * 1_000_000_000
            os.utime(path, ns=(timestamp_ns, timestamp_ns))
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.time.time", return_value=now),
            patch("builtins.input") as prompt,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["audit", "--lang", "tr", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["target"], "audit")
        self.assertEqual(report["eligible_count"], 5)
        self.assertEqual(report["eligible_bytes"], 20)
        self.assertEqual(report["largest_group"], {"group": "temp", "share_percent": 75})
        self.assertEqual(report["age_by_last_modified"], {
            "future": {"count": 1, "bytes": 2},
            "under_7_days": {"count": 1, "bytes": 3},
            "days_7_29": {"count": 1, "bytes": 4},
            "days_30_89": {"count": 1, "bytes": 5},
            "days_90_plus": {"count": 1, "bytes": 6},
        })
        self.assertEqual(report["age_by_group"]["chrome"]["under_7_days"], {"count": 1, "bytes": 3})
        self.assertEqual(report["age_by_group"]["temp"]["under_7_days"], {"count": 0, "bytes": 0})
        self.assertEqual(report["age_by_group"]["temp"]["days_90_plus"], {"count": 1, "bytes": 6})
        self.assertNotIn("files", report)
        self.assertNotIn("inaccessible_paths", report)
        self.assertNotIn("secret-", output.getvalue())
        self.assertTrue(all(path.exists() for path, _ in fixtures))
        prompt.assert_not_called()

    def test_audit_text_localizes_and_hides_inaccessible_paths(self):
        root = self.root / "AppData" / "Local"
        blocked = root / "Temp" / "secret.tmp"
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.plan_cleanup", return_value=([], [blocked])),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(main(["audit", "--lang", "tr"]), 1)
        self.assertIn("Yerel dijital ayak izi analizi", output.getvalue())
        self.assertIn("1 konuma erişilemedi", errors.getvalue())
        self.assertNotIn("secret.tmp", output.getvalue() + errors.getvalue())

    def test_desktop_scan_reuses_audit_json_without_exporting_preview_paths(self):
        base = Path("AppData/Local")
        self.create(base / BROWSER_PATHS["chrome"] / "Default/Cache/Cache_Data/cache-file", "x" * 2048)
        self.create(base / BROWSER_PATHS["chrome"] / "Default/Cache/Cache_Data/small-file", "small")
        with (
            patch("sade.Path.home", return_value=self.root),
            patch("sade.time.time", return_value=self.now),
        ):
            report, rows = desktop_scan(("chrome",), 7, 1)
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["audit", "--browser", "chrome", "--min-size-kib", "1", "--json"]), 0)
        self.assertEqual(report, json.loads(output.getvalue()))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0][0].endswith("/cache-file"))
        self.assertEqual(rows[0][1], 2048)
        self.assertNotIn("cache-file", json.dumps(report))

    def test_audit_rejects_apply_and_file_ordering_before_scanning(self):
        for option in ("--apply", "--largest-first"):
            with self.subTest(option=option), patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
                main(["audit", option])
            self.assertEqual(error.exception.code, 2)
            plan.assert_not_called()

    def test_audit_can_compare_previous_json_and_shows_new_and_removed_groups(self):
        base = Path("AppData/Local")
        cache_path = Path("Default/Cache/Cache_Data")
        chrome = self.create(base / BROWSER_PATHS["chrome"] / cache_path / "private-entry", "12345")
        baseline = self.root / "before.json"
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["audit", "--browser", "chrome", "--browser", "edge", "--json"]), 0)
        baseline.write_text(output.getvalue(), encoding="utf-16")
        chrome.unlink()
        self.create(base / BROWSER_PATHS["edge"] / cache_path / "new-entry", "123")
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["audit", "--browser", "edge", "--browser", "chrome",
                                   "--baseline", str(baseline), "--json"]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["comparison"], {
            "status": "ok", "count_delta": 0, "bytes_delta": -2,
            "groups": {
                "chrome": {"count_delta": -1, "bytes_delta": -5},
                "edge": {"count_delta": 1, "bytes_delta": 3},
            },
        })
        self.assertNotIn("private-entry", output.getvalue())
        self.assertNotIn("new-entry", output.getvalue())

    def test_incompatible_or_incomplete_baseline_is_rejected_before_scan(self):
        baseline = self.root / "audit.json"
        report = {
            "target": "audit", "schema_version": 1, "eligible_count": 0,
            "eligible_bytes": 0, "inaccessible_count": 0, "groups": {},
            "filters": {"browsers": ["chrome"], "temp_min_age_days": 7},
        }
        for args, fields in (
            (["--min-age-days", "30"], {}),
            ([], {"groups": {"chrome": {"count": 1, "bytes": 5}}}),
            ([], {"inaccessible_count": 1}),
        ):
            baseline.write_text(json.dumps({**report, **fields}), encoding="utf8")
            with self.subTest(args=args, fields=fields), patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
                main(["audit", "--browser", "chrome", "--baseline", str(baseline), *args])
            self.assertEqual(error.exception.code, 2)
            plan.assert_not_called()

    def test_incomplete_current_audit_omits_comparison_deltas(self):
        baseline = self.root / "audit.json"
        baseline.write_text(json.dumps({
            "target": "audit", "schema_version": 1, "eligible_count": 0,
            "eligible_bytes": 0, "inaccessible_count": 0, "groups": {},
            "filters": {"browsers": ["chrome"], "temp_min_age_days": 7},
        }), encoding="utf8")
        with (
            patch("sade.plan_cleanup", return_value=([], [self.root / "unavailable"])),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["audit", "--browser", "chrome", "--baseline", str(baseline), "--json"]), 1)
        self.assertEqual(json.loads(output.getvalue())["comparison"], {"status": "incomplete"})

    def test_confirmation_is_required_before_deleting_previewed_files(self):
        target = self.create("AppData/Local/Temp/sample.tmp")
        age = self.now - (7 * DAY_SECONDS) - 60
        os.utime(target, (age, age))
        with patch("sade.Path.home", return_value=self.root):
            self.assertEqual(main(["temp"]), 0)
            self.assertTrue(target.exists())
            with patch("sade.sys.stdin", Mock(isatty=lambda: False)):
                self.assertEqual(main(["temp", "--apply"]), 2)
            self.assertTrue(target.exists())
            with patch("sade.sys.stdin", Mock(isatty=lambda: True)), patch("builtins.input", return_value="n"):
                self.assertEqual(main(["temp", "--apply"]), 0)
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
