"""Black-box cleanup checks. Never point the CLI at the working checkout."""
import json
from unittest.mock import patch
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import tempfile
import unittest

if __package__:
    from .test_cleanup_build import make_build
else:
    from test_cleanup_build import make_build


REPO = Path(__file__).resolve().parents[2]
BASELINE = (
    "README.md", "AGENTS.md", "CMakeLists.txt", "CMakePresets.json", "LICENSE",
    "tools/envcheck/CMakeLists.txt", "tools/envcheck/CMakePresets.json",
    "tools/cleanup.py", "tools/_cleanup_build.py", "tools/_cleanup_fs.py",
)
FIRST, SECOND = "tmp:M0A/demo", "tmp:M0A/demo2"


def inventory(root):
    """Observe bytes, empty directories and links without traversing link targets."""
    result = {}
    for path in root.rglob("*"):
        key = path.relative_to(root)
        if path.is_symlink():
            result[key] = ("link", os.readlink(path))
        elif path.is_dir():
            result[key] = ("dir",)
        else:
            result[key] = ("file", path.stat().st_mtime_ns, path.read_bytes())
    return result


class CleanupCLI(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="fm-clean-")
        self.addCleanup(area.cleanup)
        self.area = Path(area.name).resolve()
        self.root = self.area / "FinalMaybe"
        for name in BASELINE:
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / name, dest)
        self.tmp = self.root / "out/tmp/M0A"
        self.control = self.area / "outside.txt"
        self.control.write_bytes(b"preserve")

    def cli(self, *args, reject=False):
        before = inventory(self.area) if reject else None
        result = subprocess.run(
            [sys.executable, "-B", str(self.root / "tools/cleanup.py"), *args],
            cwd=self.area, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
        )
        if reject:
            self.assertNotEqual(result.returncode, 0, args)
            self.assertEqual(inventory(self.area), before, args)
        else:
            self.assertEqual(result.returncode, 0, (args, result.stdout, result.stderr))
        return result.stdout

    def new(self, target=FIRST):
        self.cli("new", target)
        run = self.tmp / target.split("/")[-1]
        self.assertTrue((run / "data").is_dir())
        self.assertTrue(any(p.is_file() for p in run.iterdir()), "missing ownership marker")
        (run / "data/sample.bin").write_bytes(b"\x00\xff\r\n")
        return run

    def preview(self, *targets):
        before = inventory(self.area)
        plan = json.loads(self.cli("preview", *targets, "--json"))
        self.assertEqual(inventory(self.area), before)
        self.assertIsInstance(plan["targets"], list)
        self.assertEqual(len(plan["targets"]), len(targets))
        self.assertIsInstance(plan["token"], str)
        self.assertTrue(plan["token"])
        return plan

    def test_default_and_status_are_read_only(self):
        for populated in (False, True):
            if populated:
                self.new()
            before = inventory(self.area)
            self.cli()
            self.cli("status")
            self.assertEqual(inventory(self.area), before)

    def test_new_ctest_requires_only_a_test_registration(self):
        directory = make_build(self.root)
        target = "build:linux-gcc"
        self.preview(target)
        # Independent CTest LastTestRun fixture for the test name "review_smoke".
        relative = "Testing/Temporary/LastTestRun/721defa9f6ad030ec852bcfcfb988ce9.stamp"
        stamp = directory / relative
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        error = json.loads(self.cli("preview", target, "--json", reject=True))["error"]
        self.assertIn(relative, error)
        with (self.root / "tools/_cleanup_build.py").open("a", encoding="utf-8") as registry:
            registry.write('\nBUILD_TESTS += ("review_smoke",)\n')
        self.assertIn(relative, self.preview(target)["targets"][0]["entries"])
        stamp.rename(stamp.parent.parent / stamp.name)
        error = json.loads(self.cli("preview", target, "--json", reject=True))["error"]
        self.assertIn("Testing/Temporary/" + stamp.name, error)

    def test_new_executable_keeps_preview_and_confirmation_checks(self):
        directory = make_build(self.root)
        target = "build:linux-gcc"
        obj = directory / "CMakeFiles/fm_review_fixture.dir/demo.cpp.o"
        obj.parent.mkdir()
        obj.write_bytes(b"object")
        (directory / "fm_review_fixture").touch()
        error = json.loads(self.cli("preview", target, "--json", reject=True))["error"]
        self.assertIn("CMakeFiles/fm_review_fixture.dir", error)
        with (self.root / "tools/_cleanup_build.py").open("a", encoding="utf-8") as registry:
            registry.write('\nBUILD_TARGETS += (Target("executable", "fm_review_fixture", "", ("demo.cpp",)),)\n')
        token = self.preview(target)["token"]
        obj.write_bytes(b"changed object")
        error = json.loads(self.cli("apply", target, "--confirm", token, "--json", reject=True))["error"]
        self.assertIn("重新预览", error)
        token = self.preview(target)["token"]
        (obj.parent / "foreign.cpp.o").touch()
        error = json.loads(self.cli("apply", target, "--confirm", token, "--json", reject=True))["error"]
        self.assertIn("foreign.cpp.o", error)

    def test_no_implicit_target_or_arbitrary_paths(self):
        self.new()
        for path in ("out/evidence/M0A/result.txt", "out/release/app.zip"):
            sample = self.root / path
            sample.parent.mkdir(parents=True)
            sample.write_bytes(b"preserve")
        self.cli("preview", reject=True)
        self.cli("apply", reject=True)
        self.cli("apply", FIRST, reject=True)
        for target in ("out", "out/tmp/M0A/demo", str(self.control), "tmp:M0A/../demo",
                       "out/evidence/M0A", "out/release", "evidence:M0A", "release:app"):
            with self.subTest(target=target):
                self.cli("preview", target, "--json", reject=True)

    def test_apply_deletes_only_previewed_run_and_counts_marker(self):
        run, other = self.new(), self.new(SECOND)
        (run / "data/empty").mkdir()
        (run / "data/测试 文件.bin").write_bytes(bytes(range(256)))
        files = [p for p in run.rglob("*") if p.is_file()]
        expected = len(files), sum(p.stat().st_size for p in files)
        kept = inventory(other)
        plan = self.preview(FIRST)
        self.assertEqual((plan["files"], plan["bytes"]), expected)
        self.cli("apply", SECOND, "--confirm", plan["token"], "--json", reject=True)
        done = json.loads(self.cli("apply", FIRST, "--confirm", plan["token"], "--json"))
        self.assertEqual((done["deleted_files"], done["deleted_bytes"]), expected)
        self.assertFalse(run.exists())
        self.assertEqual(inventory(other), kept)
        self.assertEqual(self.control.read_bytes(), b"preserve")

    def test_never_adopt_existing_directory_or_allow_unexpected_siblings(self):
        old = self.tmp / "demo/data"
        old.mkdir(parents=True)
        (old / "keep.txt").write_bytes(b"old")
        self.cli("new", FIRST, reject=True)
        self.cli("preview", FIRST, "--json", reject=True)
        run = self.new(SECOND)
        self.cli("new", SECOND, reject=True)
        (run / "unknown.txt").write_bytes(b"foreign")
        self.cli("preview", SECOND, "--json", reject=True)

    def test_change_after_preview_invalidates_confirmation(self):
        run = self.new()
        token = self.preview(FIRST)["token"]
        (run / "data/sample.bin").write_bytes(b"modified after preview")
        self.cli("apply", FIRST, "--confirm", token, "--json", reject=True)

    def test_preflight_all_targets_before_deleting_any(self):
        self.new()
        second = self.new(SECOND)
        token = self.preview(FIRST, SECOND)["token"]
        (second / "unexpected").write_bytes(b"foreign")
        self.cli("apply", FIRST, SECOND, "--confirm", token, "--json", reject=True)

    def test_symlink_into_another_directory_is_rejected(self):
        run = self.new()
        try:
            (run / "data/link").symlink_to(self.control)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Symlinks unavailable: {error}")
        self.cli("preview", FIRST, "--json", reject=True)

    def test_same_size_rewrite_and_relocated_marker_are_refused(self):
        run = self.new()
        entry = run / "data/sample.bin"
        old = entry.stat()
        token = self.preview(FIRST)["token"]
        entry.write_bytes(b"abcd")
        os.utime(entry, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.cli("apply", FIRST, "--confirm", token, reject=True)
        run.rename(run.with_name("demo2"))
        self.cli("preview", SECOND, reject=True)

    def test_protected_scope_usage_and_keep_marker(self):
        run = self.new()
        for path in ("evidence/M0A/debug.txt", "release/symbols.pdb"):
            dest = self.root / "out" / path
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"keep")
        report = json.loads(self.cli("status", "--json"))
        protected = [t for t in report["targets"] if t["state"] == "protected"]
        self.assertEqual(sum(t["bytes"] for t in protected), 8)
        (run / "data/.finalmaybe-keep").touch()
        self.cli("preview", FIRST, reject=True)

    def test_existing_lock_and_duplicate_selection(self):
        self.new()
        token = self.preview(FIRST)["token"]
        (self.tmp / ".finalmaybe-cleaning").mkdir()
        self.cli("apply", FIRST, "--confirm", token, reject=True)
        self.cli("preview", FIRST, FIRST, reject=True)
        for name in ("tmp:M0A/CON", "tmp:M0A/drive:x", "tmp:M0A/demo.", "tmp:M0A/.."):
            self.cli("new", name, reject=True)

    def test_symlinked_parent_cannot_redirect_new(self):
        (self.root / "out").mkdir()
        try:
            (self.root / "out/tmp").symlink_to(self.area, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Directory links unavailable: {error}")
        self.cli("new", FIRST, reject=True)
        self.assertFalse((self.area / "M0A").exists())

    @unittest.skipUnless(shutil.which("git"), "Git executable unavailable")
    def test_git_tracked_sample_blocks_preview(self):
        run = self.new()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for args in (["init", "--quiet"], ["add", "-f", "out/tmp/M0A/demo/data/sample.bin"]):
            subprocess.run(["git", *args], cwd=self.root, env=env, check=True)
        self.cli("preview", FIRST, reject=True)
        self.assertEqual((run / "data/sample.bin").read_bytes(), bytes([0, 255, 13, 10]))

    def test_mid_operation_failure_reports_progress_and_stops(self):
        run = self.new()
        (run / "data/a.txt").write_bytes(b"keep")
        with patch.object(sys, "path", [str(REPO / "tools"), *sys.path]):
            import cleanup
        fs = cleanup.Workspace(self.root)
        plan = cleanup.execute(SimpleNamespace(action="preview", targets=[FIRST]), fs)
        remove = cleanup.Workspace.remove

        def fail_one(workspace, path, expected, identities):
            if path.name == "a.txt":
                raise PermissionError("synthetic busy file")
            return remove(workspace, path, expected, identities)

        with patch.object(cleanup.Workspace, "remove", fail_one):
            result = cleanup.execute(SimpleNamespace(action="apply", targets=[FIRST],
                                                     confirm=plan["token"]), fs)
        self.assertIn("error", result)
        self.assertEqual(result["deleted_files"], 1)
        self.assertEqual(result["deleted_bytes"], 4)
        self.assertIn("a.txt", result["pending"])
        self.assertEqual((run / "data/a.txt").read_bytes(), b"keep")
        self.assertTrue((run / cleanup.MARKER).exists())
        self.assertFalse((self.tmp / ".finalmaybe-cleaning").exists())

    def test_hard_link_is_rejected(self):
        run = self.new()
        try:
            os.link(self.control, run / "data/hardlink")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Hard links unavailable: {error}")
        self.cli("preview", FIRST, "--json", reject=True)


if __name__ == "__main__":
    unittest.main()
