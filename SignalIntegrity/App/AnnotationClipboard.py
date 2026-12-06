"""Native image clipboard access for schematic annotations.

Windows publishes alpha-preserving PNG and opaque CF_DIB; Linux uses PNG via
wl-clipboard or xclip. Failures raise ClipboardError. A failed Windows copy
may replace the previous clipboard contents.
"""

# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.
# Copyright (c) 2021-2025 Nubis Communications, Inc.
# Copyright (c) 2026 Ciena, Inc.
# All rights reserved worldwide.
#
# This file is part of SignalIntegrity.
#
# SignalIntegrity is free software: You can redistribute it and/or modify it under the terms
# of the GNU General Public License as published by the Free Software Foundation, either
# version 3 of the License, or any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
# without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this program.
# If not, see <https://www.gnu.org/licenses/>

from __future__ import absolute_import

import ctypes
from ctypes import wintypes
from contextlib import contextmanager
from io import BytesIO
import os
import shutil
import subprocess
import sys

from PIL import BmpImagePlugin, Image


class ClipboardError(RuntimeError):
    """The clipboard operation failed."""


class ClipboardUnavailableError(ClipboardError):
    """No supported clipboard backend is available."""


_TIMEOUT = 5
_CF_DIB = 8
_GMEM_MOVEABLE = 2


def _encode(image, format_name):
    stream = BytesIO()
    image.save(stream, format=format_name)
    return stream.getvalue()


def _png(image):
    if "A" in image.getbands() or image.info.get("transparency") is not None:
        image = image.convert("RGBA")
    else:
        image = image.convert("RGB")
    return _encode(image, "PNG")


def _decode(data, dib=False):
    try:
        stream = BytesIO(data)
        image = BmpImagePlugin.DibImageFile(stream) if dib else Image.open(stream)
        image.load()
        return image
    except (OSError,ValueError,TypeError,SyntaxError,Image.DecompressionBombError) as exc:
        raise ClipboardError("Cannot decode clipboard image: {}".format(exc))


def _linux_backend():
    if os.environ.get("WAYLAND_DISPLAY"):
        copy = shutil.which("wl-copy")
        paste = shutil.which("wl-paste")
        if copy and paste:
            return "wayland", copy, paste
    if os.environ.get("DISPLAY"):
        xclip = shutil.which("xclip")
        if xclip:
            return "x11", xclip, xclip
    raise ClipboardUnavailableError(
        "No Linux image clipboard backend: start a Wayland session and install "
        "wl-copy and wl-paste (wl-clipboard), or start an X11 session and install xclip."
    )


