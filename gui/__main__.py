"""VM-Harness GUI — single-instance, self-managing, crash-proof entry point."""

from __future__ import annotations

import os
import sys
import signal
import atexit
import logging
import logging.handlers
import argparse
import time
from pathlib import Path

# ═══════════════════════════════════════════════════════════════════════════════
# Debug logging — resolved relative to the project, not a hardcoded machine path
# ═══════════════════════════════════════════════════════════════════════════════
_debug_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
_debug_path = os.path.join(_debug_dir, "debug.log")
os.makedirs(_debug_dir, exist_ok=True)

def _log_debug(msg: str):
    try:
        with open(_debug_path, 'a') as _f:
            _f.write(f"PID {os.getpid()}: {msg}\n")
    except Exception:
        pass

_log_debug(f"LOADED v2, file={__file__}")

# ═══════════════════════════════════════════════════════════════════════════════
# CRITICAL: Suppress ALL CLI console windows on Windows
# ═══════════════════════════════════════════════════════════════════════════════
if sys.platform == "win32":
    _CREATE_NO_WINDOW = 0x08000000
    _SW_HIDE = 0
    
    import subprocess
    
    _orig_popen_init = subprocess.Popen.__init__
    def _popen_init_noconsole(self, *args, **kwargs):
        if "creationflags" not in kwargs:
            kwargs["creationflags"] = _CREATE_NO_WINDOW
        if "startupinfo" not in kwargs:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = _SW_HIDE
            kwargs["startupinfo"] = si
        return _orig_popen_init(self, *args, **kwargs)
    subprocess.Popen.__init__ = _popen_init_noconsole
    
    _orig_run = subprocess.run
    def _run_noconsole(*args, **kwargs):
        if "creationflags" not in kwargs:
            kwargs["creationflags"] = _CREATE_NO_WINDOW
        if "startupinfo" not in kwargs:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = _SW_HIDE
            kwargs["startupinfo"] = si
        return _orig_run(*args, **kwargs)
    subprocess.run = _run_noconsole

# ═══════════════════════════════════════════════════════════════════════════════
# Logging
# ═══════════════════════════════════════════════════════════════════════════════
script_dir = os.path.dirname(os.path.abspath(__file__))
project_dir = os.path.dirname(script_dir)
log_dir = os.path.join(project_dir, "logs")
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.handlers.RotatingFileHandler(
            os.path.join(log_dir, "vmharness.log"),
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
            encoding="utf-8",
        ),
    ],
)
logger = logging.getLogger("vmharness.gui")

# ── Structured tracing (structlog if available) ───────────────────────────────
try:
    import structlog
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )
    trace = structlog.get_logger("vmharness.trace")
except ImportError:
    trace = logger  # fallback to standard logger

# ═══════════════════════════════════════════════════════════════════════════════
# Single-instance lock — kernel32 named mutex (Windows) + file fallback
# ═══════════════════════════════════════════════════════════════════════════════
# A named mutex is auto-released by the kernel when the process dies (even on
# SIGKILL), so it cannot go stale the way a lock file can. The file lock below
# is kept only as a fallback for non-Windows platforms.

_MUTEX_NAME = "Global\\VMHarnessSingleInstanceMutex"
_LOCK_DIR = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'VM-Harness')
_LOCK_FILE = os.path.join(_LOCK_DIR, 'instance.lock')

_mutex_handle = None  # Held for the process lifetime so the OS releases it


def _is_pid_running(pid: int) -> bool:
    """Check if a Windows process with given PID is alive."""
    import ctypes
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


def _activate_existing_window() -> bool:
    """Bring an already-running VM-Harness window to the foreground.

    Best-effort: finds the main window by class/title and restores it.
    Returns True if a window was found and activated.
    """
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        FindWindowW = user32.FindWindowW
        FindWindowW.restype = wintypes.HWND
        FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]

        # Qt registers frameless windows under the Qt5152QWindowIcon class,
        # so match by title only (class name varies by Qt version).
        hwnd = FindWindowW(None, "VM-Harness")
        if not hwnd:
            return False

        SW_RESTORE = 9
        ShowWindow = user32.ShowWindow
        ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        ShowWindow(hwnd, SW_RESTORE)

        # SetForegroundWindow can fail silently if we don't own the foreground;
        # attach to the foreground thread first (the standard workaround).
        try:
            kernel32 = ctypes.windll.kernel32
            GetCurrentThreadId = kernel32.GetCurrentThreadId
            GetWindowThreadProcessId = user32.GetWindowThreadProcessId
            GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            foreground = user32.GetForegroundWindow()
            fg_pid = wintypes.DWORD()
            fg_thread = GetWindowThreadProcessId(foreground, ctypes.byref(fg_pid))
            my_thread = GetCurrentThreadId()
            if fg_thread != my_thread:
                AttachThreadInput = user32.AttachThreadInput
                AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
                AttachThreadInput(fg_thread, my_thread, True)
                user32.SetForegroundWindow(hwnd)
                AttachThreadInput(fg_thread, my_thread, False)
            else:
                user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _acquire_single_instance() -> bool:
    """Acquire the single-instance lock.

    Primary mechanism (Windows): a kernel32 named mutex. Windows releases it
    automatically when the process exits, so there is no stale-lock race.
    Fallback (non-Windows, or if the mutex cannot be created): a lock file
    with a PID liveness check.
    """
    global _mutex_handle

    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            # use_last_error=True makes ctypes capture the real GetLastError,
            # which a plain windll handle does NOT do — without it,
            # ERROR_ALREADY_EXISTS is silently lost and cross-instance
            # blocking fails.
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            CreateMutexW = kernel32.CreateMutexW
            CreateMutexW.restype = wintypes.HANDLE
            CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            GetLastError = kernel32.GetLastError
            GetLastError.restype = wintypes.DWORD

            handle = CreateMutexW(None, True, _MUTEX_NAME)
            last_error = GetLastError()
            ERROR_ALREADY_EXISTS = 183

            if not handle:
                _log_debug(f"CreateMutexW failed (error {last_error}) — falling back to file lock")
            elif last_error == ERROR_ALREADY_EXISTS:
                # Another live instance (a different process) holds the mutex.
                _log_debug("Mutex already held — another instance is running")
                _activate_existing_window()
                return False
            else:
                _mutex_handle = handle  # Hold for process lifetime
                _log_debug(f"Single-instance mutex acquired (PID {os.getpid()})")
                return True
        except Exception as e:
            _log_debug(f"Mutex path failed: {e} — falling back to file lock")

    # ── File-based fallback ────────────────────────────────────────────────────
    os.makedirs(_LOCK_DIR, exist_ok=True)

    if os.path.exists(_LOCK_FILE):
        try:
            with open(_LOCK_FILE, 'r') as f:
                old_pid = int(f.read().strip())
            if _is_pid_running(old_pid):
                _log_debug(f"Instance already running (PID {old_pid})")
                return False
            else:
                _log_debug(f"Stale lock from PID {old_pid} (not running)")
        except (ValueError, IOError):
            pass

    try:
        with open(_LOCK_FILE, 'w') as f:
            f.write(str(os.getpid()))
        _log_debug(f"Lock acquired (PID {os.getpid()})")
        return True
    except IOError as e:
        _log_debug(f"Failed to create lock: {e}")
        return False


