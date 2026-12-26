"""Exercise cleanup recognition with synthetic trees. No compiler or CMake needed."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("build_checks", REPO / "tools/_cleanup_build.py")
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)


def make_build(root, kind="build", preset="linux-gcc"):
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
        "CMAKE_CACHE_MAJOR_VERSION:INTERNAL=4",
        "CMAKE_CACHE_MINOR_VERSION:INTERNAL=5",
        "CMAKE_CACHE_PATCH_VERSION:INTERNAL=1",
    ]
    if not probe:
        lines.extend(["BUILD_TESTING:BOOL=ON", f"CMAKE_C_COMPILER:STRING={cc}"])
    (directory / "CMakeCache.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (directory / "build.ninja").write_text(
        f"# CMAKE generated file: DO NOT EDIT!\n# Project: {project}\n# Configurations: Release\n",
        encoding="utf-8")
    metadata = ["CMakeFiles/rules.ninja", "CTestTestfile.cmake", "CMakeFiles/4.5.1/CMakeSystem.cmake",
                "CMakeFiles/4.5.1/CMakeCXXCompiler.cmake"]
    if probe:
        host = b"Windows" if windows else b"Linux"
        (directory / "local.bin").write_bytes(b"FinalMaybe M0/" + host + b"\r\n" + bytes(range(256)))
    else:
        metadata += ["tests/toolchain/CTestTestfile.cmake", "CMakeFiles/4.5.1/CMakeCCompiler.cmake"]
    if windows:
        metadata += ["CMakeFiles/4.5.1/CMakeRCCompiler.cmake", "CMakeFiles/ShowIncludes/main.c",
                     "CMakeFiles/4.5.1/CompilerIdCXX/CMakeCXXCompilerId.obj"]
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

    def check(self, directory, kind="build"):
        files, dirs = set(), set()
        for path in directory.rglob("*"):
            (dirs if path.is_dir() else files).add(path.relative_to(directory).as_posix())
        try:
            checks.validate_build(self.root, kind, directory.name, directory, files, dirs)
        finally:
            self.assertEqual(self.control.read_bytes(), b"preserve")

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

    def test_mismatched_or_malformed_cache(self):
        directory = make_build(self.root)
        file = directory / "CMakeCache.txt"
        original = file.read_text(encoding="utf-8")
        for key in ("CMAKE_HOME_DIRECTORY", "CMAKE_CACHEFILE_DIR", "CMAKE_PROJECT_NAME",
                    "CMAKE_GENERATOR", "CMAKE_BUILD_TYPE", "CMAKE_CXX_COMPILER", "BUILD_TESTING",
                    "CMAKE_CACHE_MAJOR_VERSION", "FinalMaybe_SOURCE_DIR"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                line = next(row for row in original.splitlines() if row.startswith(key + ":"))
                file.write_text(original.replace(line, line + "-other"), encoding="utf-8")
                self.check(directory)
        for extra in (b"CMAKE_GENERATOR:INTERNAL=Ninja\n", b"garbage", b"\xff"):
            file.write_bytes(original.encode("utf-8") + extra)
            with self.assertRaises(ValueError):
                self.check(directory)
        file.unlink()
        with self.assertRaises(ValueError):
            self.check(directory)

    def test_wrong_project_and_removed_registration(self):
        directory = make_build(self.root)
        ninja = directory / "build.ninja"
        content = ninja.read_bytes()
        ninja.write_bytes(content.replace(b"FinalMaybe", b"OtherProject"))
        with self.assertRaises(ValueError):
            self.check(directory)
        ninja.write_bytes(content)
        presets = self.root / "CMakePresets.json"
        config = json.loads(presets.read_bytes())
        next(p for p in config["configurePresets"] if p["name"] == "linux-gcc")["binaryDir"] = "elsewhere"
        presets.write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.check(directory)
        presets.write_text(json.dumps({"configurePresets": []}), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.check(directory)

    def test_wrong_preset_or_kind(self):
        directory = make_build(self.root, "envcheck", "linux-clang")
        for kind in ("envcheck", "build", "other"):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.check(directory, kind)

    def test_stray_files_wrong_types_and_empty_folders(self):
        directory = make_build(self.root)
        for name in ("notes.txt", "local.bin", ".ninja_lock", "CMakeFiles/foreign.obj",
                     "CMakeFiles/4.5.1/CMakeRCCompiler.cmake", "tests/toolchain/fm_toolchain_test.exe"):
            path = directory / name
            path.write_bytes(b"preserve")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.check(directory)
            self.assertEqual(path.read_bytes(), b"preserve")
            path.unlink()
        for name in ("CMakeFiles/other", ".ninja_log"):
            path = directory / name
            path.mkdir()
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.check(directory)
            path.rmdir()

    def test_probe_rejects_replaced_sample(self):
        directory = make_build(self.root, "envcheck")
        sample = directory / "local.bin"
        sample.write_bytes(sample.read_bytes()[:-1] + b"\x00")
        with self.assertRaises(ValueError):
            self.check(directory, "envcheck")


if __name__ == "__main__":
    unittest.main()
