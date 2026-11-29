"""The icon in Windows' notification area (beside the clock) while Sourcerer is in the background.

A Sourcerer that starts with Windows (autostart.py) opens no window, so without a sign of life it is invisible: nothing to open, nothing to quit. The icon is that
sign, as every program that starts with the computer has one: a click (or *Open Sourcerer*) shows Sourcerer in a window -- server.come_forward, the same thing a second
start asks for -- and *Quit Sourcerer* ends it. server.tray_follow decides when it is there (Sourcerer runs without a window, or "Run in the background when Windows
starts" is on and the window's close would leave it running); it goes with the process.

Windows only, plain ctypes: nothing to install, and the window icon of desktop.py is made the same way. The message loop runs in a thread of its own with a hidden
window that receives the icon's clicks; `TaskbarCreated` -- Explorer restarted, or was not ready when Sourcerer started with the login -- puts the icon back. Best
effort: an icon that cannot be made is a line in the log, never a failed start. The calls have libraries of their own (WinDLL), never `ctypes.windll.user32`: that is
one object for the whole process, and an `argtypes` set on it broke pywebview's own window moves (desktop._custom_frame).
"""
import logging
import sys
import threading
import time
import types

from . import config

log = logging.getLogger(__name__)

CLASS = "SourcererTray"
WM_NULL, WM_DESTROY, WM_CLOSE, WM_APP = 0x0000, 0x0002, 0x0010, 0x8000
WM_LBUTTONUP, WM_RBUTTONUP = 0x0202, 0x0205
NIM_ADD, NIM_DELETE = 0, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
MF_STRING, MF_SEPARATOR = 0, 0x800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x0002, 0x0080, 0x0100
IMAGE_ICON, LR_LOADFROMFILE, SM_CXSMICON = 1, 0x10, 49
OPEN, QUIT = 1, 2                          # the menu's commands
ACTION_GAP = 1.5                           # seconds: a second click this soon after the first does nothing (a double-click)

_lock = threading.Lock()
_current = []                              # the one icon this process has (a list: no `global`)
_apis = []


def supported():
    return sys.platform == "win32"


def start(on_open, on_quit, tip="Sourcerer"):
    """Show the icon; asked again while it is there it does nothing. on_open runs when it is clicked or the menu says Open, on_quit for Quit (each in a thread of
    its own: the message loop never waits for the page or the window). Returns whether the icon is there."""
    if not supported():
        return False
    with _lock:
        if _current and _current[0].alive():
            return _current[0].added
        tray = _Tray(on_open, on_quit, tip)
        _current[:] = [tray]
        return tray.start()


def stop():
    """Take the icon away. A process that just ends leaves a ghost of it in the notification area until the pointer passes over it."""
    with _lock:
        tray = _current.pop() if _current else None
    if tray is not None:
        tray.stop()


