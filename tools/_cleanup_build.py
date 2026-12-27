"""Read-only recognition of M0 outputs. Never evaluate CMake or Ninja instructions."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from typing import NamedTuple

COMPILERS = {
    "linux-gcc": ("gcc", "g++"),
    "linux-clang": ("clang", "clang++"),
    "win-msvc": ("cl", "cl"),
}
SAMPLE_DIR = "测试 目录/模型 🐦"


class Target(NamedTuple):
    kind: str
    name: str
    subdir: str
    common: tuple[str, ...]
    windows: tuple[str, ...] = ()
    linux: tuple[str, ...] = ()


# Trusted declarations only. The build tree never defines its own allowed paths.
BUILD_TARGETS = (
    Target("executable", "fm_toolchain_test", "tests/toolchain", ("main.cpp", "probe.c")),
)
BUILD_TESTS = ("toolchain.c17_cpp20",)
PROBE_TARGETS = (
    Target("executable", "fm_envcheck", "", ("main.cpp",)),
)
PROBE_TESTS = ("local_unicode_and_bytes", "produce_sample", "check_local_sample")


def _component(name):
    return (re.fullmatch(r"[a-z][a-z0-9_]*", name)
            and not re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)[0-9]", name))


def _check_target(target):
    if (not isinstance(target, Target) or target.kind not in ("executable", "static")
            or not isinstance(target.name, str) or not re.fullmatch(r"fm_[a-z][a-z0-9_]*", target.name)
            or not isinstance(target.subdir, str)):
        raise ValueError(f"无效的构建目标登记 {target!r}")
    if target.subdir:
        parent, _, leaf = target.subdir.partition("/")
        if parent not in ("src", "tests") or not _component(leaf):
            raise ValueError(f"无效的构建子目录登记 {target.subdir!r}")
    seen = set()
    for group in (target.common, target.windows, target.linux):
        if not isinstance(group, tuple):
            raise ValueError(f"{target.name} 的源文件登记必须是元组")
        for name in group:
            if (not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*\.(?:c|cpp)", name)
                    or not _component(name.split(".")[0]) or name in seen):
                raise ValueError(f"{target.name} 的源文件登记无效或重复 {name!r}")
            seen.add(name)
    if not target.common and not (target.windows and target.linux):
        raise ValueError(f"{target.name} 缺少当前支持平台的源文件登记")


def _project_inventory(probe, windows):
    targets, tests = (PROBE_TARGETS, PROBE_TESTS) if probe else (BUILD_TARGETS, BUILD_TESTS)
    if (not isinstance(targets, tuple) or not targets
            or not isinstance(tests, tuple) or not tests):
        raise ValueError("目标和测试登记必须是非空元组")
    names, required, allowed = set(), set(), set()
    for target in targets:
        _check_target(target)
        if target.name in names:
            raise ValueError(f"重复的构建目标登记 {target.name}")
        names.add(target.name)
        prefix = target.subdir + "/" if target.subdir else ""
        if prefix:
            required.add(prefix + "CTestTestfile.cmake")
            allowed.add(prefix + "cmake_install.cmake")
        if target.kind == "static":
            output = target.name + ".lib" if windows else f"lib{target.name}.a"
        else:
            output = target.name + (".exe" if windows else "")
        allowed.add(prefix + output)
        obj = f"{prefix}CMakeFiles/{target.name}.dir/"
        sources = target.common + (target.windows if windows else target.linux)
        allowed.update(obj + name + (".obj" if windows else ".o") for name in sources)

    for test in tests:
        if not isinstance(test, str) or not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*", test):
            raise ValueError(f"无效的 CTest 登记 {test!r}")
        # CTest names its zero-byte LastTestRun files using the test name.
        stamp = hashlib.md5(test.encode("ascii"), usedforsecurity=False).hexdigest()
        path = f"Testing/Temporary/LastTestRun/{stamp}.stamp"
        if path in allowed:
            raise ValueError(f"重复或冲突的 CTest 登记 {test}")
        allowed.add(path)
    return required, allowed


def _read(path, limit=1024 * 1024):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"{path.name} 不是普通文件")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} 大小异常")
    return data


def _registration(source, kind, preset):
    # Keep the fixed M0 names even if the checkout defines extra presets.
    if preset not in COMPILERS or (kind == "envcheck" and preset == "linux-clang"):
        raise ValueError("未登记的 M0 预设")
    data = json.loads(_read(source / "CMakePresets.json"))
    entries = data.get("configurePresets") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not all(isinstance(p, dict) for p in entries):
        raise ValueError("无效的 CMakePresets.json")
    options = [p for p in entries if p.get("name") == preset]
    if len(options) != 1 or options[0].get("hidden"):
        raise ValueError("当前工程没有唯一可用的同名预设")
    # The root presets inherit one shared base. The probe's presets stand alone.
    # Decline unfamiliar inheritance rather than interpreting CMake expressions.
    option = options[0]
    base = {}
    if "inherits" in option:
        bases = [p for p in entries if p.get("name") == "native"]
        if option["inherits"] != "native" or len(bases) != 1 or "inherits" in bases[0]:
            raise ValueError("未识别的 CMake 预设继承关系")
        base = bases[0]
    path = "out/build" if kind == "build" else "out"
    layout = "${sourceDir}/" + path + "/${presetName}"
    if (option.get("generator", base.get("generator")) != "Ninja"
            or option.get("binaryDir", base.get("binaryDir")) != layout):
        raise ValueError("预设的生成器或输出目录已改变")


def _cache(directory, source, project, preset, probe):
    lines = _read(directory / "CMakeCache.txt").decode("utf-8").splitlines()
    if not lines or lines[0] != "# This is the CMakeCache file.":
        raise ValueError("无法识别 CMakeCache.txt")
    entries = {}
    for line in lines:
        if not line or line.startswith(("#", "//")):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_-]+):([A-Z]+)=(.*)", line)
        if not match or match[1] in entries:
            raise ValueError("CMakeCache.txt 存在异常或重复字段")
        entries[match[1]] = (match[2], match[3])

    # Visual Studio's CMake can change just the drive letter case in this field.
    output = directory.as_posix()
    cache_dirs = {("INTERNAL", output)}
    if preset == "win-msvc" and re.match(r"[A-Za-z]:/", output):
        cache_dirs.add(("INTERNAL", output[0].swapcase() + output[1:]))
    if entries.get("CMAKE_CACHEFILE_DIR") not in cache_dirs:
        raise ValueError("CMakeCache.txt 的 CMAKE_CACHEFILE_DIR 缺失或与当前预设不符")
    expected = {
        "CMAKE_HOME_DIRECTORY": ("INTERNAL", source.as_posix()),
        "CMAKE_PROJECT_NAME": ("STATIC", project),
        "CMAKE_GENERATOR": ("INTERNAL", "Ninja"),
        "CMAKE_BUILD_TYPE": ("STRING", "Release"),
        f"{project}_SOURCE_DIR": ("STATIC", source.as_posix()),
        f"{project}_BINARY_DIR": ("STATIC", output),
        f"{project}_IS_TOP_LEVEL": ("STATIC", "ON"),
    }
    if not probe:
        expected["BUILD_TESTING"] = ("BOOL", "ON")
    for key, value in expected.items():
        if entries.get(key) != value:
            raise ValueError(f"CMakeCache.txt 的 {key} 缺失或与当前预设不符")
    for language, compiler in zip(("C", "CXX"), COMPILERS[preset]):
        if probe and language == "C":
            continue
        key = f"CMAKE_{language}_COMPILER"
        field, value = entries.get(key, ("", ""))
        name = value.replace("\\", "/").split("/")[-1]
        if preset == "win-msvc":
            name = name.lower().removesuffix(".exe")
        if field not in {"UNINITIALIZED", "STRING", "FILEPATH"} or name != compiler:
            raise ValueError(f"{key} 与预设不符")

    parts = []
    for part in ("MAJOR", "MINOR", "PATCH"):
        field, value = entries.get(f"CMAKE_CACHE_{part}_VERSION", ("", ""))
        if field != "INTERNAL" or not re.fullmatch("[0-9]{1,4}", value):
            raise ValueError("缺失或无效的 CMake 版本")
        parts.append(value)
    if not (parts[0] == "4" or (parts[0] == "3" and int(parts[1]) >= 25)):
        raise ValueError("不支持此版本的 CMake 产物")
    return ".".join(parts)


def _inventory(version, probe, windows):
    """Enumerate whole paths. Unknown leaves, including empty folders, block cleanup."""
    meta = f"CMakeFiles/{version}"
    required, allowed = _project_inventory(probe, windows)
    required.update({
        "CMakeCache.txt", "build.ninja", "CMakeFiles/rules.ninja", "CTestTestfile.cmake",
        f"{meta}/CMakeSystem.cmake", f"{meta}/CMakeCXXCompiler.cmake",
    })
    if not probe:
        required.add(f"{meta}/CMakeCCompiler.cmake")
    allowed |= required | {
        ".ninja_deps", ".ninja_log", "cmake_install.cmake", "CMakeFiles/cmake.check_cache",
        "CMakeFiles/TargetDirectories.txt", "CMakeFiles/InstallScripts.json",
        "CMakeFiles/CMakeOutput.log", "CMakeFiles/CMakeConfigureLog.yaml",
        "Testing/Temporary/CTestCostData.txt", "Testing/Temporary/LastTest.log",
    }
    folders = {"CMakeFiles/CMakeScratch", "CMakeFiles/pkgRedirects"}
    if probe:
        allowed.update({"local.bin", f"{SAMPLE_DIR}/带空格 文件.bin", f"{SAMPLE_DIR}/no_extension"})
        folders.add(f"{SAMPLE_DIR}/empty")
    else:
        allowed.update({"DartConfiguration.tcl", "CMakeFiles/CTestScript.cmake"})

    if windows:
        allowed.update({f"{meta}/CMakeRCCompiler.cmake", f"{meta}/msvcstl.modules.json",
                        "CMakeFiles/ShowIncludes/foo.h", "CMakeFiles/ShowIncludes/main.c",
                        "CMakeFiles/ShowIncludes/main.obj"})
    for language in (("CXX",) if probe else ("CXX", "C")):
        base = f"{meta}/CompilerId{language}"
        identity = f"{base}/CMake{language}CompilerId"
        folders.add(f"{base}/tmp")
        allowed.update({f"{meta}/CMakeDetermineCompilerABI_{language}.bin",
                        identity + (".cpp" if language == "CXX" else ".c")})
        if windows:
            allowed.update({identity + ".exe", identity + ".obj"})
        else:
            allowed.add(f"{base}/a.out")
    folders.update(parent.as_posix() for name in allowed for parent in PurePosixPath(name).parents
                   if parent != PurePosixPath("."))
    return required, allowed, folders


def validate_build(root: Path, kind: str, preset: str, directory: Path,
                   files: set[str], dirs: set[str]) -> None:
    """Caller supplies the complete link-free inventory and rechecks it before deletion."""
    if kind not in ("build", "envcheck"):
        raise ValueError("不支持的构建类型")
    probe = kind == "envcheck"
    source = root / "tools/envcheck" if probe else root
    project = "FinalMaybeEnvironmentCheck" if probe else "FinalMaybe"
    if directory != source / ("out" if probe else "out/build") / preset:
        raise ValueError("构建目录和预设不符")
    try:
        _registration(source, kind, preset)
        if "CMakeCache.txt" not in files:
            raise ValueError("缺少 CMakeCache.txt")
        version = _cache(directory, source, project, preset, probe)
        # Select one known layout. Mixing both leaves unknown paths in the inventory.
        if (preset == "win-msvc" and version == "4.3.1"
                and "CMakeFiles/4.3.1-msvc1" in dirs):
            version = "4.3.1-msvc1"
        required, allowed, folders = _inventory(version, probe, preset == "win-msvc")
        if required - files:
            raise ValueError(f"缺少构建元数据 {min(required - files)}")
        unknown = (files - allowed) | (dirs - folders)
        if unknown:
            raise ValueError(f"发现未识别的构建目录或文件 {min(unknown)!r}")
        with (directory / "build.ninja").open("rb") as stream:
            header = stream.read(4096).splitlines()
        if (header[:1] != [b"# CMAKE generated file: DO NOT EDIT!"]
                or f"# Project: {project}".encode("ascii") not in header
                or b"# Configurations: Release" not in header):
            raise ValueError("build.ninja 与当前工程不符")
        if probe:
            host = b"Windows" if preset == "win-msvc" else b"Linux"
            sample = b"FinalMaybe M0/" + host + b"\r\n" + bytes(range(256))
            for name, data in (("local.bin", sample), (f"{SAMPLE_DIR}/带空格 文件.bin", sample),
                               (f"{SAMPLE_DIR}/no_extension", b"")):
                if name in files and _read(directory / name, len(data)) != data:
                    raise ValueError(f"探针样本内容不符 {name}")
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("无法读取构建归属信息") from exc
