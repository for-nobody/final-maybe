"""One Windows command for two native, isolated M0 builds. No repository sync."""
import concurrent.futures
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
SOURCES = ("main.cpp", "CMakeLists.txt", "CMakePresets.json")
OPTS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
        "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
        "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
        "-o", "ClearAllForwardings=yes", "-o", "ControlMaster=no", "-o", "ControlPath=none")
# Only relay expected evidence. Raw SSH diagnostics and build output can include private paths.
EVIDENCE = re.compile(
    rb"(?:main\.cpp|CMakeLists\.txt|CMakePresets\.json): OK|"
    rb"Linux x86_64|\d+% tests passed, \d+ tests failed out of \d+|"
    rb"(?:Linux|Windows) -> (?:Linux|Windows) verified \d+ bytes"
)


class ProbeError(RuntimeError):
    def __init__(self, message, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


def local_identity(path):
    try:
        info = path.lstat()
    except OSError as error:
        raise ProbeError(f"Windows temp root OS error {error.errno}", uncertain=True) from None
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not info.st_dev or not info.st_ino):
        raise ProbeError("Windows temp root identity unconfirmed", uncertain=True)
    return info.st_dev, info.st_ino


def run(stage, args, cwd=None, marker=None):
    child = None
    try:
        child = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        output, _ = child.communicate(timeout=240)
        code = child.returncode
    except (KeyboardInterrupt, subprocess.SubprocessError, OSError) as error:
        if isinstance(error, subprocess.TimeoutExpired):
            reason = "timed out"
        elif isinstance(error, KeyboardInterrupt):
            reason = "interrupted"
        elif isinstance(error, OSError):
            reason = f"OS error {error.errno}"
        else:
            reason = "command state unknown"
        if child is not None:
            # Descendants may retain the output pipe. Never drain it a second time or
            # rely on Popen.__exit__ to wait. Only stop the direct local child.
            try:
                child.kill()
                child.wait(timeout=5)
            except (KeyboardInterrupt, subprocess.SubprocessError, OSError):
                reason += ", direct child exit unconfirmed"
        raise ProbeError(f"{stage} {reason}", uncertain=True) from None

    if marker:
        # Require a matching completion marker. Signals (128+) can leave writers behind.
        trailer = f"\n{marker}:{code}\n".encode("ascii")
        if not 0 <= code < 128 or not output.endswith(trailer):
            raise ProbeError(f"{stage} SSH completion unknown (exit {code})", uncertain=True)
        output = output[:-len(trailer)]
        if code == 125:  # Reserved by the identity check below.
            raise ProbeError(f"{stage} guest identity unconfirmed (exit 125)", uncertain=True)
    for line in output.splitlines():
        if EVIDENCE.fullmatch(line):
            print(line.decode("ascii"), flush=True)
    if code:
        # SCP has no independent acknowledgement on failure, including a generic exit 1.
        raise ProbeError(f"{stage} exit {code}", uncertain=args[0] == "scp" or not 0 < code < 128)
    print(f"{stage} exit 0", flush=True)
    return output


def parallel(first, second):
    failures = []
    lock = threading.Lock()

    def record(error):
        with lock:
            failures.append(error)

    def worker(action):
        # Capture before the future completes. Polling finished futures can reorder failures.
        try:
            action()
        except ProbeError as error:
            record(error)
        except (KeyboardInterrupt, OSError) as error:
            record(ProbeError(f"Worker interrupted ({type(error).__name__})", uncertain=True))

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    try:
        tasks = [pool.submit(worker, fn) for fn in (first, second)]
        for task in tasks:
            task.result()
    except KeyboardInterrupt:
        record(ProbeError("Parallel wait interrupted", uncertain=True))
    finally:
        try:
            pool.shutdown()
        except KeyboardInterrupt:
            record(ProbeError("Worker shutdown interrupted", uncertain=True))
    if failures:
        raise ProbeError("; ".join(map(str, failures)), any(e.uncertain for e in failures))


