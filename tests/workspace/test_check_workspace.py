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
        for name in checks.REQUIRED:
            self.write(name, "nonempty entry")
        for name in (*checks.ORIGINALS, "LICENSE"):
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

    def test_collaboration_entries_require_exact_names(self):
        self.baseline()
        for name in ("docs/README.md", "docs/AGENTS.md", "tools/README.md", "tools/AGENTS.md",
                     "docs/templates/HANDOFF.md", "docs/development/Codex-Collaboration.md",
                     "docs/development/Ubuntu.md", ".github/pull_request_template.md"):
            with self.subTest(name=name):
                path = self.root / name
                path.rename(path.with_suffix(".MD"))
                errors = list(checks.check_baseline(self.root))
                self.assertTrue(any(e.startswith(name + ":") for e in errors), errors)

    def test_local_links_check_case_and_scope(self):
        self.write("docs/Example.md", "example")
        self.write("README.md", "[ok](docs/Example.md#title) [case](docs/example.md) "
                   "[escape](../outside.md) [external](https://example.org)\n"
                   "```md\n[ignored](absent.md)\n```\n")
        errors = list(checks.check_links(self.root))
        self.assertEqual(len(errors), 2)
        self.assertIn("docs/example.md", errors[0])
        self.assertIn("../outside.md", errors[1])

    def test_links_from_tools_and_pr_template(self):
        for name in ("tools/README.md", "tools/AGENTS.md", ".github/pull_request_template.md"):
            self.write(name, "[missing](../docs/Old.md)")
        self.assertEqual(len(list(checks.check_links(self.root))), 3)

    def tasks(self, rows):
        self.write("docs/tasks/README.md", rows)
        return list(checks.check_tasks(self.root / "docs/tasks"))

    def test_status_must_match_location(self):
        current = ("草案", "就绪", "进行中", "阻塞", "待验收")
        for state in (*current, "已归档"):
            for folder in ("", "archive/", "drafts/", "nested/", "archive/nested/"):
                with self.subTest(state=state, folder=folder):
                    name = folder + "M2A-Check.md"
                    self.write("docs/tasks/" + name, "# M2A · Check\n\nRun toolchain tests.")
                    errors = self.tasks(f"| M2A | {state} | [Check]({name}) | team |")
                    expected = "" if state in current else "archive/"
                    if folder == expected:
                        self.assertEqual(errors, [])
                    else:
                        self.assertTrue(any("inconsistent" in e for e in errors), errors)
                    (self.root / "docs/tasks" / name).unlink()

    def test_normal_and_direct_archive_links(self):
        # Moving a completed card and an explicitly closed draft changes both directions.
        rows = ("| M2 | 待验收 | [Done](M2-Done.md) | review |\n"
                "| M3 | 草案 | [Closed](M3-Closed.md) | authorized |")
        self.assertEqual(self.tasks_with_cards(rows), [])
        self.assertEqual(list(checks.check_links(self.root)), [])

        folder = self.root / "docs/tasks"
        (folder / "archive").mkdir()
        for name in ("M2-Done.md", "M3-Closed.md"):
            (folder / name).rename(folder / "archive" / name)
        archived = ("| M2 | 已归档 | [Done](archive/M2-Done.md) | reviewed |\n"
                    "| M3 | 已归档 | [Closed](archive/M3-Closed.md) | approved |")
        self.assertEqual(self.tasks(archived), [])
        self.assertEqual(len(list(checks.check_links(self.root))), 4)
        self.assertEqual(self.tasks_with_cards(archived, archived=True), [])
        self.assertEqual(list(checks.check_links(self.root)), [])

    def tasks_with_cards(self, rows, archived=False):
        folder, index = ("archive/", "../README.md") if archived else ("", "README.md")
        self.write("docs/README.md", f"[Done](tasks/{folder}M2-Done.md) "
                   f"[Closed](tasks/{folder}M3-Closed.md)")
        for key, title in (("M2", "Done"), ("M3", "Closed")):
            self.write(f"docs/tasks/{folder}{key}-{title}.md",
                       f"# {key} · {title}\n\n[Index]({index})")
        return self.tasks(rows)

    def test_task_path_case_is_exact(self):
        self.write("docs/tasks/archive/M2-Check.md", "# M2 · Check\n\nDone.")
        for path in ("Archive/M2-Check.md", "archive/M2-check.md"):
            with self.subTest(path=path):
                errors = self.tasks(f"| M2 | 已归档 | [Check]({path}) | team |")
                self.assertTrue(any("missing task file" in e for e in errors), errors)
                self.assertTrue(any("unlisted task" in e for e in errors), errors)
                self.assertTrue(any(path in e for e in checks.check_links(self.root)))

    def test_empty_or_misnamed_card(self):
        row = "| M2 | 进行中 | [Check](M2-Check.md) | team |"
        for body in ("", "# M2 · Check\n", "# M3 · Wrong ID\n\nSome text"):
            with self.subTest(body=body):
                self.write("docs/tasks/M2-Check.md", body)
                self.assertTrue(any("heading" in e for e in self.tasks(row)))

    def test_duplicate_id_across_current_and_archive(self):
        self.write("docs/tasks/M2-Check.md", "# M2 · Check\n\nCurrent.")
        self.write("docs/tasks/archive/M2-Old.md", "# M2 · Old\n\nDone.")
        errors = self.tasks("| M2 | 就绪 | [Check](M2-Check.md) | team |\n"
                            "| M2 | 已归档 | [Old](archive/M2-Old.md) | team |")
        self.assertTrue(any("duplicate" in e for e in errors), errors)

    def test_unlisted_missing_and_invalid_rows(self):
        self.write("docs/tasks/M2-Check.md", "# M2 · Check\n\nReady.")
        self.write("docs/tasks/drafts/M4-Old.MD", "# M4 · Old\n\nDraft.")
        row = "| M3 | 就绪 | [Next](M3-Next.md) | team |"
        errors = self.tasks(row)
        self.assertIn("docs/tasks/M2-Check.md: unlisted task", errors)
        self.assertIn("docs/tasks/drafts/M4-Old.MD: unlisted task", errors)
        self.assertIn("docs/tasks/M3-Next.md: missing task file", errors)
        self.assertTrue(any("invalid task link or status" in e
                            for e in self.tasks(row.replace("就绪", "unknown"))))
        self.assertTrue(any("expected ID" in e for e in self.tasks(row.replace("team", ""))))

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
