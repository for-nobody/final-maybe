"""Inspect FinalMaybe outputs, or remove only an explicitly reviewed selection."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from typing import NamedTuple

# status and preview must not leave Python bytecode in the source tree.
if __name__ == "__main__":
    sys.dont_write_bytecode = True
from _cleanup_build import validate_build
from _cleanup_fs import Workspace

ROOT = Path(os.path.abspath(__file__)).parents[1].resolve()
AREAS = {
    "build": "out/build",
    "envcheck": "tools/envcheck/out",
    "tmp": "out/tmp",
    "evidence": "out/evidence",
    "release": "out/release",
}
MARKER = ".finalmaybe-tmp.json"
ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError)


def parse_target(label):
    match = re.fullmatch(r"(build|envcheck):([a-z0-9]+(?:-[a-z0-9]+)*)", label)
    if match:
        kind, name = match.groups()
    else:
        match = re.fullmatch(r"tmp:(M[0-9][A-Z0-9]{0,30})/([A-Za-z0-9][A-Za-z0-9_-]{0,63})", label)
        if not match:
            raise ValueError(f"无效目标 {label!r}。请用 build:预设、envcheck:预设 或 tmp:M0A/运行名")
        kind, name = "tmp", "/".join(match.groups())
    if re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", name.split("/")[-1], re.I):
        raise ValueError("拒绝保留设备名")
    return kind, name


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def owner(fs, label, directory):
    return {"format": "FinalMaybe tmp 1", "target": label,
            "workspace": digest([str(fs.root), fs.root_id[:2]]),
            "directory": list(fs.stat(directory)[:2]),
            "data": list(fs.stat(directory / "data")[:2])}


def new_run(fs, label):
    kind, name = parse_target(label)
    if kind != "tmp":
        raise ValueError("new 只创建临时测试目录")
    directory = fs.root / AREAS[kind] / name
    fs.chain(directory.parent, create=True)
    directory.mkdir(mode=0o700)  # Never adopt a pre-existing directory.
    fs.chain(directory)
    data = directory / "data"
    data.mkdir(mode=0o700)
    fs.chain(data)
    record = dict(owner(fs, label, directory), nonce=secrets.token_hex(16))
    with (directory / MARKER).open("x", encoding="ascii") as f:
        json.dump(record, f, sort_keys=True)
    return {"action": "new", "target": label, "path": data.relative_to(fs.root).as_posix()}


def validate_tmp(fs, label, directory, files, dirs):
    marker = directory / MARKER
    if MARKER not in files or "data" not in dirs or fs.stat(marker).size > 4096:
        raise ValueError("缺失或无效的临时运行标记。禁止接管旧目录")
    for path in sorted((files - {MARKER}) | dirs):
        parts = path.split("/")
        if parts[0] != "data" or any(p.casefold() in {".git", MARKER, ".finalmaybe-keep"}
                                     for p in parts):
            raise ValueError(f"临时目录含未登记项或保护标记 {path!r}")
    record = json.loads(marker.read_bytes())
    nonce = record.pop("nonce", None) if isinstance(record, dict) else None
    if (not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce)
            or record != owner(fs, label, directory)):
        raise ValueError("归属标记与工作区、运行编号或目录身份不符")


def git_files(root):
    # An unpacked source archive also works. In a checkout, fail closed on Git errors.
    # A parent may contain an empty .git/ placeholder (e.g. an unpacked sandbox).
    if not os.path.lexists(root / ".git") and not any(
            (p / ".git").is_file() or os.path.lexists(p / ".git/HEAD") for p in root.parents):
        return set()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cmd = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "ls-files",
           "--cached", "-z", "--", ":(icase)out", ":(icase)tools/envcheck/out"]
    try:
        result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("无法核对 Git 索引。请检查 Git 命令和本机仓库状态") from exc
    return {os.fsdecode(name).casefold() for name in result.stdout.split(b"\0") if name}


class Selection(NamedTuple):
    label: str
    path: Path
    items: dict
    identities: dict

    def summary(self, root, details=False):
        files = [s for s in self.items.values() if not s.is_dir]
        row = {"target": self.label, "path": self.path.relative_to(root).as_posix(),
               "files": len(files), "bytes": sum(s.size for s in files)}
        if details:
            row["entries"] = [p.relative_to(self.path).as_posix() + ("/" if s.is_dir else "")
                              for p, s in self.items.items() if p != self.path]
        return row


def examine(fs, label, tracked):
    kind, name = parse_target(label)
    directory = fs.root / AREAS[kind] / name
    fs.chain(directory)
    items, identifiers = fs.scan(directory)
    if Path.cwd().resolve().is_relative_to(directory):
        raise ValueError("请先退出要清理的目录")
    prefix = directory.relative_to(fs.root).as_posix().casefold()
    if any(p == prefix or p.startswith(prefix + "/") or prefix.startswith(p + "/") for p in tracked):
        raise ValueError(f"{label} 含 Git 已跟踪文件")
    files, dirs = set(), set()
    for p, item in items.items():
        if p != directory:
            (dirs if item.is_dir else files).add(p.relative_to(directory).as_posix())
    if kind == "tmp":
        validate_tmp(fs, label, directory, files, dirs)
    else:
        validate_build(fs.root, kind, name, directory, files, dirs)
    return Selection(label, directory, items, identifiers)


def plan(fs, labels):
    if not labels or len(set(s.casefold() for s in labels)) != len(labels):
        raise ValueError("请提供一组不重复的明确目标")
    tracked = git_files(fs.root)
    selected = [examine(fs, s, tracked) for s in sorted(labels)]
    records = [(s.label, [(p.relative_to(fs.root).as_posix(), stamp)
                          for p, stamp in s.items.items()]) for s in selected]
    token = digest(["FinalMaybe cleanup v1", str(fs.root), fs.root_id, records])[:16]
    return selected, token


def confirmation(fs, selected, prefix):
    contents = [fs.content_id(p, item, s.identities)
                for s in selected for p, item in s.items.items() if not item.is_dir]
    # Also notice new names after streaming a large file.
    for s in selected:
        if fs.scan(s.path) != (s.items, s.identities):
            raise ValueError(f"{s.label} 在核验期间变化，请重新预览")
    return prefix + digest([prefix, contents])[:16]


def totals(action, rows):
    return {"action": action, "files": sum(row["files"] for row in rows),
            "bytes": sum(row["bytes"] for row in rows), "targets": rows}


def status(fs):
    """Account for all managed areas, including non-removable evidence and releases."""
    rows = []

    def collect(kind, path, depth):
        try:
            inspect_area(kind, path, depth)
        except ERRORS as error:
            rows.append({"target": kind, "path": path.relative_to(fs.root).as_posix(),
                         "files": 0, "bytes": 0, "state": "incomplete", "warning": str(error)})

    def inspect_area(kind, path, depth):
        try:
            if depth:
                fs.chain(path)
                children = sorted(os.listdir(path))
                if children:
                    for name in children:
                        collect(kind, path / name, depth - 1)
                    return
            items, identities = fs.scan(path)
        except FileNotFoundError:
            if path == fs.root / AREAS[kind] and not os.path.lexists(path):
                items, identities = {}, {}
            else:
                raise
        label = kind
        if path != fs.root / AREAS[kind]:
            label += ":" + path.relative_to(fs.root / AREAS[kind]).as_posix()
        row = Selection(label, path, items, identities).summary(fs.root)
        row["state"] = "protected" if kind in ("evidence", "release") else "inventory"
        rows.append(row)

    for kind, area in AREAS.items():
        collect(kind, fs.root / area, {"tmp": 2, "build": 1, "envcheck": 1}.get(kind, 0))
    return totals("status", rows)


def delete(fs, selected, expected_token, report):
    # No recursive deletion. Never add new names to the set during execution.
    with ExitStack() as stack:
        locked = set()
        for s in selected:
            if s.path.parent not in locked:
                stack.enter_context(fs.lock_parent(s.path.parent, s.identities))
                locked.add(s.path.parent)
        # All targets must pass together before the first unlink.
        fs = Workspace(fs.root)
        checked, token = plan(fs, [s.label for s in selected])
        if not expected_token.startswith(token) or confirmation(fs, checked, token) != expected_token:
            raise ValueError("清单已变化，须重新预览")
        for s in checked:
            # Children before parents. Keep the ownership marker until the end.
            last = s.path / (MARKER if s.label.startswith("tmp:") else "CMakeCache.txt")
            order = [p for p in reversed(s.items) if p not in (last, s.path)]
            for p in order + [last, s.path]:
                item = s.items[p]
                report["pending"] = p.relative_to(fs.root).as_posix()
                fs.remove(p, item, s.identities)
                if item.is_dir:
                    report["deleted_dirs"] += 1
                else:
                    report["deleted_files"] += 1
                    report["deleted_bytes"] += item.size
            report["completed"].append(s.label)
            report.pop("pending", None)


def execute(args, fs):
    if args.action == "status":
        return status(fs)
    if args.action == "new":
        return new_run(fs, args.target)
    selected, token = plan(fs, args.targets)
    report = totals(args.action, [s.summary(fs.root, args.action == "preview") for s in selected])
    if args.action == "preview":
        return dict(report, token=confirmation(fs, selected, token))
    if not re.fullmatch("[0-9a-f]{32}", args.confirm) or not args.confirm.startswith(token):
        raise ValueError("确认码无效或目标已变化，请重新预览")
    report.update(deleted_files=0, deleted_bytes=0, deleted_dirs=0, completed=[])
    try:
        delete(fs, selected, args.confirm, report)
    except ERRORS as exc:
        report["error"] = str(exc)
    return report


def size(n):
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


def show(report):
    action = report["action"]
    if action == "new" and "path" in report:
        print(f"已创建临时运行。合成数据仅写入 {report['path']}/")
        return
    if action == "status":
        print("只读统计 | 文件数与逻辑大小，清理资格以 preview 为准")
    if action == "preview" and "token" in report:
        print("清理预览 | 尚未删除文件。请核对每个目标，确认没有构建或测试正在运行。")
    for row in report.get("targets", []):
        label = {"protected": "仅统计", "incomplete": "统计不完整"}.get(row.get("state"), "")
        print(f"{row['target']!r}  {row['files']} 个文件  {size(row['bytes'])}  "
              f"{row['path']!r}  {label}".rstrip())
        if "warning" in row:
            print("  " + repr(row["warning"]))
        for entry in row.get("entries", []):
            print(f"  {entry!r}")
    if "files" in report:
        print(f"合计 {report['files']} 个文件，{report['bytes']:,} 字节")
    if "token" in report:
        targets = " ".join(r["target"] for r in report["targets"])
        launcher = "py -3" if os.name == "nt" else "python3"
        print("仅在获准且核对无误后，从仓库根执行下行。删除不会进入回收站。")
        print(f"{launcher} tools/cleanup.py apply {targets} --confirm {report['token']}")
    if "deleted_files" in report:
        print(f"已删除 {report['deleted_files']} 个文件，{report['deleted_dirs']} 个目录，"
              f"逻辑大小 {report['deleted_bytes']:,} 字节")
        if "pending" in report:
            print(f"停止于 {report['pending']!r}，此前的删除不会回滚。")
    if "error" in report:
        print("停止操作 | " + repr(report["error"]), file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="FinalMaybe 构建与测试目录管理。默认只读。",
                                     allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="machine-readable result")
    sub = parser.add_subparsers(dest="action")
    for name, help_text in (
        ("status", "只读统计文件与逻辑大小（默认）"),
        ("new", "分配独占的临时运行，如 tmp:M0A/run"),
        ("preview", "查看指定目标的完整清单与确认码"),
        ("apply", "使用预览提供的确认码清理明确指定的目标"),
    ):
        child = sub.add_parser(name, help=help_text, allow_abbrev=False)
        child.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        if name == "new":
            child.add_argument("target")
        if name in ("preview", "apply"):
            child.add_argument("targets", nargs="+", help="build:PRESET, envcheck:PRESET, tmp:TASK/RUN")
        if name == "apply":
            child.add_argument("--confirm", required=True, metavar="TOKEN")
    args = parser.parse_args()
    args.action = args.action or "status"
    try:
        fs = Workspace(ROOT)
        fs.chain(ROOT / "tools")
        for filename in ("AGENTS.md", "CMakeLists.txt", "CMakePresets.json", "tools/cleanup.py"):
            if fs.stat(ROOT / filename).is_dir:
                raise ValueError(f"工作区文件异常 {filename}")
        report = execute(args, fs)
    except ERRORS as exc:
        report = {"action": args.action, "error": str(exc)}
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
    else:
        show(report)
    return int("error" in report or any("warning" in r for r in report.get("targets", [])))


if __name__ == "__main__":
    for channel in (sys.stdout, sys.stderr):
        if hasattr(channel, "reconfigure"):
            channel.reconfigure(errors="backslashreplace")
    sys.exit(main())