def pair(target):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}", target):
        raise ValueError("Use a trusted OpenSSH host alias")

    run_id = secrets.token_hex(6)
    remote = f"./.finalmaybe-m0.{run_id}"
    prefix = f"FinalMaybe-M0-{run_id}-"
    print("Probe run", run_id, flush=True)

    def ssh(stage, command):
        marker = "M0-" + run_id
        wrapped = f"( {command} ); rc=$?; printf '\\n{marker}:%s\\n' \"$rc\"; exit \"$rc\""
        return run(stage, ["ssh", "-T", *OPTS, target, wrapped], marker=marker)

    def check_local():
        if local_identity(win) != original:
            raise ProbeError("Windows temp root changed", uncertain=True)

    def scp(stage, *files):
        check_local()
        run(stage, ["scp", "-q", *OPTS, *files], cwd=win)

    win = Path(tempfile.mkdtemp(prefix=prefix))
    errors = []
    advice = ""
    guard = None
    try:
        original = local_identity(win)
        for source in (*SOURCES, "check-windows.cmd"):
            shutil.copyfile(HERE / source, win / source)
        fingerprint = hashlib.sha256()
        for source in SOURCES:
            data = (win / source).read_bytes()
            fingerprint.update(len(data).to_bytes(8, "big") + data)
        print("M0 shared source SHA256:", fingerprint.hexdigest(), flush=True)

        # Choose the name locally, require exclusive creation, pin the guest device/inode.
        owned = (f'test -d {remote} && test ! -L {remote} && '
                 f'test "$(stat -c %u:%a -- {remote})" = "$(id -u):700"')
        reply = ssh("Guest create", f"mkdir -m 700 -- {remote} && {owned} && "
                    f"stat -c '%n %d:%i' -- {remote}")
        identity = re.fullmatch(re.escape(remote.encode()) + rb" ([1-9][0-9]{0,19}:[1-9][0-9]{0,19})\n", reply)
        if not identity:
            raise ProbeError("Unexpected guest directory response", uncertain=True)
        device_inode = identity[1].decode("ascii")
        guard = f'{owned} && test "$(stat -c %d:%i -- {remote})" = "{device_inode}" || exit 125'
        print("Ephemeral guest directory:", remote, flush=True)

        scp("Upload sources", *SOURCES, f"{target}:{remote}/")
        check = " && ".join(
            "echo '" + hashlib.sha256((win / src).read_bytes()).hexdigest()
            + "  " + src + "' | LC_ALL=C sha256sum -c -" for src in SOURCES)
        ssh("Check sources", f"{guard}; cd {remote} && {check}")
        check_local()
        parallel(lambda: run("Windows build", ["cmd.exe", "/d", "/c", "check-windows.cmd"], win),
                 lambda: ssh("Linux build", f"{guard}; cd {remote} && uname -sm && "
                             "cmake --workflow --preset linux-gcc"))
        guest_out = f"{remote}/out/linux-gcc"
        win_out = win / "out" / "win-msvc"
        scp("Download Linux sample", f"{target}:{guest_out}/local.bin", "linux.bin")
        scp("Upload Windows sample", "out/win-msvc/local.bin", f"{target}:{guest_out}/windows.bin")
        check_local()
        parallel(lambda: run("Windows verify", [str(win_out / "fm_envcheck.exe"),
                                               "verify", "linux.bin", "Linux"], win),
                 lambda: ssh("Linux verify", f"{guard}; cd {guest_out} && "
                             "./fm_envcheck verify windows.bin Windows"))
    except ProbeError as error:
        errors.append(error)
    except (OSError, KeyboardInterrupt) as error:
        errors.append(ProbeError(f"Probe interrupted ({type(error).__name__})", uncertain=True))

    # Do not retry or remove anything while a writer may still be running.
    if errors and errors[0].uncertain:
        advice = (f"Cleanup skipped. Inspect guest HOME {remote} and local temp prefix {prefix}. "
                  "Confirm process exit and ownership before cleanup or retry.")
    else:
        if guard:
            try:
                ssh("Guest cleanup", f"{guard}; rm -rf --one-file-system -- {remote}")
            except (ProbeError, KeyboardInterrupt, OSError) as error:
                errors.append(error if isinstance(error, ProbeError)
                              else ProbeError("Guest cleanup interrupted", uncertain=True))
                advice = f"Guest cleanup unconfirmed. Inspect guest HOME {remote} and processes."
        else:
            advice = f"Guest creation unconfirmed. Inspect guest HOME {remote} before retry."
        try:
            check_local()
            shutil.rmtree(win)
            print("Windows cleanup complete", flush=True)
        except ProbeError as error:
            errors.append(ProbeError(f"Windows cleanup skipped ({error}), inspect temp prefix {prefix}",
                                     uncertain=True))
        except KeyboardInterrupt:
            errors.append(ProbeError(f"Windows cleanup interrupted, inspect temp prefix {prefix}",
                                     uncertain=True))
        except OSError as error:
            errors.append(ProbeError(f"Windows cleanup OS error {error.errno}, "
                                     f"inspect temp prefix {prefix}"))
    if errors:
        details = "; ".join(map(str, errors))
        raise ProbeError(f"run {run_id}: {details}. {advice}".rstrip(),
                         uncertain=any(error.uncertain for error in errors))
    print("PASS: both native builds, CTest, and both synthetic payload directions.")


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        print("Usage: check_pair.py <trusted-SSH-host-alias>")
        return 0
    if len(argv) != 1 or os.name != "nt":
        print("Run on Windows with one trusted OpenSSH host alias.", file=sys.stderr)
        return 2
    try:
        pair(argv[0])
    except (ValueError, ProbeError) as error:
        print(f"FAIL (not a two-host pass): {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"FAIL: local setup OS error {error.errno}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
