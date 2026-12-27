"""Read-only checks for a FinalMaybe checkout or unpacked source archive (Python 3.9+).

Use --paths0 before packaging on Linux and before applying a patch on Windows.
Supply the complete proposed source tree including receiver changes. Verify the
producer's exit status and manifest separately. This source path policy uses
NFC and Unicode casefold per component. Filesystems may differ. A list alone
cannot establish completeness or check .gitignore files.
"""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import unicodedata
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = {
    "docs/design/FinalMaybe_Proposal.md":
        "e64f8836647daf098387905c8ac64506972977760e6220e5bef36e46713f6896",
    "docs/design/FolderSnapshot-Design-Notes.md":
        "dc0da9c451488a01223609bfb1b2bd93144b0e1a0326978e619d0855a9581bc2",
}
# Normalized MIT terms only. The copyright holder and line wrapping may change.
MIT_TERMS = "fe2a9817987f862eaced948f0468c7f51d2fedfc48c5c505b246a49a3870e9a5"
# Markdown outside docs/ is listed explicitly, including the pull request template.
ENTRY_DOCS = (
    "README.md", "AGENTS.md", "src/AGENTS.md", "tests/AGENTS.md",
    "tools/AGENTS.md", "tools/README.md", ".github/pull_request_template.md",
)
REQUIRED = (
    *ENTRY_DOCS, "docs/README.md", "docs/AGENTS.md",
    "docs/design/CONTRACT.md", "docs/testing/ACCEPTANCE.md", "docs/tasks/README.md",
    "docs/decisions/README.md", "docs/templates/TASK.md", "docs/templates/HANDOFF.md",
    "docs/development/README.md", "docs/development/Codex-Collaboration.md",
    "docs/development/Ubuntu.md", "docs/development/FinalMaybe-Build-Artifacts.md",
    ".gitattributes", ".gitignore", ".editorconfig", "CMakeLists.txt", "CMakePresets.json",
    ".github/workflows/workspace.yml", ".github/workflows/finalmaybe-env.yml",
    "tools/check-windows.cmd", "tools/envcheck/check-windows.cmd",
    "tools/envcheck/check_pair.py", "tests/workspace/test_check_pair.py",
    "tools/check_workspace.py", "tests/workspace/test_check_workspace.py",
    "tests/workspace/test_workspace_paths.py", "tests/workspace/test_build_registry.py",
    "tools/cleanup.py", "tools/_cleanup_fs.py", "tools/_cleanup_build.py",
    "tests/workspace/test_cleanup_cli.py", "tests/workspace/test_cleanup_build.py",
)
LOCATIONS = {"草案": ".", "就绪": ".", "进行中": ".", "阻塞": ".", "待验收": ".",
             "已归档": "archive"}


def check_baseline(root):
    for name in REQUIRED:
        file = root / name
        if (not local_target_exists(root, root, name)
                or not file.is_file() or not file.read_bytes().strip()):
            yield f"{name}: missing, misnamed or empty"
    for name, expected in ORIGINALS.items():
        file = root / name
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            yield f"{name}: original missing or changed (preserve it and record revisions separately)"
    license_file = root / "LICENSE"
    content = license_file.read_text(encoding="utf-8") if license_file.is_file() else ""
    fields = re.split(r"\n\s*\n", content.strip(), maxsplit=2)
    if (len(fields) != 3 or fields[0] != "MIT License"
            or not re.fullmatch(r"Copyright \(c\) \d{4}.* \S.*", fields[1])
            or hashlib.sha256(" ".join(fields[2].split()).encode()).hexdigest() != MIT_TERMS):
        yield "LICENSE: missing MIT title, copyright notice or complete terms"


