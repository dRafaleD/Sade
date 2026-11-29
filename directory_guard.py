"""Windows directory guard adapted from Mesa under the MIT license."""

from contextlib import contextmanager
from pathlib import Path


@contextmanager
def pinned_directories(directory: Path):
    """On Windows deny directory replacement/reparse changes during pathname use."""
    handles = []
    import ctypes
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    api.CreateFileW.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    class Attributes(ctypes.Structure):
        _fields_ = [("attributes", wintypes.DWORD), ("tag", wintypes.DWORD)]
    absolute = directory.absolute()
    paths = list(absolute.parents)
    paths.reverse()
    paths.append(absolute)
    try:
        for parent in paths:
            # Read access; share reads but deny writes/deletes so a
            # checked directory cannot become a junction or be renamed.
            handle = api.CreateFileW(str(parent), 0x80000000, 1, None, 3, 0x02200000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            handles.append(handle)
            info = Attributes()
            if not api.GetFileInformationByHandleEx(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise ctypes.WinError(ctypes.get_last_error())
            if info.attributes & 0x400 or not info.attributes & 0x10:
                raise OSError("Directory links/reparse points are not permitted")
        yield
    finally:
        for handle in reversed(handles):
            api.CloseHandle(handle)
