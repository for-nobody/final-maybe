"""Keep CTest markers independent of executable registration in synthetic builds."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from .test_cleanup_build import checks, make_build
else:
    from test_cleanup_build import checks, make_build


# Fixed CTest filenames, checked separately with printf %s <test-name> | md5sum.
LAST_RUN = "Testing/Temporary/LastTestRun"
TOOLCHAIN = f"{LAST_RUN}/d52d1ae7b8f663347f3b111327634154.stamp"
REVIEW = f"{LAST_RUN}/721defa9f6ad030ec852bcfcfb988ce9.stamp"
PROBE = (
    f"{LAST_RUN}/a3a7c40190938c78102a7a702f7de2f0.stamp",  # local_unicode_and_bytes
    f"{LAST_RUN}/02fb0ebec9e087f3ec7ab977ab2e8230.stamp",  # produce_sample
    f"{LAST_RUN}/bb908a87e3f0733018aafb2efdc0f07b.stamp",  # check_local_sample
)


def place(directory, name, data=b""):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): None if p.is_dir() else p.read_bytes()
            for p in directory.rglob("*")}


class BuildRegistry(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="fm-registry-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "FinalMaybe"
        self.extra_test = ("toolchain.c17_cpp20", "review_smoke")
        demo = checks.Target("executable", "fm_review_fixture", "", ("demo.cpp",))
        self.extra_program = checks.BUILD_TARGETS + (demo,)

    def check(self, directory, kind="build", *, unknown=None):
        before = snapshot(directory)
        dirs = {name for name, data in before.items() if data is None}
        files = before.keys() - dirs
        args = (self.root, kind, directory.name, directory, files, dirs)
        if unknown is None:
            checks.validate_build(*args)
        else:
            with self.assertRaises(ValueError) as error:
                checks.validate_build(*args)
            self.assertEqual(str(error.exception), f"发现未识别的构建目录或文件 {unknown!r}")
        self.assertEqual(snapshot(directory), before)

    def test_only_adding_a_test_accepts_its_optional_stamp(self):
        for preset in ("linux-gcc", "linux-clang", "win-msvc"):
            with self.subTest(preset=preset):
                directory = make_build(self.root, preset=preset)
                with patch.object(checks, "BUILD_TESTS", self.extra_test):
                    self.check(directory)  # Some CTest versions leave no stamps.
                place(directory, TOOLCHAIN)
                self.check(directory)
                place(directory, REVIEW)
                self.check(directory, unknown=REVIEW)
                with patch.object(checks, "BUILD_TARGETS", self.extra_program):
                    self.check(directory, unknown=REVIEW)
                with patch.object(checks, "BUILD_TESTS", self.extra_test):
                    self.check(directory)
                self.check(directory, unknown=REVIEW)

    def test_only_adding_a_program_accepts_its_binary_and_object(self):
        for preset, binary, obj in (
            ("linux-gcc", "fm_review_fixture", "CMakeFiles/fm_review_fixture.dir/demo.cpp.o"),
            ("linux-clang", "fm_review_fixture", "CMakeFiles/fm_review_fixture.dir/demo.cpp.o"),
            ("win-msvc", "fm_review_fixture.exe", "CMakeFiles/fm_review_fixture.dir/demo.cpp.obj"),
        ):
            with self.subTest(preset=preset):
                directory = make_build(self.root, preset=preset)
                place(directory, binary, b"program")
                self.check(directory, unknown=binary)
                with patch.object(checks, "BUILD_TESTS", self.extra_test):
                    self.check(directory, unknown=binary)
                place(directory, obj, b"object")
                self.check(directory, unknown="CMakeFiles/fm_review_fixture.dir")
                with patch.object(checks, "BUILD_TARGETS", self.extra_program):
                    self.check(directory)

    def test_registered_stamp_requires_exact_name_and_location(self):
        directory = make_build(self.root)
        place(directory, REVIEW)
        with patch.object(checks, "BUILD_TESTS", self.extra_test):
            self.check(directory)
            for name in (
                "Testing/Temporary/721defa9f6ad030ec852bcfcfb988ce9.stamp",
                f"{LAST_RUN}/3de1be3d3ee6e2e424dec36ae10bdc36.stamp",  # review_smokes
                REVIEW + ".bak",
                "Testing/Temporary/LastTestsFailed.log",
            ):
                with self.subTest(name=name):
                    path = place(directory, name)
                    self.check(directory, unknown=name)
                    path.unlink()

    def test_root_and_probe_cannot_borrow_each_others_stamps(self):
        for preset in ("linux-gcc", "win-msvc"):
            with self.subTest(preset=preset):
                root_build = make_build(self.root, preset=preset)
                probe = make_build(self.root, "envcheck", preset)
                place(root_build, TOOLCHAIN)
                for stamp in PROBE:
                    place(probe, stamp)
                self.check(root_build)
                self.check(probe, "envcheck")
                place(root_build, PROBE[0])
                place(probe, TOOLCHAIN)
                self.check(root_build, unknown=PROBE[0])
                self.check(probe, "envcheck", unknown=TOOLCHAIN)


if __name__ == "__main__":
    unittest.main()
