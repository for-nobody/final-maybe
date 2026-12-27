"""Exercise cleanup recognition with synthetic trees. No compiler or CMake needed."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("build_checks", REPO / "tools/_cleanup_build.py")
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)


def make_build(root, kind="build", preset="linux-gcc", *, version="4.5.1"):
    """Small independent fixture with real preset registrations and fake generated files."""
    probe = kind == "envcheck"
    project = "FinalMaybeEnvironmentCheck" if probe else "FinalMaybe"
    source = root / "tools/envcheck" if probe else root
    directory = source / ("out" if probe else "out/build") / preset
    directory.mkdir(parents=True)
    presets = source / "CMakePresets.json"
    if not presets.exists():
        shutil.copyfile(REPO / presets.relative_to(root), presets)
    windows = preset == "win-msvc"
    major, minor, patch_level = version.split(".")
    cc, cxx = {"linux-gcc": ("/usr/bin/gcc", "/usr/bin/g++"),
               "linux-clang": ("clang", "clang++"),
               "win-msvc": ("C:/Program Files/VS/cl.exe", "cl")}[preset]
    lines = [
        "# This is the CMakeCache file.",
        f"CMAKE_HOME_DIRECTORY:INTERNAL={source.as_posix()}",
        f"CMAKE_CACHEFILE_DIR:INTERNAL={directory.as_posix()}",
        f"CMAKE_PROJECT_NAME:STATIC={project}",
        "CMAKE_GENERATOR:INTERNAL=Ninja",
        "CMAKE_BUILD_TYPE:STRING=Release",
        f"{project}_SOURCE_DIR:STATIC={source.as_posix()}",
        f"{project}_BINARY_DIR:STATIC={directory.as_posix()}",
        f"{project}_IS_TOP_LEVEL:STATIC=ON",
        f"CMAKE_CXX_COMPILER:UNINITIALIZED={cxx}",
        f"CMAKE_CACHE_MAJOR_VERSION:INTERNAL={major}",
        f"CMAKE_CACHE_MINOR_VERSION:INTERNAL={minor}",
        f"CMAKE_CACHE_PATCH_VERSION:INTERNAL={patch_level}",
    ]
    if not probe:
        lines.extend(["BUILD_TESTING:BOOL=ON", f"CMAKE_C_COMPILER:STRING={cc}"])
    (directory / "CMakeCache.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (directory / "build.ninja").write_text(
        f"# CMAKE generated file: DO NOT EDIT!\n# Project: {project}\n# Configurations: Release\n",
        encoding="utf-8")
    meta = f"CMakeFiles/{version}"
    metadata = ["CMakeFiles/rules.ninja", "CTestTestfile.cmake", f"{meta}/CMakeSystem.cmake",
                f"{meta}/CMakeCXXCompiler.cmake"]
    if probe:
        host = b"Windows" if windows else b"Linux"
        (directory / "local.bin").write_bytes(b"FinalMaybe M0/" + host + b"\r\n" + bytes(range(256)))
    else:
        metadata += ["tests/toolchain/CTestTestfile.cmake", f"{meta}/CMakeCCompiler.cmake"]
    if windows:
        metadata += [f"{meta}/CMakeRCCompiler.cmake", "CMakeFiles/ShowIncludes/main.c",
                     f"{meta}/CompilerIdCXX/CMakeCXXCompilerId.obj"]
    for name in metadata:
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    return directory


class BuildRecognition(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="fm-m0-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "测试 工程"
        self.control = self.root.parent / "outside.txt"
        self.control.write_bytes(b"preserve")

    @staticmethod
    def inventory(directory):
        files, dirs = {}, set()
        for path in directory.rglob("*"):
            name = path.relative_to(directory).as_posix()
            if path.is_dir():
                dirs.add(name)
            else:
                files[name] = (path.stat().st_mtime_ns, path.read_bytes())
        return files, dirs

    def check(self, directory, kind="build"):
        files, dirs = self.inventory(directory)
        try:
            checks.validate_build(self.root, kind, directory.name, directory, set(files), dirs.copy())
        finally:
            self.assertEqual(self.inventory(directory), (files, dirs))
            self.assertEqual(self.control.read_bytes(), b"preserve")

    def assert_rejected(self, directory, reason, kind="build"):
        with self.assertRaises(ValueError) as error:
            self.check(directory, kind)
        self.assertIn(reason, str(error.exception))

    def assert_unknown(self, directory, name, kind="build"):
        self.assert_rejected(directory, f"发现未识别的构建目录或文件 {name!r}", kind)

    def check_extra_files(self, directory, *names):
        for name in names:
            with self.subTest(name=name):
                path = directory / name
                self.assertFalse(path.exists())
                path.write_bytes(b"preserve")
                self.assert_unknown(directory, name)
                self.assertEqual(path.read_bytes(), b"preserve")
                path.unlink()

    def test_known_presets_allow_clean_or_built_trees(self):
        for kind in ("build", "envcheck"):
            for preset in ("linux-gcc", "linux-clang", "win-msvc"):
                if kind == "envcheck" and preset == "linux-clang":
                    continue
                with self.subTest(kind=kind, preset=preset):
                    directory = make_build(self.root, kind, preset)
                    self.check(directory, kind)
                    target = "fm_envcheck" if kind == "envcheck" else "tests/toolchain/fm_toolchain_test"
                    (directory / (target + (".exe" if preset == "win-msvc" else ""))).touch()
                    self.check(directory, kind)
                    obj = directory / ("CMakeFiles/fm_envcheck.dir" if kind == "envcheck" else
                                       "tests/toolchain/CMakeFiles/fm_toolchain_test.dir")
                    obj.mkdir(parents=True)
                    (obj / ("main.cpp.obj" if preset == "win-msvc" else "main.cpp.o")).touch()
                    if kind == "build":
                        (obj / ("probe.c.obj" if preset == "win-msvc" else "probe.c.o")).touch()
                    self.check(directory, kind)

    def test_root_and_probe_cannot_borrow_each_others_targets(self):
        library = checks.Target("static", "fm_catalog", "", ("catalog.cpp",))
        for preset, archive, program in (("linux-gcc", "libfm_catalog.a", "fm_envcheck"),
                                         ("win-msvc", "fm_catalog.lib", "fm_envcheck.exe")):
            with self.subTest(preset=preset), patch.object(
                    checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (library,)):
                build = make_build(self.root, preset=preset)
                probe = make_build(self.root, "envcheck", preset)
                (build / archive).write_bytes(b"library")
                (probe / program).write_bytes(b"program")
                self.check(build)
                self.check(probe, "envcheck")
                (build / program).write_bytes(b"program")
                (probe / archive).write_bytes(b"library")
                self.assert_unknown(build, program)
                self.assert_unknown(probe, archive, "envcheck")

    def test_missing_required_metadata_identifies_the_exact_file(self):
        directory = make_build(self.root)
        self.check(directory)
        for name in ("build.ninja", "CMakeFiles/rules.ninja", "CTestTestfile.cmake",
                     "tests/toolchain/CTestTestfile.cmake", "CMakeFiles/4.5.1/CMakeSystem.cmake",
                     "CMakeFiles/4.5.1/CMakeCCompiler.cmake", "CMakeFiles/4.5.1/CMakeCXXCompiler.cmake"):
            with self.subTest(name=name):
                path = directory / name
                original = path.read_bytes()
                path.unlink()
                self.assert_rejected(directory, f"缺少构建元数据 {name}")
                path.write_bytes(original)
        self.check(directory)

    def test_multisource_library_selects_only_the_preset_platform(self):
        library = checks.Target("static", "fm_catalog", "src/catalog", ("catalog.cpp", "bytes.c"),
                                windows=("io_win.cpp",), linux=("io_linux.cpp",))
        obj = "src/catalog/CMakeFiles/fm_catalog.dir/"
        linux = ("src/catalog/libfm_catalog.a", obj + "catalog.cpp.o", obj + "bytes.c.o",
                 obj + "io_linux.cpp.o")
        windows = ("src/catalog/fm_catalog.lib", obj + "catalog.cpp.obj", obj + "bytes.c.obj",
                   obj + "io_win.cpp.obj")
        invalid_on_linux = (*windows, obj + "io_win.cpp.o", obj + "catalogs.cpp.o",
                            "src/catalog/bytes.c.o", "tests/toolchain/libfm_catalog.a")
        invalid_on_windows = (*linux, obj + "io_linux.cpp.obj", obj + "catalogs.cpp.obj",
                              "src/catalog/bytes.c.obj", "tests/toolchain/fm_catalog.lib")
        for preset, outputs, invalid, single in (
            ("linux-gcc", linux, invalid_on_linux, library._replace(windows=())),
            ("linux-clang", linux, invalid_on_linux, library._replace(windows=())),
            ("win-msvc", windows, invalid_on_windows, library._replace(linux=())),
        ):
            with self.subTest(preset=preset):
                directory = make_build(self.root, preset=preset)
                (directory / obj).mkdir(parents=True)
                with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (library,)):
                    self.assert_rejected(directory, "缺少构建元数据 src/catalog/CTestTestfile.cmake")
                    (directory / "src/catalog/CTestTestfile.cmake").touch()
                    self.check(directory)  # Empty object directory, no library or install script.
                    for name in (*outputs, "src/catalog/cmake_install.cmake"):
                        (directory / name).write_bytes(b"built")
                    self.check(directory)
                    self.check_extra_files(directory, *invalid,
                                           outputs[0] + ".bak", outputs[1] + ".old",
                                           "src/catalog/fm_catalog", "src/catalog/fm_catalog.exe",
                                           "src/catalog/cmake_install.cmake.bak")
                    empty = obj + "extra"
                    (directory / empty).mkdir()
                    self.assert_unknown(directory, empty)
                    (directory / empty).rmdir()
                # A single platform increment can be tested before the two are merged.
                with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (single,)):
                    self.check(directory)
                self.assert_unknown(directory, "src")

    def test_source_removal_target_rename_and_unregistration_leave_stale_outputs(self):
        # Share a registered subdirectory so its rejection cannot mask a stale leaf.
        old = checks.Target("static", "fm_old", "tests/toolchain", ("keep.cpp", "retired.c"))
        reduced = old._replace(common=("keep.cpp",))
        renamed = reduced._replace(name="fm_new")
        obj = "tests/toolchain/CMakeFiles/fm_old.dir"
        for preset, retired, archive, replacement in (
            ("linux-gcc", "retired.c.o", "libfm_old.a", "libfm_new.a"),
            ("win-msvc", "retired.c.obj", "fm_old.lib", "fm_new.lib"),
        ):
            with self.subTest(preset=preset):
                directory = make_build(self.root, preset=preset)
                stale = f"{obj}/{retired}"
                output, current = "tests/toolchain/" + archive, "tests/toolchain/" + replacement
                (directory / obj).mkdir(parents=True)
                (directory / stale).write_bytes(b"retired object")
                (directory / output).write_bytes(b"old archive")
                with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (old,)):
                    self.check(directory)
                with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (reduced,)):
                    self.assert_unknown(directory, stale)
                    (directory / stale).unlink()
                    self.check(directory)
                with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (renamed,)):
                    self.assert_unknown(directory, obj)
                    (directory / obj).rmdir()
                    self.assert_unknown(directory, output)
                    (directory / output).rename(directory / current)
                    self.check(directory)
                self.assert_unknown(directory, current)

    def test_invalid_target_declarations_including_inactive_platform(self):
        directory = make_build(self.root)
        target = checks.Target("static", "fm_io", "tests/toolchain", (),
                               windows=("io_win.cpp",), linux=("io_linux.cpp",))
        with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (target,)):
            self.check(directory)
        for invalid, reason in (
            (tuple(target), "无效的构建目标登记"),
            (target._replace(kind="shared"), "无效的构建目标登记"),
            (target._replace(name="fm_*"), "无效的构建目标登记"),
            (target._replace(name="../fm_io"), "无效的构建目标登记"),
            (target._replace(subdir="/src/io"), "无效的构建子目录登记"),
            (target._replace(subdir="src/../io"), "无效的构建子目录登记"),
            (target._replace(subdir="tools/io"), "无效的构建子目录登记"),
            (target._replace(subdir="tests/nul"), "无效的构建子目录登记"),
            (target._replace(common="io.c"), "源文件登记必须是元组"),
            (target._replace(windows=["win.cpp"]), "源文件登记必须是元组"),
            (target._replace(windows=()), "缺少当前支持平台的源文件登记"),
            (target._replace(linux=()), "缺少当前支持平台的源文件登记"),
            (target._replace(common=("io.c", "io.c")), "源文件登记无效或重复"),
            (target._replace(common=("io_linux.cpp",)), "源文件登记无效或重复"),
            (target._replace(windows=("io_linux.cpp",)), "源文件登记无效或重复"),
            (target._replace(windows=("../io.cpp",)), "源文件登记无效或重复"),
            (target._replace(linux=("*.cpp",)), "源文件登记无效或重复"),
            (target._replace(common=("aux.c",)), "源文件登记无效或重复"),
            (target._replace(common=("io.hpp",)), "源文件登记无效或重复"),
            (target._replace(common=(None,)), "源文件登记无效或重复"),
        ):
            with self.subTest(target=invalid), patch.object(
                    checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (invalid,)):
                self.assert_rejected(directory, reason)

    def test_invalid_registry_containers_conflicts_and_test_names(self):
        directory = make_build(self.root)
        self.check(directory)
        duplicate = checks.Target("static", "fm_toolchain_test", "", ("other.c",))
        for field, invalid in (("BUILD_TARGETS", ()), ("BUILD_TARGETS", [duplicate]),
                               ("BUILD_TESTS", ()), ("BUILD_TESTS", ["smoke"])):
            with self.subTest(field=field, value=invalid), patch.object(checks, field, invalid):
                self.assert_rejected(directory, "目标和测试登记必须是非空元组")
        with patch.object(checks, "BUILD_TARGETS", checks.BUILD_TARGETS + (duplicate,)):
            self.assert_rejected(directory, "重复的构建目标登记 fm_toolchain_test")
        with patch.object(checks, "BUILD_TESTS", ("smoke", "smoke")):
            self.assert_rejected(directory, "重复或冲突的 CTest 登记 smoke")
        for name in ("", "suite..smoke", "suite/smoke", "suite.*", "smoke\n", 1):
            with self.subTest(name=name), patch.object(checks, "BUILD_TESTS", ("smoke", name)):
                self.assert_rejected(directory, f"无效的 CTest 登记 {name!r}")

    def synthetic_drive(self):
        # Change only the serialized root. All file I/O still uses the host's temporary tree.
        original, root = Path.as_posix, self.root.as_posix()
        return patch.object(Path, "as_posix",
                            lambda path: original(path).replace(root, "D:/Synthetic", 1))

    def lowercase_cache_drive(self, directory):
        file = directory / "CMakeCache.txt"
        text = file.read_text(encoding="utf-8")
        prefix = "CMAKE_CACHEFILE_DIR:INTERNAL="
        self.assertIn(prefix + "D:/Synthetic/", text)
        swapped = text.replace(prefix + "D:", prefix + "d:")
        file.write_text(swapped, encoding="utf-8")
        return swapped

    def test_only_msvc_cache_directory_accepts_drive_letter_case(self):
        for kind, preset in (("build", "win-msvc"), ("envcheck", "win-msvc"),
                             ("build", "linux-gcc"), ("build", "linux-clang"), ("envcheck", "linux-gcc")):
            with self.subTest(kind=kind, preset=preset), self.synthetic_drive():
                directory = make_build(self.root, kind, preset)
                self.check(directory, kind)
                swapped = self.lowercase_cache_drive(directory)
                if preset != "win-msvc":
                    with self.assertRaisesRegex(ValueError, "CMAKE_CACHEFILE_DIR"):
                        self.check(directory, kind)
                    continue
                self.check(directory, kind)
                for before, after, field in (
                    ("d:", "E:", "CMAKE_CACHEFILE_DIR"),
                    ("d:/Synthetic", "d:/synthetic", "CMAKE_CACHEFILE_DIR"),
                    ("CACHEFILE_DIR:INTERNAL=", "CACHEFILE_DIR:PATH=", "CMAKE_CACHEFILE_DIR"),
                    ("BINARY_DIR:STATIC=D:", "BINARY_DIR:STATIC=d:", "_BINARY_DIR"),
                    ("HOME_DIRECTORY:INTERNAL=D:", "HOME_DIRECTORY:INTERNAL=d:", "CMAKE_HOME_DIRECTORY"),
                ):
                    bad = swapped.replace(before, after)
                    (directory / "CMakeCache.txt").write_text(bad, encoding="utf-8")
                    with self.subTest(change=after):
                        self.assert_rejected(directory, field, kind)

    def test_msvc_431_lowercase_drive_still_requires_vendor_metadata(self):
        for kind in ("build", "envcheck"):
            with self.subTest(kind=kind), self.synthetic_drive():
                directory = make_build(self.root, kind, "win-msvc", version="4.3.1")
                self.lowercase_cache_drive(directory)
                vendor = directory / "CMakeFiles/4.3.1-msvc1"
                (directory / "CMakeFiles/4.3.1").rename(vendor)
                self.check(directory, kind)
                (vendor / "CMakeCXXCompiler.cmake").unlink()
                with self.assertRaisesRegex(ValueError, r"4\.3\.1-msvc1/CMakeCXXCompiler\.cmake"):
                    self.check(directory, kind)

    def test_msvc_431_accepts_one_complete_metadata_layout(self):
        for kind in ("build", "envcheck"):
            directory = make_build(self.root, kind, "win-msvc", version="4.3.1")
            standard = directory / "CMakeFiles/4.3.1"
            vendor = directory / "CMakeFiles/4.3.1-msvc1"
            self.check(directory, kind)
            standard.rename(vendor)
            self.check(directory, kind)
            for name in ("4.3.1-msvc2", "4.3.1-msvc1-extra", "4.3.2-msvc1"):
                other = vendor.with_name(name)
                vendor.rename(other)
                with self.subTest(kind=kind, name=name):
                    self.assert_rejected(directory, "缺少构建元数据 CMakeFiles/4.3.1/", kind)
                other.rename(vendor)
            standard.mkdir()
            self.assert_unknown(directory, "CMakeFiles/4.3.1", kind)
            standard.rmdir()
            (vendor / "unknown.txt").touch()
            self.assert_unknown(directory, "CMakeFiles/4.3.1-msvc1/unknown.txt", kind)

    def test_vendor_metadata_requires_exact_preset_and_version(self):
        for kind, preset, version in (
            ("build", "linux-gcc", "4.3.1"),
            ("build", "linux-clang", "4.3.1"),
            ("build", "win-msvc", "4.5.1"),
            ("envcheck", "linux-gcc", "4.3.1"),
            ("envcheck", "win-msvc", "4.5.1"),
        ):
            with self.subTest(kind=kind, preset=preset, version=version):
                directory = make_build(self.root, kind, preset, version=version)
                standard = directory / "CMakeFiles" / version
                self.check(directory, kind)
                vendor = standard.with_name("4.3.1-msvc1")
                vendor.mkdir()
                self.assert_unknown(directory, "CMakeFiles/4.3.1-msvc1", kind)
                vendor.rmdir()
                standard.rename(vendor)
                self.assert_rejected(directory, f"缺少构建元数据 CMakeFiles/{version}/", kind)

    def test_mismatched_or_malformed_cache(self):
        directory = make_build(self.root)
        file = directory / "CMakeCache.txt"
        original = file.read_text(encoding="utf-8")
        for key in ("CMAKE_HOME_DIRECTORY", "CMAKE_CACHEFILE_DIR", "CMAKE_PROJECT_NAME",
                    "CMAKE_GENERATOR", "CMAKE_BUILD_TYPE", "CMAKE_CXX_COMPILER", "BUILD_TESTING",
                    "CMAKE_CACHE_MAJOR_VERSION", "FinalMaybe_SOURCE_DIR"):
            with self.subTest(key=key):
                line = next(row for row in original.splitlines() if row.startswith(key + ":"))
                file.write_text(original.replace(line, line + "-other"), encoding="utf-8")
                reason = "缺失或无效的 CMake 版本" if key == "CMAKE_CACHE_MAJOR_VERSION" else key
                self.assert_rejected(directory, reason)
        for extra, reason in ((b"CMAKE_GENERATOR:INTERNAL=Ninja\n", "异常或重复字段"),
                              (b"garbage", "异常或重复字段"), (b"\xff", "无法读取构建归属信息")):
            with self.subTest(extra=extra):
                file.write_bytes(original.encode("utf-8") + extra)
                self.assert_rejected(directory, reason)
        file.unlink()
        self.assert_rejected(directory, "缺少 CMakeCache.txt")

    def test_wrong_project_and_removed_registration(self):
        directory = make_build(self.root)
        ninja = directory / "build.ninja"
        content = ninja.read_bytes()
        ninja.write_bytes(content.replace(b"FinalMaybe", b"OtherProject"))
        self.assert_rejected(directory, "build.ninja 与当前工程不符")
        ninja.write_bytes(content)
        presets = self.root / "CMakePresets.json"
        config = json.loads(presets.read_bytes())
        next(p for p in config["configurePresets"] if p["name"] == "linux-gcc")["binaryDir"] = "elsewhere"
        presets.write_text(json.dumps(config), encoding="utf-8")
        self.assert_rejected(directory, "预设的生成器或输出目录已改变")
        presets.write_text(json.dumps({"configurePresets": []}), encoding="utf-8")
        self.assert_rejected(directory, "没有唯一可用的同名预设")

    def test_wrong_preset_or_kind(self):
        directory = make_build(self.root, "envcheck", "linux-clang")
        for kind, reason in (("envcheck", "未登记的 M0 预设"), ("build", "构建目录和预设不符"),
                             ("other", "不支持的构建类型")):
            with self.subTest(kind=kind):
                self.assert_rejected(directory, reason, kind)

    def test_stray_files_wrong_types_and_empty_folders(self):
        directory = make_build(self.root)
        self.check(directory)
        self.check_extra_files(directory, "notes.txt", "local.bin", ".ninja_lock",
                               "CMakeFiles/foreign.obj", "CMakeFiles/4.5.1/CMakeRCCompiler.cmake",
                               "tests/toolchain/fm_toolchain_test.exe")
        for name in ("CMakeFiles/other", "CMakeFiles/4.5.2", ".ninja_log"):
            path = directory / name
            path.mkdir()
            with self.subTest(name=name):
                self.assert_unknown(directory, name)
            path.rmdir()

    def test_probe_rejects_replaced_sample(self):
        directory = make_build(self.root, "envcheck")
        sample = directory / "local.bin"
        sample.write_bytes(sample.read_bytes()[:-1] + b"\x00")
        self.assert_rejected(directory, "探针样本内容不符 local.bin", "envcheck")


if __name__ == "__main__":
    unittest.main()
