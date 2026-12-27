"""Exercise M0 coordination with synthetic replies only. No external command can run."""
import contextlib
import importlib.util
import io
from pathlib import Path
import stat
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("check_pair", ROOT / "tools/envcheck/check_pair.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)

HOST = "example-ubuntu"
RUN = "1234abcd5678"
GUEST = "./.finalmaybe-m0." + RUN
IDENTITY = (GUEST + " 42:731\n").encode()
BUILD = "create sources hash win-build linux-build"
VERIFY = BUILD + " download upload win-verify linux-verify"


def root_info(device=42, inode=120, mode=stat.S_IFDIR, attrs=0):
    return SimpleNamespace(st_dev=device, st_ino=inode, st_mode=mode, st_file_attributes=attrs)


class CheckPair(unittest.TestCase):
    def fake_launch(self, args, **options):
        # Intentionally no context manager. Neither communicate nor wait accepts an
        # unbounded call, even if a descendant would keep holding the output pipe.
        child = SimpleNamespace(args=args, kill=Mock())
        if self.stop_fault == "kill":
            child.kill.side_effect = PermissionError(5, "private diagnostic")

        def communicate(*, timeout):
            result = self.fake_run(args, **options, timeout=timeout)
            child.returncode = result.returncode
            return result.stdout, None

        def wait(*, timeout):
            self.assertEqual(timeout, 5)
            if self.stop_fault == "wait":
                raise subprocess.TimeoutExpired(args, timeout)
            return 1

        child.communicate = Mock(side_effect=communicate)
        child.wait = Mock(side_effect=wait)
        self.children.append(child)
        return child

    def fake_run(self, args, *, cwd, stdin, stdout, stderr, timeout):
        self.assertEqual((stdin, stdout, stderr, timeout),
                         (subprocess.DEVNULL, subprocess.PIPE, subprocess.DEVNULL, 240))
        tool = args[0]
        if tool in ("scp", "ssh"):
            for setting in ("BatchMode=yes", "StrictHostKeyChecking=yes", "ForwardAgent=no",
                            "ForwardX11=no", "ClearAllForwardings=yes", "UpdateHostKeys=no",
                            "ControlMaster=no", "ControlPath=none"):
                self.assertEqual(args[args.index(setting) - 1], "-o")
        if tool == "ssh":
            self.assertEqual(args[1], "-T")
            self.assertEqual(args[-2], HOST)
            shell = args[-1]
            self.assertIn(f"printf '\\nM0-{RUN}:%s\\n' \"$rc\"; exit \"$rc\"", shell)
            self.assertIn(f"test ! -L {GUEST}", shell)
            self.assertIn(f'stat -c %u:%a -- {GUEST}', shell)
            self.assertIn('"$(id -u):700"', shell)
            if "mkdir" in shell:
                self.assertIn(f"mkdir -m 700 -- {GUEST} &&", shell)
                stage = "create"
            else:
                self.assertIn(f'test "$(stat -c %d:%i -- {GUEST})" = "42:731" || exit 125;', shell)
                if "sha256sum" in shell:
                    self.assertEqual(shell.count("sha256sum -c -"), 3)
                    stage = "hash"
                elif "cmake --workflow --preset linux-gcc" in shell:
                    stage = "linux-build"
                elif "./fm_envcheck verify windows.bin Windows" in shell:
                    stage = "linux-verify"
                else:
                    self.assertIn(f"; rm -rf --one-file-system -- {GUEST} );", shell)
                    stage = "cleanup"
            self.assertEqual(shell.count("rm -rf"), int(stage == "cleanup"))
        elif tool == "scp":
            self.assertEqual(cwd, self.win)
            if "main.cpp" in args:
                self.assertEqual(args[-4:], ["main.cpp", "CMakeLists.txt", "CMakePresets.json",
                                             f"{HOST}:{GUEST}/"])
                stage = "sources"
            elif args[-1] == "linux.bin":
                self.assertEqual(args[-2], f"{HOST}:{GUEST}/out/linux-gcc/local.bin")
                stage = "download"
            else:
                self.assertEqual(args[-2:], ["out/win-msvc/local.bin",
                                             f"{HOST}:{GUEST}/out/linux-gcc/windows.bin"])
                stage = "upload"
        elif tool == "cmd.exe":
            self.assertEqual(args[-1], "check-windows.cmd")
            stage = "win-build"
        else:
            self.assertEqual(Path(tool), self.win / "out/win-msvc/fm_envcheck.exe")
            self.assertEqual(args[1:], ["verify", "linux.bin", "Linux"])
            stage = "win-verify"
        self.calls.append(stage)
        fault = self.faults.get(stage, 0)
        if fault == "timeout":
            raise subprocess.TimeoutExpired(args, timeout)
        if fault == "interrupt":
            raise KeyboardInterrupt()
        if fault == "lost":
            raise ConnectionError("private diagnostic")
        code = fault if isinstance(fault, int) else 0
        data = {
            "create": self.identity,
            "linux-verify": b"Windows -> Linux verified 279 bytes\n",
            "win-verify": b"Linux -> Windows verified 277 bytes\n",
        }.get(stage, b"private diagnostic\n")
        if tool == "ssh" and fault != "no-trailer":
            data += f"\nM0-{RUN}:{code}\n".encode()
        return subprocess.CompletedProcess(args, code, data)

    def exercise(self, expected, *, argv=None, identity=IDENTITY, local_error=None,
                 root_stats=None, stop_fault=None, **faults):
        self.children, self.stop_fault = [], stop_fault
        self.calls, self.faults, self.identity = [], faults, identity
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory(prefix="fm-mock-pair-") as folder:
            self.win = Path(folder)
            with contextlib.ExitStack() as stack:
                stack.enter_context(contextlib.redirect_stdout(out))
                stack.enter_context(contextlib.redirect_stderr(err))
                stack.enter_context(patch.object(probe, "os", SimpleNamespace(name="nt")))
                stack.enter_context(patch.object(probe.secrets, "token_hex", return_value=RUN))
                stack.enter_context(patch.object(probe.subprocess, "run", side_effect=AssertionError))
                stack.enter_context(patch.object(probe.subprocess, "Popen", side_effect=self.fake_launch))
                stack.enter_context(patch.object(probe.tempfile, "mkdtemp", return_value=folder))
                if root_stats is not None:
                    stack.enter_context(patch.object(probe.Path, "lstat", side_effect=root_stats))
                remove = stack.enter_context(patch.object(probe.shutil, "rmtree"))
                if local_error:
                    remove.side_effect = local_error
                status = probe.main([HOST] if argv is None else argv)
            if remove.called:
                remove.assert_called_once_with(self.win)
            self.local_cleanup = remove.called
        self.output = out.getvalue() + err.getvalue()
        self.assertNotIn("private diagnostic", self.output)
        self.assertNotIn(HOST, self.output)
        self.assertNotIn(folder, self.output)
        self.assertEqual(status == 0, "PASS:" in self.output)
        # Both native tasks are parallel. Only their order within a pair may vary.
        self.assertCountEqual(self.calls, expected.split())
        ranks = [VERIFY.split().index(stage.replace("linux-", "win-"))
                 if stage != "cleanup" else 99 for stage in self.calls]
        self.assertEqual(ranks, sorted(ranks))
        if status and self.calls:
            self.assertIn(RUN, self.output)
            self.assertIn("FAIL", self.output)
        return status

    def test_pass(self):
        self.assertEqual(self.exercise(VERIFY + " cleanup"), 0)
        self.assertTrue(self.local_cleanup)
        for message in ("Linux -> Windows verified 277 bytes", "Windows -> Linux verified 279 bytes",
                        "Guest cleanup exit 0", "Windows cleanup complete"):
            self.assertIn(message, self.output)

    def test_alias_required_before_connecting(self):
        for argv in ([], [""], ["bad alias"], ["-oTest"], ["user@example"], ["a:b"],
                     ["host\n"], ["host;echo"], [HOST, "extra"]):
            with self.subTest(argv=argv):
                self.assertNotEqual(self.exercise("", argv=argv), 0)
                self.assertFalse(self.local_cleanup)

    def test_untrusted_directory_output_never_used(self):
        for reply in (b"", b"./.finalmaybe-m0.000000000000 42:731\n",
                      IDENTITY + b"extra\n", b"../private diagnostic\n",
                      IDENTITY.replace(b"42:731", b"1:2; command"), b"\xff",
                      IDENTITY.replace(b"42:731", b"0:0")):
            with self.subTest(reply=reply):
                self.assertEqual(self.exercise("create", identity=reply), 1)
                self.assertIn("Unexpected guest directory", self.output)
                self.assertFalse(self.local_cleanup)

    def test_creation_collision_and_changed_directory(self):
        self.assertEqual(self.exercise("create", create=1), 1)
        self.assertIn("Guest creation unconfirmed", self.output)
        self.assertEqual(self.exercise("create sources hash", hash=125), 1)
        self.assertIn("identity unconfirmed", self.output)
        self.assertFalse(self.local_cleanup)

    def test_local_root_must_be_a_real_identifiable_directory(self):
        for info in (root_info(mode=stat.S_IFLNK), root_info(mode=stat.S_IFREG),
                     root_info(attrs=stat.FILE_ATTRIBUTE_REPARSE_POINT),
                     root_info(device=0), root_info(inode=0)):
            with self.subTest(stat=info):
                self.assertEqual(self.exercise("", root_stats=[info]), 1)
                self.assertIn("Windows temp root identity unconfirmed", self.output)
                self.assertFalse(self.local_cleanup)

    def test_replaced_or_unreadable_local_root_is_never_removed(self):
        for info in (root_info(device=43), root_info(inode=121), root_info(mode=stat.S_IFLNK),
                     root_info(attrs=stat.FILE_ATTRIBUTE_REPARSE_POINT),
                     OSError(5, "private diagnostic")):
            with self.subTest(stat=info):
                self.assertEqual(self.exercise(VERIFY + " cleanup", root_stats=[root_info()] * 6 + [info]), 1)
                self.assertIn("Windows cleanup skipped", self.output)
                self.assertIn("inspect temp prefix", self.output)
                self.assertFalse(self.local_cleanup)

    def test_local_root_checked_before_transfer_build_and_verify(self):
        for count, steps in enumerate(("create", "create sources hash", BUILD, BUILD + " download",
                                       BUILD + " download upload"), start=1):
            with self.subTest(steps=steps):
                stats = [root_info()] * count + [root_info(inode=121)]
                self.assertEqual(self.exercise(steps, root_stats=stats), 1)
                self.assertIn("Windows temp root changed", self.output)
                self.assertIn("Cleanup skipped", self.output)
                self.assertFalse(self.local_cleanup)

    def test_transfer_failures_preserve_and_do_not_retry(self):
        for stage, expected in (("sources", "create sources"), ("download", BUILD + " download"),
                                ("upload", BUILD + " download upload")):
            with self.subTest(stage=stage):
                self.assertEqual(self.exercise(expected, **{stage: 1}), 1)
                self.assertIn("exit 1", self.output)
                self.assertIn("Cleanup skipped", self.output)
                self.assertFalse(self.local_cleanup)

    def test_remote_timeout_or_disconnect(self):
        for fault in ("timeout", 255, "lost", "no-trailer"):
            with self.subTest(fault=fault):
                self.assertEqual(self.exercise(BUILD, **{"linux-build": fault}), 1)
                self.assertIn("Linux build", self.output)
                self.assertLess(self.output.index("Linux build"), self.output.index("Cleanup skipped"))
                self.assertIn("Confirm process exit and ownership", self.output)
                self.assertIn(GUEST, self.output)
                self.assertFalse(self.local_cleanup)

    def test_windows_timeout_does_not_wait_for_inherited_pipe(self):
        for stop_fault in (None, "wait", "kill"):
            with self.subTest(stop_fault=stop_fault):
                self.assertEqual(self.exercise(BUILD, stop_fault=stop_fault,
                                               **{"win-build": "timeout"}), 1)
                for child in self.children:
                    child.communicate.assert_called_once_with(timeout=240)
                    if child.args[0] == "cmd.exe":
                        child.kill.assert_called_once_with()
                        if stop_fault == "kill":
                            child.wait.assert_not_called()
                        else:
                            child.wait.assert_called_once_with(timeout=5)
                    else:
                        child.kill.assert_not_called()
                        child.wait.assert_not_called()
                self.assertIn("Windows build timed out", self.output)
                self.assertEqual("direct child exit unconfirmed" in self.output, bool(stop_fault))
                self.assertIn("Cleanup skipped", self.output)
                self.assertFalse(self.local_cleanup)

    def test_signalled_build_can_leave_descendants(self):
        for stage, code in (("linux-build", 137), ("win-build", -1)):
            with self.subTest(stage=stage):
                self.assertEqual(self.exercise(BUILD, **{stage: code}), 1)
                self.assertIn(f"exit {code}", self.output)
                self.assertIn("Cleanup skipped", self.output)
                self.assertFalse(self.local_cleanup)

    def test_parallel_failure_cannot_hide_unknown_guest_state(self):
        self.assertEqual(self.exercise(BUILD, **{"win-build": 3, "linux-build": "timeout"}), 1)
        self.assertIn("Windows build exit 3", self.output)
        self.assertIn("Linux build timed out", self.output)
        self.assertFalse(self.local_cleanup)

    def test_first_worker_error_survives_main_thread_interrupt(self):
        real_result = probe.concurrent.futures.Future.result

        def interrupted(task):
            real_result(task, timeout=5)
            raise KeyboardInterrupt()

        with patch.object(probe.concurrent.futures.Future, "result", interrupted):
            self.assertEqual(self.exercise(BUILD, **{"win-build": 9}), 1)
        self.assertIn("Windows build exit 9; Parallel wait interrupted", self.output)
        self.assertIn("Cleanup skipped", self.output)
        self.assertFalse(self.local_cleanup)

    def test_failure_order_is_capture_order_not_submission_order(self):
        pool_type = probe.concurrent.futures.ThreadPoolExecutor
        submit = pool_type.submit
        second_finished = threading.Event()
        submitted = []

        def ordered_submit(pool, fn, *args):
            def delayed_first():
                self.assertTrue(second_finished.wait(timeout=5))
                return fn(*args)

            if not submitted:
                submitted.append(True)
                return submit(pool, delayed_first)
            future = submit(pool, fn, *args)
            future.add_done_callback(lambda _: second_finished.set())
            return future

        with patch.object(pool_type, "submit", ordered_submit):
            self.assertEqual(self.exercise(BUILD + " cleanup",
                                           **{"win-build": 3, "linux-build": 8}), 1)
        self.assertIn("Linux build exit 8; Windows build exit 3", self.output)
        self.assertTrue(self.local_cleanup)

    def test_confirmed_failure_cleans_exactly_once(self):
        for stage, steps in (("hash", "create sources hash"), ("linux-build", BUILD),
                             ("win-build", BUILD), ("linux-verify", VERIFY), ("win-verify", VERIFY)):
            with self.subTest(stage=stage):
                self.assertEqual(self.exercise(steps + " cleanup", **{stage: 2}), 1)
                self.assertIn("exit 2", self.output)
                self.assertIn("Guest cleanup exit 0", self.output)
                self.assertTrue(self.local_cleanup)

    def test_cleanup_failure_prevents_success(self):
        for fault in (1, "timeout", 255):
            with self.subTest(fault=fault):
                self.assertEqual(self.exercise(VERIFY + " cleanup", cleanup=fault), 1)
                self.assertIn("Guest cleanup unconfirmed", self.output)
        self.assertEqual(self.exercise(VERIFY + " cleanup", local_error=OSError(5, "private diagnostic")), 1)
        self.assertIn("Windows cleanup OS error 5", self.output)

    def test_cleanup_interruptions_preserve_primary_failure(self):
        self.assertEqual(self.exercise(BUILD + " cleanup", **{"win-build": 9, "cleanup": "interrupt"},
                                       local_error=KeyboardInterrupt()), 1)
        self.assertIn("Windows build exit 9; Guest cleanup interrupted; Windows cleanup interrupted",
                      self.output)

    def test_cleanup_errors_follow_the_primary_failure(self):
        self.assertEqual(self.exercise(VERIFY + " cleanup", **{"linux-verify": 7, "cleanup": 1},
                                       local_error=OSError(5, "private diagnostic")), 1)
        self.assertIn("Linux verify exit 7; Guest cleanup exit 1; Windows cleanup OS error 5",
                      self.output)


if __name__ == "__main__":
    unittest.main()
