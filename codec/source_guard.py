"""Keep a Windows source readable and deny writes or replacement during capture."""

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from hashlib import file_digest
import os
from pathlib import Path
import stat


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class LockedSource:
    def __init__(self, path, stream):
        self.path = path
        self.stream = stream
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode):
            raise ValueError(f"Source must be a regular file: {path}")
        self.size = opened.st_size
        self._opened = _identity(opened)
        self._named = _identity(path.stat(follow_symlinks=False))
        if self._opened[:4] != self._named[:4]:
            raise ValueError(f"Source changed during open: {path}")

    def check(self):
        if (_identity(os.fstat(self.stream.fileno())) != self._opened
                or _identity(self.path.stat(follow_symlinks=False)) != self._named):
            raise ValueError(f"Source identity or metadata changed while read-locked: {self.path}")

    def fingerprint(self):
        self.check()
        self.stream.seek(0)
        digest = file_digest(self.stream, "sha256").hexdigest()
        self.check()
        return {"bytes": self.size, "sha256": digest}


@contextmanager
def read_locked_source(path):
    """Open the given path with FILE_SHARE_READ only and hold it until exit."""
    import msvcrt

    path = Path(path).absolute()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = kernel.CreateFileW
    open_file.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    open_file.restype = wintypes.HANDLE
    close_handle = kernel.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL
    generic_read, file_share_read, open_existing = 0x80000000, 0x1, 3
    file_flag_sequential_scan = 0x08000000
    name = str(path)
    if name.startswith("\\\\"):
        name = "\\\\?\\UNC\\" + name[2:]
    else:
        name = "\\\\?\\" + name
    handle = open_file(name, generic_read, file_share_read, None, open_existing,
                       file_flag_sequential_scan, None)
    if handle == ctypes.c_void_p(-1).value:
        error = ctypes.WinError(ctypes.get_last_error())
        error.add_note(f"Cannot acquire read-only capture for {path}")
        raise error
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close_handle(handle)
        raise
    try:
        stream = os.fdopen(fd, "rb", buffering=1024 * 1024)
    except BaseException:
        os.close(fd)
        raise
    with stream:
        yield LockedSource(path, stream)
