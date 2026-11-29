"""Windows desktop adapter with observed Explorer selection and Notepad window."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path


_EXPLORER_SELECTION = r"""
$ErrorActionPreference = 'Stop'
$target = [System.IO.Path]::GetFullPath($env:AI01_SOURCE_PATH)
$folder = [System.IO.Path]::GetDirectoryName($target)
$name = [System.IO.Path]::GetFileName($target)
$stem = [System.IO.Path]::GetFileNameWithoutExtension($target)
Add-Type -AssemblyName UIAutomationClient
$root = [System.Windows.Automation.AutomationElement]::RootElement
$windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($window in $windows) {
    if ($window.Current.ClassName -ne 'CabinetWClass') { continue }
    $items = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $addressMatches = $false
    $selectionMatches = $false
    foreach ($item in $items) {
        if ([string]::Equals($item.Current.Name, "Address: $folder", [StringComparison]::OrdinalIgnoreCase)) {
            $addressMatches = $true
        }
        if ($item.Current.ControlType -eq [System.Windows.Automation.ControlType]::ListItem -and
            ([string]::Equals($item.Current.Name, $name, [StringComparison]::OrdinalIgnoreCase) -or
             [string]::Equals($item.Current.Name, $stem, [StringComparison]::OrdinalIgnoreCase))) {
            $selected = $item.GetCurrentPropertyValue([System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty)
            if ($selected -eq $true) { $selectionMatches = $true }
        }
    }
    if ($addressMatches -and $selectionMatches) { Write-Output $target; exit 0 }
}
exit 1
"""


def _windows() -> list[tuple[int, str]]:
    windows: list[tuple[int, str]] = []
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def collect(handle, _):
        if user32.IsWindowVisible(handle):
            length = user32.GetWindowTextLengthW(handle)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(handle, buffer, length + 1)
                windows.append((handle, buffer.value))
        return True

    callback = callback_type(collect)
    user32.EnumWindows(callback, 0)
    return windows


class WindowsDesktop:
    """Launch apps by path and gate progress on observed live app state."""

    def __init__(self, timeout: float = 15.0):
        if sys.platform != "win32":
            raise RuntimeError("Windows desktop adapter requires Windows.")
        self.timeout = timeout

    def show_source(self, path: Path) -> None:
        path = Path(path).resolve()
        if not path.is_file():
            raise RuntimeError(f"Source disappeared: {path}")
        subprocess.Popen(["explorer.exe", "/select," + str(path)])
        deadline = time.monotonic() + self.timeout
        environment = os.environ.copy()
        environment["AI01_SOURCE_PATH"] = str(path)
        while time.monotonic() < deadline:
            try:
                observation = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _EXPLORER_SELECTION],
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=min(10, max(2, deadline - time.monotonic())),
                    check=False,
                )
            except subprocess.TimeoutExpired:
                continue
            if observation.returncode == 0 and observation.stdout.strip().casefold() == str(path).casefold():
                return
            time.sleep(0.4)
        raise RuntimeError(f"Explorer selection was not observed for {path.name}; stopped before Notepad.")

    def _open_draft(self, path: Path) -> int:
        path = Path(path).resolve()
        if not path.is_file():
            raise RuntimeError(f"Draft disappeared: {path}")
        process = subprocess.Popen(["notepad.exe", str(path)])
        user32 = ctypes.windll.user32
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            for handle, title in _windows():
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
                if pid.value == process.pid and path.stem.casefold() in title.casefold() and "notepad" in title.casefold():
                    return handle
            time.sleep(0.2)
        raise RuntimeError(f"Notepad draft window was not observed for {path.name}.")

    def write_draft(self, path: Path, content: str) -> None:
        """Set the observed Notepad edit control, save through its UI, verify disk state."""
        path = Path(path).resolve()
        if path.stat().st_size != 0:
            raise RuntimeError("Refusing to modify a nonempty draft through Notepad.")
        handle = self._open_draft(path)
        user32 = ctypes.windll.user32
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND
        edit = user32.FindWindowExW(handle, None, "Edit", None)
        if not edit:
            raise RuntimeError("Notepad's editable control was not observed; no blind keyboard input was sent.")
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        for character in content:
            key = 13 if character == "\n" else ord(character)
            user32.SendMessageW(edit, 0x102, key, 1)  # WM_CHAR to observed Edit control
        user32.GetMenu.argtypes = [wintypes.HWND]
        user32.GetMenu.restype = wintypes.HMENU
        user32.GetSubMenu.argtypes = [wintypes.HMENU, ctypes.c_int]
        user32.GetSubMenu.restype = wintypes.HMENU
        user32.GetMenuItemCount.argtypes = [wintypes.HMENU]
        user32.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
        menu = user32.GetSubMenu(user32.GetMenu(handle), 0)
        save_id = None
        for index in range(user32.GetMenuItemCount(menu)):
            label = ctypes.create_unicode_buffer(100)
            user32.GetMenuStringW(menu, index, label, 100, 0x400)
            if label.value.split("\t")[0].replace("&", "").strip().casefold() == "save":
                save_id = user32.GetMenuItemID(menu, index)
                break
        if save_id is None or save_id < 0:
            raise RuntimeError("Notepad Save command was not found in its File menu.")
        user32.SendMessageW(handle, 0x111, save_id, 0)
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if path.read_text(encoding="utf-8") == content:
                return
            time.sleep(0.2)
        raise RuntimeError("Notepad Save was not observed on disk.")
