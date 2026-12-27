"""Read-only checks for a FinalMaybe checkout or unpacked source archive (Python 3.9+)."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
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
    "tools/check-windows.cmd", ".github/workflows/workspace.yml",
    "tools/check_workspace.py", "tests/workspace/test_check_workspace.py",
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


def check_tracked(root):
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    for raw in output.split(b"\0"):
        name = raw.decode("utf-8", errors="replace")
        if (name.startswith(("out/", "build/", "tools/envcheck/out/", ".local/", ".codex/", ".venv/"))
                or PurePosixPath(name).name in {"CMakeCache.txt", "CMakeUserPresets.json", ".env"}):
            yield f"{name}: build output or machine-local file in Git index"


def main():
    errors = list(check_baseline(ROOT))
    errors.extend(check_tasks(ROOT / "docs/tasks"))
    errors.extend(check_links(ROOT))
    if (ROOT / ".git").exists() and shutil.which("git"):
        errors.extend(check_tracked(ROOT))
    else:
        print("SKIP: Git index unavailable. Source checks still apply.")
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if errors:
        return 1
    print("PASS: workspace rules, MIT, original documents, task index and local document links.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, UnicodeError, subprocess.CalledProcessError, RuntimeError) as exc:
        sys.exit(f"FAIL: workspace check incomplete: {exc}")
