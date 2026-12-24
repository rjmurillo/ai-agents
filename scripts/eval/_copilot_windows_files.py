"""Inspect open eval artifacts and open Copilot transcripts on Windows."""

from __future__ import annotations

import ctypes
import os
import time
import uuid
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

if os.name == "nt":
    import msvcrt

_GENERIC_READ = 0x80000000
_FILE_SHARE_READ = 0x00000001
_FILE_SHARE_WRITE = 0x00000002
_FILE_SHARE_DELETE = 0x00000004
_OPEN_EXISTING = 3
_FILE_ATTRIBUTE_NORMAL = 0x00000080
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_FILE_ATTRIBUTE_DIRECTORY = 0x00000010
_FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
_FILE_ATTRIBUTE_TAG_INFO = 9
_FILE_TRAVERSE = 0x00000020
_FILE_READ_ATTRIBUTES = 0x00000080
_GENERIC_WRITE = 0x40000000
_DELETE = 0x00010000
_SYNCHRONIZE = 0x00100000
_OBJ_DONT_REPARSE = 0x00001000
_FILE_OPEN = 1
_FILE_CREATE = 2
_FILE_DIRECTORY_FILE = 0x00000001
_FILE_SYNCHRONOUS_IO_NONALERT = 0x00000020
_FILE_NON_DIRECTORY_FILE = 0x00000040
_FILE_RENAME_INFORMATION = 10
_FILE_DISPOSITION_INFORMATION = 13
_REPLACE_ATTEMPTS = 21
_REPLACE_RETRY_SECONDS = 0.05
_WINDOWS_REPLACE_BUSY = {5, 32, 33}


class _FileAttributeTagInfo(ctypes.Structure):
    _fields_ = [
        ("FileAttributes", ctypes.c_ulong),
        ("ReparseTag", ctypes.c_ulong),
    ]


class _UnicodeString(ctypes.Structure):
    _fields_ = [
        ("Length", ctypes.c_uint16),
        ("MaximumLength", ctypes.c_uint16),
        ("Buffer", ctypes.c_wchar_p),
    ]


class _ObjectAttributes(ctypes.Structure):
    _fields_ = [
        ("Length", ctypes.c_uint32),
        ("RootDirectory", ctypes.c_void_p),
        ("ObjectName", ctypes.POINTER(_UnicodeString)),
        ("Attributes", ctypes.c_uint32),
        ("SecurityDescriptor", ctypes.c_void_p),
        ("SecurityQualityOfService", ctypes.c_void_p),
    ]


class _IOStatusBlock(ctypes.Structure):
    _fields_ = [("Status", ctypes.c_void_p), ("Information", ctypes.c_size_t)]


class _RenameInformation(ctypes.Structure):
    _fields_ = [
        ("ReplaceIfExists", ctypes.c_uint32),
        ("RootDirectory", ctypes.c_void_p),
        ("FileNameLength", ctypes.c_uint32),
        ("FileName", ctypes.c_wchar * 260),
    ]


class _CFunction(Protocol):
    restype: object

    def __call__(self, *args: object) -> object: ...


class _Kernel32(Protocol):
    CreateFileW: _CFunction
    GetFileInformationByHandleEx: _CFunction
    GetFinalPathNameByHandleW: _CFunction
    CloseHandle: _CFunction
    WriteFile: _CFunction
    FlushFileBuffers: _CFunction


class _NTDLL(Protocol):
    NtCreateFile: _CFunction
    NtSetInformationFile: _CFunction
    RtlNtStatusToDosError: _CFunction


class _WindowsHandle:
    def __init__(self, kernel32: _Kernel32, handle: int) -> None:
        self._kernel32 = kernel32
        self.value: int | None = handle

    def close(self) -> None:
        if self.value is None:
            return
        self._kernel32.CloseHandle(ctypes.c_void_p(self.value))
        self.value = None


def _kernel32() -> _Kernel32:
    loader = getattr(ctypes, "WinDLL", None)
    if loader is None:
        raise OSError("Windows file APIs are unavailable")
    return cast(_Kernel32, loader("kernel32", use_last_error=True))


