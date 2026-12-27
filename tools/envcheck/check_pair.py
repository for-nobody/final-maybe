"""One Windows command for two native, isolated M0 builds. No repository sync."""
import argparse
import concurrent.futures
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCES = ("main.cpp", "CMakeLists.txt", "CMakePresets.json")
OPTS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
        "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no",
        "-o", "ClearAllForwardings=yes")


def run(args, cwd=None, capture=False):
    result = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE if capture else None,
                            timeout=240, check=True)
    if capture:
        return result.stdout.decode("ascii").strip()


def parallel(first, second):
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(fn) for fn in (first, second)]
        for task in tasks:
            task.result()


def pair(target):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}", target):
        raise ValueError("Use a trusted OpenSSH host alias such as example-ubuntu")
    def ssh(command, capture=False):
        return run(["ssh", "-T", *OPTS, target, command], capture=capture)

    with tempfile.TemporaryDirectory(prefix="FinalMaybe-M0-") as name:
        win = Path(name)
        for source in (*SOURCES, "check-windows.cmd"):
            shutil.copyfile(HERE / source, win / source)
        fingerprint = hashlib.sha256()
        for source in SOURCES:
            data = (win / source).read_bytes()
            fingerprint.update(len(data).to_bytes(8, "big") + data)
        print("M0 shared source SHA256:", fingerprint.hexdigest(), flush=True)
        remote = ssh("mktemp -d ./.finalmaybe-m0.XXXXXXXXXXXX", True)
        if not re.fullmatch(r"\./\.finalmaybe-m0\.[A-Za-z0-9]{12}", remote):
            raise RuntimeError("Unexpected mktemp output; check SSH startup and HOME for leftovers")
        try:
            print("Ephemeral guest directory:", remote, flush=True)
            def scp(*files):
                run(["scp", "-q", *OPTS, *files], cwd=win)
            scp(*SOURCES, f"{target}:{remote}/")
            check = " && ".join(
                "echo '" + hashlib.sha256((win / src).read_bytes()).hexdigest()
                + "  " + src + "' | sha256sum -c -" for src in SOURCES)
            ssh(f"cd {remote} && {check}")
            parallel(lambda: run(["cmd.exe", "/d", "/c", "check-windows.cmd"], win),
                     lambda: ssh(f"cd {remote} && uname -sm && cmake --workflow --preset linux-gcc"))
            guest_out = f"{remote}/out/linux-gcc"
            win_out = win / "out" / "win-msvc"
            scp(f"{target}:{guest_out}/local.bin", "linux.bin")
            scp("out/win-msvc/local.bin", f"{target}:{guest_out}/windows.bin")
            parallel(lambda: run([str(win_out / "fm_envcheck.exe"), "verify", "linux.bin", "Linux"], win),
                     lambda: ssh(f"cd {guest_out} && ./fm_envcheck verify windows.bin Windows"))
        finally:
            # Only the exact disposable directory returned by mktemp and validated above.
            try:
                ssh("rm -rf -- " + remote)
            except (OSError, subprocess.SubprocessError):
                print("Guest cleanup incomplete. Inspect guest HOME at " + remote, file=sys.stderr)
                raise
    print("PASS: both native builds, CTest, and both synthetic payload directions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="trusted SSH alias for the Ubuntu development host")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Run this coordinator on Windows. On Linux use cmake --workflow --preset linux-gcc.")
    try:
        pair(args.host)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"FAIL (not a two-host pass): {error}")