def _api():
    """The Win32 calls with their prototypes (Windows only; built once)."""
    if _apis:
        return _apis[0]
    import ctypes
    from ctypes import wintypes
    user32, shell32, kernel32 = (ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "shell32", "kernel32"))
    wndproc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class NotifyIconData(ctypes.Structure):               # NOTIFYICONDATAW, as of Vista
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HANDLE), ("szTip", wintypes.WCHAR * 128),
                    ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                    ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", wintypes.HANDLE)]

    class WindowClass(ctypes.Structure):                  # WNDCLASSW
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", wndproc), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HANDLE), ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    def proto(fn, restype, *argtypes):
        fn.restype, fn.argtypes = restype, list(argtypes)
        return fn
    W, U, H = wintypes, ctypes, wintypes.HANDLE
    api = types.SimpleNamespace(
        ctypes=ctypes, wintypes=wintypes, WNDPROC=wndproc, WindowClass=WindowClass, NotifyIconData=NotifyIconData,
        RegisterClass=proto(user32.RegisterClassW, W.ATOM, U.POINTER(WindowClass)),
        UnregisterClass=proto(user32.UnregisterClassW, W.BOOL, W.LPCWSTR, H),
        CreateWindow=proto(user32.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, U.c_int, U.c_int, U.c_int, U.c_int, W.HWND, H, H, W.LPVOID),
        DefWindowProc=proto(user32.DefWindowProcW, U.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM),
        PostMessage=proto(user32.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM),
        PostQuitMessage=proto(user32.PostQuitMessage, None, U.c_int),
        GetMessage=proto(user32.GetMessageW, U.c_int, U.POINTER(W.MSG), W.HWND, W.UINT, W.UINT),
        TranslateMessage=proto(user32.TranslateMessage, W.BOOL, U.POINTER(W.MSG)),
        DispatchMessage=proto(user32.DispatchMessageW, U.c_ssize_t, U.POINTER(W.MSG)),
        RegisterWindowMessage=proto(user32.RegisterWindowMessageW, W.UINT, W.LPCWSTR),
        LoadImage=proto(user32.LoadImageW, H, H, W.LPCWSTR, W.UINT, U.c_int, U.c_int, W.UINT),
        DestroyIcon=proto(user32.DestroyIcon, W.BOOL, H),
        GetSystemMetrics=proto(user32.GetSystemMetrics, U.c_int, U.c_int),
        CreatePopupMenu=proto(user32.CreatePopupMenu, H),
        AppendMenu=proto(user32.AppendMenuW, W.BOOL, H, W.UINT, U.c_size_t, W.LPCWSTR),
        SetMenuDefaultItem=proto(user32.SetMenuDefaultItem, W.BOOL, H, W.UINT, W.UINT),
        TrackPopupMenu=proto(user32.TrackPopupMenu, W.BOOL, H, W.UINT, U.c_int, U.c_int, U.c_int, W.HWND, W.LPVOID),
        DestroyMenu=proto(user32.DestroyMenu, W.BOOL, H),
        GetCursorPos=proto(user32.GetCursorPos, W.BOOL, U.POINTER(W.POINT)),
        SetForegroundWindow=proto(user32.SetForegroundWindow, W.BOOL, W.HWND),
        NotifyIcon=proto(shell32.Shell_NotifyIconW, W.BOOL, W.DWORD, U.POINTER(NotifyIconData)),
        GetModuleHandle=proto(kernel32.GetModuleHandleW, H, W.LPCWSTR),
    )
    _apis.append(api)
    return api