def _release_lock():
    """Release the single-instance lock (mutex handle + lock file)."""
    global _mutex_handle
    try:
        if _mutex_handle:
            import ctypes
            ctypes.windll.kernel32.ReleaseMutex(_mutex_handle)
            ctypes.windll.kernel32.CloseHandle(_mutex_handle)
            _mutex_handle = None
            _log_debug("Mutex released")
    except Exception as e:
        _log_debug(f"Failed to release mutex: {e}")
    try:
        if os.path.exists(_LOCK_FILE):
            os.remove(_LOCK_FILE)
            _log_debug("Lock released")
    except Exception as e:
        _log_debug(f"Failed to release lock: {e}")


def _enable_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness BEFORE QApplication is created.

    Without this, Windows DPI-virtualizes the process and the GUI renders
    tiny on high-DPI displays. Must run before any Qt call.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        shcore = ctypes.windll.shcore
        # 2 = PROCESS_PER_MONITOR_DPI_AWARE
        result = shcore.SetProcessDpiAwareness(2)
        if result == 0:
            _log_debug("Per-Monitor V2 DPI awareness enabled")
            return
        _log_debug(f"SetProcessDpiAwareness returned {result} — falling back")
    except Exception as e:
        _log_debug(f"SetProcessDpiAwareness unavailable: {e}")
    try:
        # Last resort: system-DPI aware (Vista+)
        ctypes.windll.user32.SetProcessDPIAware()
        _log_debug("System DPI awareness enabled (fallback)")
    except Exception as e:
        _log_debug(f"SetProcessDPIAware failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# Main entry point
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    """Main entry point — single-instance enforced."""
    
    # Enforce single instance BEFORE anything else
    if not _acquire_single_instance():
        _log_debug("Exiting due to existing instance")
        # Force immediate exit
        os._exit(0)
        return

    _log_debug("Starting GUI")

    # Per-Monitor V2 DPI awareness MUST be set before QApplication is created
    _enable_dpi_awareness()

    # Parse args
    parser = argparse.ArgumentParser(description="VM-Harness GUI")
    parser.add_argument("--config", type=str, default=None, help="Path to .env file")
    parser.add_argument("--master-pass", type=str, default=None, dest="master_password")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--platform", type=str, default=None, help="Qt platform override")
    parser.add_argument("--dev", action="store_true", default=False, help="Enable hot-reload dev mode")
    args = parser.parse_args()

    # Apply CLI overrides
    if args.config:
        os.environ["VM_MCP_ENV_FILE"] = os.path.abspath(args.config)
    if args.master_password:
        os.environ["GUI_MASTER_PASSWORD"] = args.master_password
    if args.platform:
        os.environ["QT_QPA_PLATFORM"] = args.platform
    elif args.headless:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and not os.environ.get("QT_QPA_FONTDIR"):
        # The offscreen platform ships no fonts: without this, screenshots of a headless window have no text.
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" if os.name == "nt" else Path("/usr/share/fonts")
        if fonts.is_dir():
            os.environ["QT_QPA_FONTDIR"] = str(fonts)
    if args.dev:
        os.environ["VM_HARNESS_DEV"] = "1"

    # Handle signals for clean shutdown
    def signal_handler(signum, frame):
        logger.info("Received signal %d — shutting down", signum)
        _release_lock()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Register atexit cleanup
    atexit.register(_release_lock)

    # Run GUI
    logger.info("Starting VM-Harness GUI")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import MainWindow

    # High-DPI scaling MUST be set before the QApplication is constructed
    try:
        from PyQt5.QtCore import Qt
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    except Exception as e:
        _log_debug(f"High-DPI attribute unavailable: {e}")

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    if os.environ.get("VMH_NO_HUB") != "1":
        window.attach_hub()
    
    try:
        exit_code = app.exec_()
    except KeyboardInterrupt:
        exit_code = 0
    
    # Cleanup
    _release_lock()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
