"""Source path preflight and Git index checks on synthetic inputs (Python 3.9+)."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
SCRIPT = "tools/check_workspace.py"
SPEC = importlib.util.spec_from_file_location("workspace", REPO / SCRIPT)
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)
needs_git = unittest.skipUnless(shutil.which("git"), "Git executable unavailable")
needs_linux_git = unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("git"),
                                      "Requires Linux and Git for non-portable index entries")


class SourcePaths(unittest.TestCase):
    def test_valid_names_and_shared_directories(self):
        names = ("中文 目录/样例 📦.cpp", "中文 目录/Read Me.md", "src/MiXeD.cpp",
                 "lib/mixed.cpp", "CONSOLE", "COM10", "LPT0.txt", "NUL_.h", ".env.example")
        self.assertEqual(list(checks.check_paths(iter(names))), [])

    def test_relative_paths_and_every_component(self):
        for name in ("", "/root", "C:/root", "a//b", "./a", "b/../c", "a/", "a/./c"):
            with self.subTest(path=name):
                self.assertTrue(list(checks.check_paths([name])))
        invalid = ("CON.txt", "pRn", "AUX.tar.gz", "nul", "Com1.dat", "LPT1", "lpt9",
                   "COM¹.txt", "LPT²", "NUL .txt", "CONIN$", "conout$.txt", ".Git",
                   "tail.", "tail ", *("a" + c + "b" for c in '<>:"\\|?*'))
        for part in invalid:
            for name in (f"src/{part}", f"src/{part}/ok.cpp"):
                with self.subTest(path=name):
                    self.assertTrue(list(checks.check_paths([name])))

    def test_control_characters_do_not_reach_diagnostics(self):
        for code in (*range(32), *range(127, 160)):
            with self.subTest(code=code):
                errors = "".join(checks.check_paths([f"src/first{chr(code)}last.cpp"]))
                self.assertIn("first", errors)
                self.assertIn("last.cpp", errors)
                self.assertNotIn(chr(code), errors)

    def test_collisions_in_either_order(self):
        pairs = (("Sample.cpp", "sample.cpp"), ("Src/a", "src/b"), ("Data", "data/x"),
                 ("same", "same/file"), ("dir/Sub/x", "dir/sub/y"), ("dup", "dup"),
                 ("Straße", "STRASSE"), ("É/a", "e\u0301/b"))
        for pair in pairs:
            for names in (pair, pair[::-1]):
                with self.subTest(paths=names):
                    self.assertTrue(list(checks.check_paths(names)))


class WorkspaceInputs(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="fm-paths-")
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve() / "source"
        self.write(SCRIPT, (REPO / SCRIPT).read_bytes())
        # A Git hook can supply its own index and repository. Never inherit them.
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        config = self.root.parent / ".gitconfig"
        config.write_bytes(b"[core]\nexcludesFile = global-ignore\n")
        env.update(HOME=str(config.parent), XDG_CONFIG_HOME=str(config.parent),
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(config))
        isolated = patch.dict(os.environ, env, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)

    def write(self, name, data=b""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def archive(self):
        for name in checks.REQUIRED:
            if name != SCRIPT:
                self.write(name, b"entry\n")
        for name in (*checks.ORIGINALS, "LICENSE", ".gitignore"):
            self.write(name, (REPO / name).read_bytes())

    def cli(self, *args, data=b"", success=True):
        result = subprocess.run([sys.executable, "-B", SCRIPT, *args], cwd=self.root,
                                input=data, capture_output=True)
        output = result.stdout + result.stderr
        self.assertNotIn(b"Traceback", output)
        if success:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(b"FAIL", output)
            self.assertNotIn(b"PASS", output)
        return output

    def test_paths0_is_a_standalone_binary_preflight(self):
        data = "中文 目录/📦.cpp\0src/ok.cpp\0".encode("utf-8")
        output = self.cli("--paths0", data=data).lower()
        self.assertIn(b"path preflight", output)
        self.assertNotIn(b"workspace rules", output)
        for data in (b"", b"\0", b"a\0\0b\0", b"a\0b", b"a\0\xff\0", b"Src/a\0src/b\0",
                     b"Data\0data/x\0", b"CON.txt\0", b"broken\nname\0"):
            with self.subTest(data=data):
                output = self.cli("--paths0", data=data, success=False)
                self.assertNotIn(b"broken\nname", output)

    def test_archive_skips_only_the_index(self):
        self.archive()
        output = self.cli()
        self.assertIn(b"SKIP", output)
        self.assertIn(b"git index", output.lower())
        self.assertNotIn(b"workspace rules", output.lower())
        self.write("LICENSE", b"invalid license")
        self.assertIn(b"LICENSE", self.cli(success=False))

    def test_checkout_without_git_executable_fails(self):
        self.archive()
        (self.root / ".git").mkdir()
        with patch.dict(os.environ, PATH=""):
            self.assertIn(b"git", self.cli(success=False).lower())

    def git(self, *args, data=b""):
        return subprocess.check_output(["git", *args], cwd=self.root, input=data,
                                       stderr=subprocess.PIPE)

    def add(self, *names):
        for name in names:
            self.write(name)
        self.git("add", "-f", "--", *names)

    @needs_git
    def test_project_ignores_and_forced_files(self):
        self.archive()
        self.git("init", "--quiet")
        self.write("global-ignore", b"valid.cpp\n")
        self.write("src/.gitignore", b"*.local-test\n")
        self.add(".env.example", "src/valid.cpp")
        self.assertIn(b"src/valid.cpp\0", self.git("ls-files", "-ci", "-z", "--exclude-standard"))
        self.assertEqual(list(checks.check_tracked(self.root)), [])
        self.assertNotIn(b"SKIP", self.cli())
        for name in (".env.test", "build-gcc/generated.txt", "store.sqlite", "store.sqlite-wal",
                     "FinalMaybe-M0B-fixture.zip", "out/build/sentinel.bin", "src/a.local-test"):
            with self.subTest(path=name):
                self.add(name)
                errors = list(checks.check_tracked(self.root))
                self.assertTrue(any(name in error for error in errors), errors)
        index = self.root / ".git/index"
        before = index.read_bytes()
        self.assertIn(b".env.test", self.cli(success=False))
        self.assertEqual(index.read_bytes(), before)

    @needs_git
    def test_existing_bans_without_ignore_file(self):
        self.git("init", "--quiet")
        names = ("out/build/sentinel.bin", "build/x", "tools/envcheck/out/y", ".local/z",
                 ".codex/x", ".venv/y", "d/CMakeCache.txt", "d/CMakeUserPresets.json", "d/.env")
        self.add(*names)
        errors = "".join(checks.check_tracked(self.root))
        for name in names:
            self.assertIn(name, errors)

    @needs_git
    def test_git_command_failure_is_fatal(self):
        self.archive()
        self.git("init", "--quiet")
        self.write(".git/index", b"truncated")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("ls-files", "-z")
        self.assertIn(b"git", self.cli(success=False).lower())

    @needs_git
    def test_empty_and_single_stage_unmerged_index(self):
        self.archive()
        self.git("init", "--quiet")
        self.assertIn(b"index", self.cli(success=False).lower())
        # A single conflict stage produces no duplicate path in ordinary ls-files.
        blob = self.git("hash-object", "-w", "--stdin").strip()
        entry = b"100644 " + blob + b" 2\tconflict.cpp"
        self.git("update-index", "--index-info", data=entry + b"\n")
        self.assertEqual(self.git("ls-files", "--unmerged", "-z"), entry + b"\0")
        self.assertIn(b"conflict.cpp", self.cli(success=False))

    @needs_linux_git
    def test_linux_index_conflicts(self):
        self.git("init", "--quiet")
        self.add("Sample.cpp", "sample.cpp", "Src/a", "src/b", "Data", "data/x",
                 "CON.txt", "LPT1", "tail.", "tail ", "bad:name", "line\nbreak\t\x1b.cpp")
        errors = "".join(checks.check_tracked(self.root))
        for name in ("Sample.cpp", "sample.cpp", "Src", "src", "Data", "data",
                     "CON.txt", "LPT1", "tail.", "tail ", "bad:name", "line", "break"):
            self.assertIn(name, errors)
        for control in "\n\t\x1b":
            self.assertNotIn(control, errors)

    @needs_linux_git
    def test_linux_index_invalid_utf8(self):
        self.archive()
        self.git("init", "--quiet")
        self.add(os.fsdecode(b"invalid-\xff"))
        self.assertEqual(self.git("ls-files", "-z"), b"invalid-\xff\0")
        self.assertIn(b"utf", self.cli(success=False).lower())


if __name__ == "__main__":
    unittest.main()