class _Tray:
    def __init__(self, on_open, on_quit, tip):
        self.on_open, self.on_quit, self.tip = on_open, on_quit, tip[:120]
        self.hwnd = self.icon = self.proc = None
        self.created = 0                                  # the registered message "TaskbarCreated"
        self.added = False                                # the icon is in the notification area now
        self.result = False                               # ... and whether it was when the thread was ready (what start() answers)
        self.ready = threading.Event()
        self._last = -ACTION_GAP                          # when the last click's action ran (time.monotonic)
        self.thread = threading.Thread(target=self._run, daemon=True, name="tray")

    def alive(self):
        return self.thread.is_alive()

    def start(self):
        self.thread.start()
        self.ready.wait(5)
        return self.result

    def stop(self):
        hwnd = self.hwnd
        if hwnd:
            try:
                _api().PostMessage(hwnd, WM_CLOSE, 0, 0)       # the window's end deletes the icon (WM_DESTROY) and leaves the message loop
            except Exception:
                log.exception("tray icon")
        if self.thread.is_alive() and self.thread is not threading.current_thread():
            self.thread.join(1.5)

    # ---- the thread ------------------------------------------------------------------------

    def _run(self):
        api = instance = None
        try:
            api = _api()
            instance = api.GetModuleHandle(None)
            self.created = api.RegisterWindowMessage("TaskbarCreated")
            self.proc = api.WNDPROC(self._wndproc)             # (kept: the callback must outlive the window)
            window = api.WindowClass()
            window.lpfnWndProc, window.hInstance, window.lpszClassName = self.proc, instance, CLASS
            if not api.RegisterClass(api.ctypes.byref(window)):
                raise OSError("the window class was not made (%s)" % api.ctypes.get_last_error())
            self.icon = self._load_icon(api)
            self.hwnd = api.CreateWindow(0, CLASS, "Sourcerer", 0, 0, 0, 0, 0, None, None, instance, None)   # (never shown; a top-level window gets TaskbarCreated)
            if not self.hwnd:
                raise OSError("the window was not made (%s)" % api.ctypes.get_last_error())
            self.added = self.result = self._add(api)
            self.ready.set()
            message = api.wintypes.MSG()
            while api.GetMessage(api.ctypes.byref(message), None, 0, 0) > 0:
                api.TranslateMessage(api.ctypes.byref(message))
                api.DispatchMessage(api.ctypes.byref(message))
        except Exception:
            log.exception("tray icon")
        finally:
            self.added = False
            self.hwnd = None
            self.ready.set()
            if api is not None:
                try:
                    if self.icon:
                        api.DestroyIcon(self.icon)
                    api.UnregisterClass(CLASS, instance)
                except Exception:
                    pass

    def _load_icon(self, api):
        # 32 px at least: the notification area scales an icon down to its size (a small one asked before the process is DPI-aware would be scaled up on a big screen)
        size = max(api.GetSystemMetrics(SM_CXSMICON), 32)
        icon = api.LoadImage(None, str(config.STATIC / "favicon.ico"), IMAGE_ICON, size, size, LR_LOADFROMFILE)
        if not icon:
            raise OSError("the icon file could not be loaded (%s)" % api.ctypes.get_last_error())
        return icon

    def _data(self, api, flags):
        data = api.NotifyIconData()
        data.cbSize = api.ctypes.sizeof(data)
        data.hWnd, data.uID, data.uFlags = self.hwnd, 1, flags
        return data

    def _add(self, api):
        data = self._data(api, NIF_MESSAGE | NIF_ICON | NIF_TIP)
        data.uCallbackMessage, data.hIcon, data.szTip = WM_APP + 1, self.icon, self.tip
        if api.NotifyIcon(NIM_ADD, api.ctypes.byref(data)):
            log.info("tray icon: in the notification area")
            return True
        log.info("tray icon: Windows would not take it (error %s); it is tried again when the taskbar comes back", api.ctypes.get_last_error())
        return False

    def _wndproc(self, hwnd, message, wparam, lparam):
        api = _api()
        try:
            if message == WM_APP + 1:                          # the icon: lparam is the mouse message
                event = lparam & 0xFFFF
                if event == WM_LBUTTONUP:
                    self._later(self.on_open)
                elif event == WM_RBUTTONUP:
                    self._menu(api, hwnd)
                return 0
            if self.created and message == self.created:       # Explorer restarted (or came after us): its notification area is new
                self.added = self._add(api)
                return 0
            if message == WM_DESTROY:
                api.NotifyIcon(NIM_DELETE, api.ctypes.byref(self._data(api, 0)))
                api.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("tray icon")
        return api.DefWindowProc(hwnd, message, wparam, lparam)

    def _menu(self, api, hwnd):
        menu = api.CreatePopupMenu()
        if not menu:
            return
        chosen = 0
        try:
            api.AppendMenu(menu, MF_STRING, OPEN, "Open Sourcerer")
            api.AppendMenu(menu, MF_SEPARATOR, 0, None)
            api.AppendMenu(menu, MF_STRING, QUIT, "Quit Sourcerer")
            api.SetMenuDefaultItem(menu, OPEN, 0)              # the bold one: what a click does
            point = api.wintypes.POINT()
            api.GetCursorPos(api.ctypes.byref(point))
            api.SetForegroundWindow(hwnd)                      # without it the menu stays when the user clicks elsewhere
            chosen = api.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, point.x, point.y, 0, hwnd, None)
            api.PostMessage(hwnd, WM_NULL, 0, 0)               # (what the documentation asks for after TrackPopupMenu on a notification icon)
        finally:
            api.DestroyMenu(menu)
        if chosen == OPEN:
            self._later(self.on_open)
        elif chosen == QUIT:
            self._later(self.on_quit)

    def _later(self, action):
        """Run what a click chose in a thread of its own, once: a double-click sends the click twice, and a second hand-over would start a second Sourcerer."""
        now = time.monotonic()
        if now - self._last < ACTION_GAP:
            return
        self._last = now

        def run():
            try:
                action()
            except Exception:
                log.exception("tray icon")
        threading.Thread(target=run, daemon=True, name="tray-action").start()