def _ntdll() -> _NTDLL:
    loader = getattr(ctypes, "WinDLL", None)
    if loader is None:
        raise OSError("Windows file APIs are unavailable")
    return cast(_NTDLL, loader("ntdll"))


def _last_error() -> int:
    get_last_error = getattr(ctypes, "get_last_error", None)
    return int(get_last_error()) if get_last_error is not None else 0


def _open_handle(
    kernel32: _Kernel32,
    path: Path,
    *,
    directory: bool,
) -> _WindowsHandle:
    create_file = kernel32.CreateFileW
    create_file.restype = ctypes.c_void_p
    flags = _FILE_FLAG_OPEN_REPARSE_POINT
    flags |= _FILE_FLAG_BACKUP_SEMANTICS if directory else _FILE_ATTRIBUTE_NORMAL
    raw_handle = cast(
        int | None,
        create_file(
            str(path),
            _GENERIC_READ | (_FILE_TRAVERSE if directory else 0),
            _FILE_SHARE_READ | _FILE_SHARE_WRITE,
            None,
            _OPEN_EXISTING,
            flags,
            None,
        ),
    )
    invalid_handle = ctypes.c_void_p(-1).value
    if not raw_handle or int(raw_handle) == invalid_handle:
        raise OSError(_last_error(), "CreateFileW failed")
    return _WindowsHandle(kernel32, int(raw_handle))


