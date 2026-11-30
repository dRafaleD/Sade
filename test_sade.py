import io
import os
import stat
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from sade import BROWSERS, WEEK_SECONDS, inspect_file, main, plan_cleanup, remove_candidate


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

    def test_browser_plan_targets_cache_files_without_other_profile_data(self):
        profile = BROWSERS[0] / "Default"
        cache = self.create(profile / "Cache/Cache_Data/entry")
        self.create(profile / "History")
        self.create(profile / "Network/Cookies")
        self.create(profile / "Cache/Cache_Data/nested/entry")
        self.create(BROWSERS[0] / "Arbitrary folder/Cache/Cache_Data/entry")

        candidates, errors = plan_cleanup(self.root, "browser", now=self.now)

        self.assertFalse(errors)
        self.assertEqual([item.path for item in candidates], [cache])
        self.assertTrue(cache.is_file())

    def test_temp_requires_old_top_level_regular_tmp(self):
        old = self.create("Temp/old.tmp")
        self.create("Temp/new.tmp")
        self.create("Temp/sub/old.tmp")
        self.create("Temp/old.txt")
        age = self.now - WEEK_SECONDS - 60
        for path in (old, self.root / "Temp/sub/old.tmp", self.root / "Temp/old.txt"):
            os.utime(path, (age, age))

        candidates, errors = plan_cleanup(self.root, "temp", now=self.now)

        self.assertFalse(errors)
        self.assertEqual([item.path for item in candidates], [old])

    def test_reparse_points_and_shared_files_are_not_candidates(self):
        target = self.root / "example"
        for attributes, links in ((stat.FILE_ATTRIBUTE_REPARSE_POINT, 1), (0, 2)):
            metadata = Mock(st_mode=stat.S_IFREG, st_file_attributes=attributes, st_nlink=links)
            with patch.object(Path, "lstat", return_value=metadata):
                self.assertIsNone(inspect_file(target))

    def test_changed_file_is_kept_and_matching_candidate_can_be_removed(self):
        target = self.create("Temp/cache.tmp")
        age = self.now - WEEK_SECONDS - 60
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
        age = self.now - WEEK_SECONDS - 60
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
        cache = self.create(base / BROWSERS[0] / "Default/Cache/Cache_Data/hidden-cache", "abc")
        old = self.create(base / "Temp/hidden-temp.tmp", "12345")
        age = self.now - WEEK_SECONDS - 60
        os.utime(old, (age, age))
        with patch("sade.Path.home", return_value=self.root), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["all", "--lang", "en", "--summary"]), 0)
        preview = output.getvalue()
        self.assertIn("Chrome: 1 files (3 bytes)", preview)
        self.assertIn("Temporary files: 1 files (5 bytes)", preview)
        self.assertIn("2 eligible files (8 bytes)", preview)
        self.assertNotIn("hidden-", preview)
        self.assertTrue(cache.exists() and old.exists())

    def test_summary_cannot_authorize_file_removal(self):
        with patch("sade.plan_cleanup") as plan, self.assertRaises(SystemExit) as error:
            main(["temp", "--summary", "--apply"])
        self.assertEqual(error.exception.code, 2)
        plan.assert_not_called()

    def test_confirmation_is_required_before_deleting_previewed_files(self):
        target = self.create("AppData/Local/Temp/sample.tmp")
        age = self.now - WEEK_SECONDS - 60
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