def check_tasks(folder):
    index = folder / "README.md"
    if not index.is_file():
        yield "docs/tasks/README.md: missing task index"
        return
    ids, listed = set(), set()
    for number, line in enumerate(index.read_text(encoding="utf-8").splitlines(), 1):
        row = line.strip()
        if not row.startswith("|") or re.match(r"\|\s*(编号\s*\||:?-+)", row):
            continue
        where = f"docs/tasks/README.md:{number}"
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) != 4 or not all(cells):
            yield f"{where}: expected ID, status, link and handover"
            continue
        key, state, link, _ = cells
        if not re.fullmatch(r"M[0-9]+[A-Z0-9]*", key) or key in ids:
            yield f"{where}: duplicate or invalid task ID {key}"
        ids.add(key)
        match = re.fullmatch(r"\[[^]]+\]\(([^)]+\.md)\)", link)
        if not match or state not in LOCATIONS:
            yield f"{where}: invalid task link or status"
            continue
        path = PurePosixPath(match[1])
        if str(path.parent) != LOCATIONS[state] or not path.name.startswith(key + "-"):
            yield f"{where}: task path inconsistent with ID or status ({key}, {state})"
        listed.add(str(path))
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*")
              if p.suffix.lower() == ".md" and p.is_file()}
    actual.discard("README.md")
    for name in sorted(actual - listed):
        yield f"docs/tasks/{name}: unlisted task"
    for name in sorted(listed - actual):
        yield f"docs/tasks/{name}: missing task file"
    for name in sorted(listed & actual):
        file = folder / name
        if not file.resolve().is_relative_to(folder.resolve()):
            yield f"docs/tasks/{name}: task resolves outside the task directory"
            continue
        title, _, body = file.read_text(encoding="utf-8").partition("\n")
        key = file.name.split("-", 1)[0]
        if not re.fullmatch(r"# " + re.escape(key) + r" · \S.*", title) or not body.strip():
            yield f"docs/tasks/{name}: wrong task heading or empty body"


def local_target_exists(root, base, url):
    """Check exact spelling even on case-insensitive hosts. Never follow links outside root."""
    path = PurePosixPath(unquote(url.split("#", 1)[0].split("?", 1)[0]))
    if path.is_absolute() or "\\" in str(path) or ":" in str(path):
        return False
    here = base
    for part in path.parts:
        if part == "..":
            if here == root:
                return False
            here = here.parent
        elif here.is_dir() and any(entry.name == part for entry in here.iterdir()):
            here = here / part
            if not here.resolve().is_relative_to(root):
                return False
        else:
            return False
    return here.exists()


def check_links(root):
    # Project docs use inline Markdown links. Ignore fenced samples and remote URLs.
    docs = [root / name for name in ENTRY_DOCS]
    docs.extend(sorted((root / "docs").rglob("*.md")))
    for doc in docs:
        if not doc.is_file():
            continue
        fence = None
        for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            marker = line.lstrip()[:3]
            if marker in ("```", "~~~"):
                if fence is None or fence == marker:
                    fence = marker if fence is None else None
                continue
            if fence is not None:
                continue
            for url in re.findall(r"\[[^]\n]*\]\(([^)\s]+)\)", line):
                if url.startswith(("#", "https://", "http://", "mailto:")):
                    continue
                if not local_target_exists(root, doc.parent, url):
                    yield f"{doc.relative_to(root)}:{number}: invalid local link {url}"


def component_error(part):
    if part in ("", ".", ".."):
        return "expected a relative path without empty, '.' or '..' components"
    invalid = re.search(r'[\x00-\x1f\x7f-\x9f\ud800-\udfff<>:"\\|?*]', part)
    if invalid:
        return f"forbidden source path character U+{ord(invalid[0]):04X}"
    if part.endswith((".", " ")):
        return "trailing dot or space"
    if part.casefold() == ".git":
        return "reserved Git metadata directory"
    # Win32 also recognizes a device before an extension, even after spaces.
    stem = part.partition(".")[0].rstrip(" ").upper()
    if re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", stem):
        return "reserved Windows device name"
    return None