def _attributes(kernel32: _Kernel32, handle: _WindowsHandle) -> int:
    if handle.value is None:
        raise OSError("Windows handle is closed")
    info = _FileAttributeTagInfo()
    success = kernel32.GetFileInformationByHandleEx(
        ctypes.c_void_p(handle.value),
        _FILE_ATTRIBUTE_TAG_INFO,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    if not success:
        raise OSError(_last_error(), "GetFileInformationByHandleEx failed")
    return int(info.FileAttributes)


def _final_path(kernel32: _Kernel32, handle: _WindowsHandle, *, preserve_case: bool = False) -> str:
    if handle.value is None:
        raise OSError("Windows handle is closed")
    get_path = kernel32.GetFinalPathNameByHandleW
    length = cast(
        int,
        get_path(ctypes.c_void_p(handle.value), None, 0, 0),
    )
    if length <= 0:
        raise OSError(_last_error(), "GetFinalPathNameByHandleW failed")
    buffer = ctypes.create_unicode_buffer(length + 1)
    written = cast(
        int,
        get_path(
            ctypes.c_void_p(handle.value),
            buffer,
            len(buffer),
            0,
        ),
    )
    if written <= 0:
        raise OSError(_last_error(), "GetFinalPathNameByHandleW failed")
    value = buffer.value
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    normalized = os.path.normpath(value)
    return normalized if preserve_case else os.path.normcase(normalized)


class _RelativeOpen(NamedTuple):
    access: int
    sharing: int
    disposition: int
    options: int


_OPEN_DIRECTORY = _RelativeOpen(
    _FILE_TRAVERSE | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE,
    _FILE_SHARE_READ | _FILE_SHARE_WRITE,
    _FILE_OPEN,
    _FILE_SYNCHRONOUS_IO_NONALERT | _FILE_DIRECTORY_FILE,
)
_READ_FILE = _RelativeOpen(
    _GENERIC_READ | _SYNCHRONIZE,
    _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE,
    _FILE_OPEN,
    _FILE_SYNCHRONOUS_IO_NONALERT | _FILE_NON_DIRECTORY_FILE,
)
_CREATE_FILE = _RelativeOpen(
    _GENERIC_WRITE | _DELETE | _SYNCHRONIZE,
    # A reader can open the flushed file as soon as the rename publishes it.
    _FILE_SHARE_READ,
    _FILE_CREATE,
    _FILE_SYNCHRONOUS_IO_NONALERT | _FILE_NON_DIRECTORY_FILE,
)


@contextmanager
def _pin_windows_directories(
    path: Path, kernel32: _Kernel32, ntdll: _NTDLL
) -> Generator[_WindowsHandle, None, None]:
    """Keep validated ancestors pinned while opening a child by handle.

    Yields:
        The selected directory handle with its ancestors pinned in place.

    """
    with ExitStack() as stack:
        directory = _open_handle(kernel32, Path(path.anchor), directory=True)
        stack.callback(directory.close)
        for name in path.parts[1:]:
            directory = _open_relative_file(ntdll, kernel32, directory, name, _OPEN_DIRECTORY)
            stack.callback(directory.close)
        yield directory


def retry_windows_sharing(operation: Callable[[], None]) -> None:
    for attempt in range(1, _REPLACE_ATTEMPTS + 1):
        try:
            operation()
        except PermissionError as exc:
            if (
                getattr(exc, "winerror", None) not in _WINDOWS_REPLACE_BUSY
                or attempt == _REPLACE_ATTEMPTS
            ):
                raise
            time.sleep(_REPLACE_RETRY_SECONDS)
        else:
            return


def _nt_error(ntdll: _NTDLL, status: int, operation: str) -> OSError:
    code = cast("int", ntdll.RtlNtStatusToDosError(status))
    return OSError(0, operation, None, code)


def _open_relative_file(
    ntdll: _NTDLL,
    kernel32: _Kernel32,
    directory: _WindowsHandle,
    name: str,
    settings: _RelativeOpen,
) -> _WindowsHandle:
    name_size = len(name.encode("utf-16-le"))
    relative = _UnicodeString(name_size, name_size, name)
    attributes = _ObjectAttributes(
        ctypes.sizeof(_ObjectAttributes),
        directory.value,
        ctypes.pointer(relative),
        _OBJ_DONT_REPARSE,
    )
    file = ctypes.c_void_p()
    status = cast(
        "int",
        ntdll.NtCreateFile(
            ctypes.byref(file),
            settings.access,
            ctypes.byref(attributes),
            ctypes.byref(_IOStatusBlock()),
            None,
            _FILE_ATTRIBUTE_NORMAL,
            settings.sharing,
            settings.disposition,
            settings.options,
            None,
            0,
        ),
    )
    if status < 0 or file.value is None:
        raise _nt_error(ntdll, status, "opening a run artifact")
    return _WindowsHandle(kernel32, file.value)


def open_windows_watch_artifact(path: Path) -> int:
    kernel32 = _kernel32()
    ntdll = _ntdll()
    with _pin_windows_directories(path.parent, kernel32, ntdll) as directory:
        handle = _open_relative_file(ntdll, kernel32, directory, path.name, _READ_FILE)
        try:
            if handle.value is None:
                message = "Windows run artifact handle is closed"
                raise OSError(message)
            open_osfhandle = cast("Callable[[int, int], int]", vars(msvcrt)["open_osfhandle"])
            descriptor = open_osfhandle(handle.value, os.O_RDONLY)
            handle.value = None
            return descriptor
        finally:
            handle.close()


def _write_and_flush(kernel32: _Kernel32, handle: _WindowsHandle, contents: bytes) -> None:
    written = ctypes.c_uint32()
    raw = ctypes.c_void_p(handle.value)
    success = kernel32.WriteFile(raw, contents, len(contents), ctypes.byref(written), None)
    if not success or written.value != len(contents) or not kernel32.FlushFileBuffers(raw):
        raise OSError(0, "writing and flushing a temporary run status", None, _last_error())


def _rename_status_file(ntdll: _NTDLL, handle: _WindowsHandle, name: str) -> None:
    # A simple name and no root handle rename within the opened file's directory.
    spec = _RenameInformation(1, None, len(name.encode("utf-16-le")), name)
    status = cast(
        "int",
        ntdll.NtSetInformationFile(
            ctypes.c_void_p(handle.value),
            ctypes.byref(_IOStatusBlock()),
            ctypes.byref(spec),
            ctypes.sizeof(spec),
            _FILE_RENAME_INFORMATION,
        ),
    )
    if status < 0:
        raise _nt_error(ntdll, status, "replacing run status")


def _discard_temporary_status(ntdll: _NTDLL, handle: _WindowsHandle) -> None:
    delete = ctypes.c_ubyte(1)
    ntdll.NtSetInformationFile(
        ctypes.c_void_p(handle.value),
        ctypes.byref(_IOStatusBlock()),
        ctypes.byref(delete),
        ctypes.sizeof(delete),
        _FILE_DISPOSITION_INFORMATION,
    )


def replace_windows_status(path: Path, contents: str) -> None:
    """Publish status using the open run directory and temporary file handles."""
    kernel32 = _kernel32()
    ntdll = _ntdll()
    temporary = f".{path.name}.{uuid.uuid4().hex}.tmp"
    with _pin_windows_directories(path.parent, kernel32, ntdll) as directory:
        handle = _open_relative_file(ntdll, kernel32, directory, temporary, _CREATE_FILE)
        try:
            _write_and_flush(kernel32, handle, contents.encode("utf-8"))
            retry_windows_sharing(lambda: _rename_status_file(ntdll, handle, path.name))
        finally:
            # The rename may have completed even if a Python interrupt followed it.
            try:
                with suppress(OSError):
                    if Path(_final_path(kernel32, handle, preserve_case=True)).name == temporary:
                        _discard_temporary_status(ntdll, handle)
            finally:
                handle.close()


def _is_child(parent: str, child: str) -> bool:
    try:
        return os.path.commonpath([parent, child]) == parent
    except ValueError:
        return False


def _validate_handle(
    kernel32: _Kernel32,
    handle: _WindowsHandle,
    *,
    directory: bool,
    parent_path: str | None,
    provider_label: str,
) -> str:
    attributes = _attributes(kernel32, handle)
    is_directory = bool(attributes & _FILE_ATTRIBUTE_DIRECTORY)
    if attributes & _FILE_ATTRIBUTE_REPARSE_POINT or is_directory != directory:
        kind = "directory" if directory else "transcript"
        raise RuntimeError(f"{provider_label} session {kind} is not a regular {kind}")
    final_path = _final_path(kernel32, handle)
    if parent_path is not None and not _is_child(parent_path, final_path):
        raise RuntimeError(f"{provider_label} session transcript escaped the session root")
    return final_path


def open_windows_transcript(
    root: Path,
    session_name: str,
    provider_label: str,
) -> tuple[int, os.stat_result]:
    """Open one transcript without following reparse points or path swaps."""
    if os.name != "nt":
        raise OSError("Windows transcript opener used on another platform")

    kernel32 = _kernel32()
    root_handle = _open_handle(kernel32, root, directory=True)
    session_handle: _WindowsHandle | None = None
    file_handle: _WindowsHandle | None = None
    try:
        root_path = _validate_handle(
            kernel32,
            root_handle,
            directory=True,
            parent_path=None,
            provider_label=provider_label,
        )
        session_handle = _open_handle(
            kernel32,
            root / session_name,
            directory=True,
        )
        session_path = _validate_handle(
            kernel32,
            session_handle,
            directory=True,
            parent_path=root_path,
            provider_label=provider_label,
        )
        file_handle = _open_handle(
            kernel32,
            root / session_name / "events.jsonl",
            directory=False,
        )
        _validate_handle(
            kernel32,
            file_handle,
            directory=False,
            parent_path=session_path,
            provider_label=provider_label,
        )
        if file_handle.value is None:
            message = "Windows transcript handle is closed"
            raise OSError(message)
        open_osfhandle = cast(
            "Callable[[int, int], int]",
            vars(msvcrt)["open_osfhandle"],
        )
        descriptor = open_osfhandle(file_handle.value, os.O_RDONLY)
        file_handle.value = None
        try:
            metadata = os.fstat(descriptor)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor, metadata
    finally:
        if file_handle is not None:
            file_handle.close()
        if session_handle is not None:
            session_handle.close()
        root_handle.close()
