"""Filesystem boundaries for FinalMaybe's local, offline cleanup tool."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import sys
from typing import NamedTuple


class Stamp(NamedTuple):
    device: int
    inode: int
    mode: int
    size: int
    modified: int
    changed: int
    links: int

    @property
    def is_dir(self):
        return stat.S_ISDIR(self.mode)

    @property
    def identity(self):
        return self.device, self.inode, self.mode


def _stamp(info):
    return Stamp(info.st_dev, info.st_ino, info.st_mode, info.st_size,
                 info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


def _mounts():
    # st_dev alone misses Linux bind mounts of the same filesystem.
    if not sys.platform.startswith("linux"):
        return set()
    points = set()
    for line in Path("/proc/self/mountinfo").read_bytes().splitlines():
        name = line.split(b" ")[4]
        for byte in (32, 9, 10, 92):
            name = name.replace(("\\%03o" % byte).encode(), bytes([byte]))
        points.add(Path(os.fsdecode(name)))
    return points


def _checked(info, path, device, mounts):
    attrs = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"拒绝链接或重解析点 {path.name!r}")
    item = _stamp(info)
    if not item.inode or item.device != device or path in mounts:
        raise ValueError(f"目录身份不明、跨设备或挂载点 {path.name!r}")
    if not item.is_dir and (not stat.S_ISREG(item.mode) or item.links != 1):
        raise ValueError(f"拒绝特殊文件或硬链接 {path.name!r}")
    return item


class Workspace:
    def __init__(self, root):
        self.root = root.resolve(strict=True)
        self.root_id = _stamp(self.root.lstat()).identity
        self.mounts = _mounts()

    def stat(self, path):
        return _checked(path.lstat(), path, self.root_id[0], self.mounts)

    def chain(self, directory, create=False):
        """Validate every component, including out/ and both envcheck parents."""
        here = self.root
        result = {here: self.root_id}
        if _stamp(here.lstat()).identity != self.root_id:
            raise ValueError("工作区已更换")
        for part in directory.relative_to(here).parts:
            if part in ("", ".", ".."):
                raise ValueError("非法路径组件")
            here = here / part
            if create:
                here.mkdir(mode=0o700, exist_ok=True)
            item = self.stat(here)
            if not item.is_dir or (os.name == "nt" and part not in os.listdir(here.parent)):
                raise ValueError(f"非目录或路径大小写不一致 {part!r}")
            result[here] = item.identity
        return result

    def scan(self, directory):
        """Collect only names and metadata. Abort rather than skip an unreadable entry."""
        parents = self.chain(directory.parent)
        items = {}
        pending = [directory]
        while pending:
            path = pending.pop()
            if path in items:
                raise ValueError(f"文件名大小写冲突 {path.name!r}")
            entry = self.stat(path)
            items[path] = entry
            if entry.is_dir:
                parents[path] = entry.identity
                for name in sorted(os.listdir(path), reverse=True):
                    if os.name == "nt" and (name.endswith((" ", ".")) or ":" in name):
                        raise ValueError(f"不明确的 Windows 名称 {name!r}")
                    pending.append(path / name)
        return items, parents

    @contextmanager
    def _parent_handle(self, parent, identities):
        # Pin every directory used for unlinkat on Linux. Windows uses repeated
        # lstat checks and requires an idle, exclusively controlled workspace.
        if os.name == "nt":
            for path, identity in self.chain(parent).items():
                if identity != identities.get(path):
                    raise ValueError(f"父目录身份已改变 {path.name!r}")
            yield None
            return
        flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
        here = self.root
        fd = os.open(here, flags)
        try:
            if _stamp(os.fstat(fd)).identity != identities.get(here):
                raise ValueError("工作区已更换")
            for name in parent.relative_to(here).parts:
                here = here / name
                child = os.open(name, flags, dir_fd=fd)
                os.close(fd)
                fd = child
                if here in self.mounts or _stamp(os.fstat(fd)).identity != identities.get(here):
                    raise ValueError(f"父目录身份已改变 {name!r}")
            yield fd
        finally:
            os.close(fd)

    def content_id(self, path, expected, identities):
        """Stream the main data only for an explicit selection, never for status."""
        with self._parent_handle(path.parent, identities) as fd:
            if self.stat(path) != expected:
                raise ValueError(f"核验前文件已变化 {path.name!r}")
            if fd is None:
                source = path.open("rb")
            else:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                source = os.fdopen(os.open(path.name, flags, dir_fd=fd), "rb")
            with source:
                checksum = hashlib.sha256()
                remaining = expected.size
                while remaining:
                    block = source.read(min(1024 * 1024, remaining))
                    if not block:
                        raise ValueError(f"读取不完整 {path.name!r}")
                    checksum.update(block)
                    remaining -= len(block)
                if source.read(1) or self.stat(path) != expected:
                    raise ValueError(f"核验期间文件已变化 {path.name!r}")
            return checksum.hexdigest()

    def remove(self, path, expected, identities):
        with self._parent_handle(path.parent, identities) as fd:
            if fd is None:
                current = self.stat(path)
            else:
                info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                current = _checked(info, path, self.root_id[0], self.mounts)
            # Removing children changes directory timestamps and link counts.
            if current.identity != expected.identity or (not expected.is_dir and current != expected):
                raise ValueError(f"清理期间发现变化 {path.name!r}")
            operation = os.rmdir if expected.is_dir else os.unlink
            if fd is None:
                operation(path)
            else:
                operation(path.name, dir_fd=fd)

    @contextmanager
    def lock_parent(self, parent, identities):
        """Serialize cooperating cleanup jobs without locking unrelated source files."""
        name = ".finalmaybe-cleaning"
        lock = parent / name
        with self._parent_handle(parent, identities) as fd:
            if fd is None:
                lock.mkdir(mode=0o700)
            else:
                os.mkdir(name, mode=0o700, dir_fd=fd)
        expected = self.stat(lock)
        if not expected.is_dir:
            raise ValueError("清理锁异常")
        try:
            yield
        finally:
            self.remove(lock, expected, identities)
