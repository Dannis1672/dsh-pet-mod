"""Read visible Win32 frame rectangles in front-to-back order. No captions or pixels."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
WS_EX_TOOLWINDOW = 0x80
WS_EX_NOACTIVATE = 0x08000000

_CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user = ctypes.WinDLL("user32.dll", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi.dll", use_last_error=True)
_user.EnumWindows.argtypes = [_CALLBACK, wintypes.LPARAM]
_user.EnumWindows.restype = wintypes.BOOL
_user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user.GetWindowThreadProcessId.restype = wintypes.DWORD
_user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user.GetWindowLongW.restype = wintypes.LONG
_user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user.GetWindowRect.restype = wintypes.BOOL
_user.IsWindowVisible.argtypes = [wintypes.HWND]
_user.IsWindowVisible.restype = wintypes.BOOL
_user.IsIconic.argtypes = [wintypes.HWND]
_user.IsIconic.restype = wintypes.BOOL
_user.GetShellWindow.restype = wintypes.HWND
_dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_dwm.DwmGetWindowAttribute.restype = wintypes.LONG


def visible_frames():
    """Only ordinary application windows can support a pet. Ignore our own overlays."""
    result = []
    pid = os.getpid()
    shell = _user.GetShellWindow()
    owner, cloaked, rect = wintypes.DWORD(), wintypes.DWORD(), wintypes.RECT()

    @_CALLBACK
    def visit(hwnd, _):
        if hwnd == shell or not _user.IsWindowVisible(hwnd) or _user.IsIconic(hwnd):
            return True
        if not _user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner)) or owner.value == pid:
            return True
        style = _user.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if style & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE):
            return True
        if (
            _dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            == 0
            and cloaked.value
        ):
            return True
        if _dwm.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
        ) != 0 and not _user.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        if rect.right > rect.left and rect.bottom > rect.top:
            result.append((hwnd, rect.left, rect.top, rect.right, rect.bottom))
        return True

    if not _user.EnumWindows(visit, 0):
        return ()
    return tuple(result)