def _run(command, data=None, capture=True):
    try:
        result = subprocess.run(
            command, input=data, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            stderr=subprocess.PIPE if capture else subprocess.DEVNULL, timeout=_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ClipboardError("Clipboard command timed out: {}".format(command[0]))
    except OSError as exc:
        raise ClipboardUnavailableError(
            "Cannot run clipboard command {}: {}".format(command[0], exc))
    return result


def _command_error(command, result):
    detail = (result.stderr or b"").decode("utf-8", "replace").strip()
    raise ClipboardError("Clipboard command {} failed (exit {}): {}".format(
        command[0], result.returncode, detail or "check the display session and clipboard utility"))


def _copy_linux(image):
    backend, copy, unused = _linux_backend()
    data = _png(image)
    command = ([copy, "--type", "image/png"] if backend == "wayland" else
               [copy, "-selection", "clipboard", "-t", "image/png", "-i"])
    # Clipboard owners can fork and retain output descriptors; do not capture
    # those descriptors on copy or subprocess.run could wait for the owner.
    result = _run(command, data, capture=False)
    if result.returncode:
        _command_error(command, result)


def _paste_linux():
    backend, unused, paste = _linux_backend()
    command = ([paste, "--list-types"] if backend == "wayland" else
               [paste, "-selection", "clipboard", "-t", "TARGETS", "-o"])
    result = _run(command)
    if result.returncode:
        error = (result.stderr or b"").decode("utf-8", "replace").lower()
        if ((backend == "wayland" and "no selection" in error) or
                (backend == "x11" and "target targets not available" in error)):
            return None
        _command_error(command, result)
    if b"image/png" not in result.stdout.split():
        return None
    command = ([paste, "--type", "image/png"] if backend == "wayland" else
               [paste, "-selection", "clipboard", "-t", "image/png", "-o"])
    result = _run(command)
    if result.returncode:
        _command_error(command, result)
    return _decode(result.stdout)


def _windows_api():
    try:
        user = ctypes.WinDLL("user32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    except (AttributeError, OSError) as exc:
        raise ClipboardUnavailableError("Windows clipboard API unavailable: {}".format(exc))
    signatures = (
        (user.OpenClipboard, [wintypes.HWND], wintypes.BOOL),
        (user.CloseClipboard, [], wintypes.BOOL),
        (user.CreateWindowExW, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p],
         wintypes.HWND),
        (user.DestroyWindow, [wintypes.HWND], wintypes.BOOL),
        (user.EmptyClipboard, [], wintypes.BOOL),
        (user.IsClipboardFormatAvailable, [wintypes.UINT], wintypes.BOOL),
        (user.RegisterClipboardFormatW, [wintypes.LPCWSTR], wintypes.UINT),
        (user.GetClipboardData, [wintypes.UINT], wintypes.HANDLE),
        (user.SetClipboardData, [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE),
        (kernel.GlobalAlloc, [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL),
        (kernel.GlobalLock, [wintypes.HGLOBAL], ctypes.c_void_p),
        (kernel.GlobalUnlock, [wintypes.HGLOBAL], wintypes.BOOL),
        (kernel.GlobalSize, [wintypes.HGLOBAL], ctypes.c_size_t),
        (kernel.GlobalFree, [wintypes.HGLOBAL], wintypes.HGLOBAL),
    )
    for function, args, result in signatures:
        function.argtypes = args
        function.restype = result
    return user, kernel


def _win_error(operation):
    code = ctypes.get_last_error()
    detail = ctypes.FormatError(code).strip() if code else "unknown Windows error"
    return ClipboardError("{} failed: {} (error {}). Close other clipboard "
                          "applications and try again.".format(operation, detail, code))


def _win_format(user):
    result = user.RegisterClipboardFormatW("PNG")
    if not result:
        raise _win_error("RegisterClipboardFormatW")
    return result


@contextmanager
def _win_open(user, writing=False):
    # EmptyClipboard requires a non-NULL owner for subsequent SetClipboardData.
    window = None
    if writing:
        window = user.CreateWindowExW(0, "STATIC", "", 0, 0, 0, 0, 0,
                                      None, None, None, None)
        if not window:
            raise _win_error("CreateWindowExW")
    try:
        if not user.OpenClipboard(window):
            raise _win_error("OpenClipboard")
        try:
            yield
        finally:
            failed = not user.CloseClipboard()
            if failed and sys.exc_info()[0] is None:
                raise _win_error("CloseClipboard")
    finally:
        if window:
            failed = not user.DestroyWindow(window)
            if failed and sys.exc_info()[0] is None:
                raise _win_error("DestroyWindow")


def _win_put(user, kernel, format_id, data):
    handle = kernel.GlobalAlloc(_GMEM_MOVEABLE, len(data))
    if not handle:
        raise _win_error("GlobalAlloc")
    try:
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            raise _win_error("GlobalLock")
        try:
            ctypes.memmove(pointer, data, len(data))
        finally:
            _win_unlock(kernel, handle)
        if not user.SetClipboardData(format_id, handle):
            raise _win_error("SetClipboardData")
        handle = None  # Ownership has passed to the clipboard.
    finally:
        if handle:
            kernel.GlobalFree(handle)


def _win_get(user, kernel, format_id):
    handle = user.GetClipboardData(format_id)
    if not handle:
        raise _win_error("GetClipboardData")
    size = kernel.GlobalSize(handle)
    if not size:
        raise _win_error("GlobalSize")
    pointer = kernel.GlobalLock(handle)
    if not pointer:
        raise _win_error("GlobalLock")
    try:
        return ctypes.string_at(pointer, size)
    finally:
        _win_unlock(kernel, handle)


def _win_unlock(kernel, handle):
    ctypes.set_last_error(0)
    if not kernel.GlobalUnlock(handle) and ctypes.get_last_error():
        raise _win_error("GlobalUnlock")


def _copy_windows(image):
    png = _png(image)
    dib = _encode(image.convert("RGB"), "BMP")[14:]
    user, kernel = _windows_api()
    png_format = _win_format(user)
    with _win_open(user, writing=True):
        if not user.EmptyClipboard():
            raise _win_error("EmptyClipboard")
        _win_put(user, kernel, _CF_DIB, dib)
        _win_put(user, kernel, png_format, png)


def _paste_windows():
    user, kernel = _windows_api()
    png_format = _win_format(user)
    with _win_open(user):
        if user.IsClipboardFormatAvailable(png_format):
            return _decode(_win_get(user, kernel, png_format))
        if user.IsClipboardFormatAvailable(_CF_DIB):
            return _decode(_win_get(user, kernel, _CF_DIB), dib=True)
        return None


def CopyImage(image):
    """Copy a Pillow Image to the native clipboard, or raise ClipboardError."""
    if not isinstance(image, Image.Image):
        raise TypeError("CopyImage expects a Pillow Image")
    if sys.platform == "win32":
        _copy_windows(image)
    elif sys.platform.startswith("linux"):
        _copy_linux(image)
    else:
        raise ClipboardUnavailableError("Image clipboard is supported only on Windows and Linux.")


def PasteImage():
    """Return a Pillow Image, None if no supported image, or raise ClipboardError."""
    if sys.platform == "win32":
        return _paste_windows()
    if sys.platform.startswith("linux"):
        return _paste_linux()
    raise ClipboardUnavailableError("Image clipboard is supported only on Windows and Linux.")
