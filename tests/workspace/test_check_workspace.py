"""Regression tests for the project checks. All writes go to fresh temporary roots."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("workspace", REPO / "tools/check_workspace.py")
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)


class WorkspaceChecks(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="fm-check-")
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve()

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def baseline(self):
        for name in (*checks.REQUIRED, *checks.ORIGINALS, "LICENSE"):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / name, dest)
        self.assertEqual(list(checks.check_baseline(self.root)), [])

    def test_changed_design_is_detected(self):
        self.baseline()
        for name in checks.ORIGINALS:
            with self.subTest(file=name):
                self.write(name, "changed")
                self.assertTrue(any(name in e for e in checks.check_baseline(self.root)))

    def test_missing_rules_and_truncated_mit(self):
        self.baseline()
        self.write("AGENTS.md", "   ")
        self.write("LICENSE", "MIT License\n\nCopyright (c) 2026 Example\n\nTerms deleted")
        errors = list(checks.check_baseline(self.root))
        self.assertTrue(any(e.startswith("AGENTS.md:") for e in errors))
        self.assertTrue(any(e.startswith("LICENSE:") for e in errors))

    def test_local_links_check_case_and_scope(self):
        self.write("docs/Example.md", "example")
        self.write("README.md", "[ok](docs/Example.md#title) [case](docs/example.md) "
                   "[escape](../outside.md) [external](https://example.org)\n"
                   "```md\n[ignored](absent.md)\n```\n")
        errors = list(checks.check_links(self.root))
        self.assertEqual(len(errors), 2)
        self.assertIn("docs/example.md", errors[0])
        self.assertIn("../outside.md", errors[1])

    def tasks(self, rows):
        self.write("docs/tasks/README.md", rows)
        return list(checks.check_tasks(self.root / "docs/tasks"))

    def test_status_must_match_location(self):
        for state, folder in checks.LOCATIONS.items():
            with self.subTest(state=state):
                name = (Path(folder) / "M2A-Check.md").as_posix()
                self.write("docs/tasks/" + name, "# M2A · Check\n\nRun toolchain tests.")
                self.assertEqual(self.tasks(f"| M2A | {state} | [Check]({name}) | team |"), [])
                (self.root / "docs/tasks" / name).unlink()
        self.write("docs/tasks/drafts/M2A-Check.md", "# M2A · Check\n\nRun toolchain tests.")
        errors = self.tasks("| M2A | 进行中 | [Check](drafts/M2A-Check.md) | team |")
        self.assertTrue(any("inconsistent" in e for e in errors))

    def test_empty_or_misnamed_card(self):
        row = "| M2 | 进行中 | [Check](M2-Check.md) | team |"
        for body in ("", "# M2 · Check\n", "# M3 · Wrong ID\n\nSome text"):
            with self.subTest(body=body):
                self.write("docs/tasks/M2-Check.md", body)
                self.assertTrue(any("heading" in e for e in self.tasks(row)))

    def test_unlisted_missing_duplicate_and_unknown(self):
        self.write("docs/tasks/M2-Check.md", "# M2")
        row = "| M3 | 就绪 | [Next](M3-Next.md) | team |\n"
        errors = self.tasks(row + row + row.replace("就绪", "unknown"))
        for word in ("unlisted", "missing", "duplicate", "invalid task link or status"):
            self.assertTrue(any(word in e for e in errors), word)

    @unittest.skipUnless(shutil.which("git"), "Git executable unavailable")
    def test_git_index_detects_forced_output(self):
        # Use an independent index even if the test was invoked from a Git hook.
        import os
        from unittest.mock import patch
        safe_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        with patch.dict(os.environ, safe_env, clear=True):
            subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)
            self.write("out/build/sample.bin", "test")
            self.assertEqual(list(checks.check_tracked(self.root)), [])
            subprocess.run(["git", "add", "-f", "out/build/sample.bin"], cwd=self.root, check=True)
            self.assertTrue(any("sample.bin" in e for e in checks.check_tracked(self.root)))


if __name__ == "__main__":
    unittest.main()
