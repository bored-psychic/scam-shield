"""Descriptor-relative intake and private, atomic research record storage."""
from contextlib import ExitStack, contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

from shield.apps.apk_format import MAX_BYTES as MAX_APK_BYTES
from shield.apps.apk_research import MAX_BYTES, Projection, Record, allowed

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_CREATE = os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CREAT | os.O_EXCL
_FINAL = re.compile(r"apk-[a-f0-9]{32}\.json")
_PENDING = re.compile(r"\.pending-[a-f0-9]{32}")
_PROTECTED = frozenset(("apk_benchmark", "real_test_v1.csv", "dev_test.csv", "time_dev_test.csv",
                        "final_holdout.csv", "families.csv"))
MAX_RECORDS = 200
MAX_ENTRIES = 512
RETENTION_SECONDS = 30 * 24 * 60 * 60


def _parts(path):
    if not path.startswith("/") or "\x00" in path:
        raise ValueError("Invalid local path")
    parts = path.split("/")[1:]
    if any(part in {"", ".", ".."} or part.casefold() in _PROTECTED for part in parts):
        raise ValueError("Invalid local path")
    if any(a.casefold() == "data" and b.casefold() == "real" for a, b in zip(parts, parts[1:])):
        raise ValueError("Invalid local path")
    return parts


@contextmanager
def _directory(parts):
    with ExitStack() as stack:
        father = os.open("/", _DIRECTORY)
        stack.callback(os.close, father)
        for part in parts:
            father = os.open(part, _DIRECTORY, dir_fd=father)
            stack.callback(os.close, father)
        yield father


def _regular(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def read_input(path):
    if not allowed():
        raise PermissionError("Research is disabled")
    parts = _parts(path)
    with _directory(parts[:-1]) as parent:
        initial = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        if not _regular(initial) or not 0 < initial.st_size <= MAX_APK_BYTES:
            raise ValueError("Invalid app file")
        fd = os.open(parts[-1], _READ, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (not _regular(opened) or not 0 < opened.st_size <= MAX_APK_BYTES
                    or (opened.st_dev, opened.st_ino) != (initial.st_dev, initial.st_ino)):
                raise ValueError("Invalid app file")
            data = stream.read(MAX_APK_BYTES + 1)
    if not 0 < len(data) <= MAX_APK_BYTES:
        raise ValueError("Invalid app file")
    return data


def _private_file(info):
    return _regular(info) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600


@contextmanager
def _private_directory(root):
    with _directory(_parts(os.fspath(root))) as parent:
        info = os.fstat(parent)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise PermissionError("Invalid study checkout")
        if not allowed():
            raise PermissionError("Research is disabled")
        try:
            os.mkdir(".apk-research", mode=0o700, dir_fd=parent)
        except FileExistsError:
            pass
        fd = os.open(".apk-research", _DIRECTORY, dir_fd=parent)
        try:
            info = os.fstat(fd)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise PermissionError("Invalid research directory")
            yield fd
        finally:
            os.close(fd)


@contextmanager
def _exclusive(folder):
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(".lock", flags, mode=0o600, dir_fd=folder)
    try:
        if not _private_file(os.fstat(fd)):
            raise PermissionError("Invalid research lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _retention(folder, now):
    abandoned, expired, current = [], [], set()
    with os.scandir(folder) as entries:
        for index, entry in enumerate(entries):
            if index >= MAX_ENTRIES:
                raise ValueError("Invalid research directory entry")
            info = entry.stat(follow_symlinks=False)
            if not _private_file(info):
                raise ValueError("Invalid research directory entry")
            name = entry.name
            if name == ".lock":
                continue
            if _PENDING.fullmatch(name):
                abandoned.append(name)
            elif _FINAL.fullmatch(name):
                if now - info.st_mtime >= RETENTION_SECONDS:
                    expired.append(name)
                else:
                    current.add(name)
            else:
                raise ValueError("Invalid research directory entry")
    if not allowed():
        raise PermissionError("Research is disabled")
    for name in abandoned + expired:
        os.unlink(name, dir_fd=folder)
    if len(current) >= MAX_RECORDS:
        raise ValueError("Research quota reached")
    return current


def save(root: Path, projection: Projection, roundtrip_ms: int, *, clock=time.time, new_id=secrets.token_hex):
    if type(projection) is not Projection or not allowed():
        raise ValueError("Invalid research export")
    data = projection.model_dump(mode="python", warnings=False)
    data["analysis_id"] = new_id(16)
    data["timings_ms"]["pool_roundtrip"] = roundtrip_ms
    record = Record.model_validate(data)
    payload = (json.dumps(record.model_dump(mode="python"), sort_keys=True,
                          separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ValueError("Research export exceeds the limit")
    stage = ".pending-" + record.analysis_id
    final = "apk-" + record.analysis_id + ".json"
    with _private_directory(root) as folder, _exclusive(folder):
        if final in _retention(folder, clock()):
            raise FileExistsError("Research ID collision")
        fd = os.open(stage, _CREATE, mode=0o600, dir_fd=folder)
        published = False
        try:
            with os.fdopen(fd, "wb") as stream:
                if not _private_file(os.fstat(stream.fileno())):
                    raise PermissionError("Invalid research stage")
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.stat(final, dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError("Research ID collision")
            if not allowed():
                raise PermissionError("Research is disabled")
            os.rename(stage, final, src_dir_fd=folder, dst_dir_fd=folder)
            published = True
        finally:
            if not published:
                os.unlink(stage, dir_fd=folder)
    return record.analysis_id