def check_paths(paths):
    """Check project source names only. Preserve original spellings for diagnostics.

    Compare each component by NFC then Unicode casefold, independently of host
    settings. This conservative policy can merge distinct names and cannot
    model every filesystem's case tables, short aliases or path length limits.
    """
    tree = {}
    for name in paths:
        if (name.startswith(("out/", "build/", "tools/envcheck/out/", ".local/", ".codex/", ".venv/"))
                or name.rpartition("/")[2] in {"CMakeCache.txt", "CMakeUserPresets.json", ".env"}):
            yield f"{name!r}: build output or machine-local file"

        # Split literally. Path objects would silently collapse './' and '//'.
        parts = name.split("/")
        directory = tree
        for index, part in enumerate(parts):
            problem = component_error(part)
            if problem:
                yield f"{name!r}: {problem} in component {index + 1}"
                break
            key = unicodedata.normalize("NFC", part).casefold()
            is_dir = index < len(parts) - 1
            if key not in directory:
                children = {} if is_dir else None
                directory[key] = (name, part, children)
            else:
                previous, spelling, children = directory[key]
                if is_dir != (children is not None):
                    yield f"{name!r}: file/directory conflict with {previous!r}"
                    break
                if not is_dir:
                    yield f"{name!r}: duplicate or case-folded file conflict with {previous!r}"
                elif part != spelling:
                    yield f"{name!r}: directory spelling conflict with {previous!r}"
            directory = children


def parse_paths0(data, source):
    """Decode NUL-terminated records without losing invalid bytes or empty entries."""
    if not data:
        return []
    if not data.endswith(b"\0"):
        raise ValueError(f"{source}: missing final NUL")
    paths = []
    for number, raw in enumerate(data[:-1].split(b"\0"), 1):
        if not raw:
            raise ValueError(f"{source}: empty record {number}")
        try:
            paths.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            raise ValueError(f"{source}: invalid UTF-8 in record {number} {raw!r}") from None
    return paths


def git_paths(root, *options):
    # Pin this checkout even when invoked from a Git hook or a nested archive.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_LAZY_FETCH="1")
    cmd = ["git", "--git-dir=.git", "--work-tree=.", "--no-optional-locks",
           "-c", "core.fsmonitor=false", "ls-files", "-z", "--cached", *options]
    result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, timeout=20, check=True)
    if result.stderr:
        raise RuntimeError("Git ls-files reported diagnostics, index check incomplete")
    return parse_paths0(result.stdout, "Git ls-files")


def check_tracked(root, *, require_files=False):
    # -t distinguishes unmerged even if the index contains only one conflict stage.
    paths = []
    for record in git_paths(root, "-t"):
        tag, _, name = record.partition(" ")
        if not name or tag not in {"H", "S", "M"}:
            raise ValueError("Git ls-files: invalid tagged index record")
        if tag == "M":
            yield f"{name!r}: unmerged Git index entry"
        paths.append(name)
    if require_files and not paths:
        yield "Git index missing or empty"
    yield from check_paths(paths)
    # Only per-directory project rules, excluding user and .git/info/exclude rules.
    for name in git_paths(root, "--ignored", "--exclude-per-directory=.gitignore"):
        yield f"{name!r}: tracked despite a project .gitignore rule"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--paths0", action="store_true",
                        help="preflight only the complete list of UTF-8, NUL-terminated "
                             "relative file paths from binary stdin (use '/' separators)")
    args = parser.parse_args(argv)
    errors = []
    try:
        if args.paths0:
            stream = getattr(sys.stdin, "buffer", None)
            if stream is None:
                raise ValueError("--paths0: binary stdin unavailable")
            paths = parse_paths0(stream.read(), "--paths0")
            if not paths:
                raise ValueError("--paths0: empty candidate list")
            errors.extend(check_paths(paths))
            passed = f"path preflight only ({len(paths)} files). No source or Git index checks."
        else:
            errors.extend(check_baseline(ROOT))
            errors.extend(check_tasks(ROOT / "docs/tasks"))
            errors.extend(check_links(ROOT))
            try:
                (ROOT / ".git").lstat()
            except FileNotFoundError:
                print("SKIP: Git index unavailable (source archive without .git).")
                passed = "source checks only (MIT, originals, task index, entries and links)."
            else:
                if not shutil.which("git"):
                    raise RuntimeError("Git executable unavailable for this checkout")
                errors.extend(check_tracked(ROOT, require_files=True))
                passed = "workspace rules, MIT, originals, task index, links and Git index."
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        errors.append(f"check incomplete: {exc}")
    for error in errors:
        print("FAIL:", error if error.isprintable() else repr(error), file=sys.stderr)
    if errors:
        return 1
    print("PASS:", passed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
