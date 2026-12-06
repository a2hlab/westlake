"""Create private build markers and fingerprint regular build files."""

import hashlib
import os
import stat
import sys


def metadata(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_nlink)


def fingerprint(root, relative):
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"invalid relative build path: {relative}")
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(root, dir_flags)
    try:
        try:
            for part in parts[:-1]:
                child = os.open(part, dir_flags, dir_fd=directory)
                os.close(directory)
                directory = child
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return "missing"
        with os.fdopen(fd, "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise ValueError(f"{relative}: expected an unaliased regular file")
            digest = hashlib.sha256()
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
            after = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
            if metadata(before) != metadata(after):
                raise ValueError(f"{relative}: changed during fingerprint")
            return f"{before.st_dev}:{before.st_ino} {' '.join(map(str, metadata(before)))} {digest.hexdigest()}"
    finally:
        os.close(directory)


def main():
    root, relative = sys.argv[1:3]
    if len(sys.argv) == 4 and sys.argv[3] == "create":
        if "/" in relative or relative in ("", ".", ".."):
            raise ValueError(f"invalid marker name: {relative}")
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            os.close(fd)
        finally:
            os.close(directory)
    print(fingerprint(root, relative))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"OH build file identity: {exc}")
