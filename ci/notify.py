"""Desktop notifications for CI/CD pipeline events."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .config import PROJECT_ROOT
from .logger import setup_logger

logger = setup_logger("ci.notify")


def notify(title: str, message: str, success: bool = True) -> bool:
    """Send a desktop notification. Returns True if sent."""
    try:
        if sys.platform == "win32":
            # Try PowerShell notification
            try:
                icon = "Information" if success else "Error"
                ps_script = (
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "$notify = New-Object System.Windows.Forms.NotifyIcon; "
                    f"$notify.Icon = [System.Drawing.SystemIcons]::'{icon}'; "
                    "$notify.Visible = $true; "
                    f"$notify.ShowBalloonTip(5000, '{title}', '{message}', "
                    f"[System.Windows.Forms.ToolTipIcon]::'{icon}'); "
                    "Start-Sleep -Seconds 5; "
                    "$notify.Dispose()"
                )
                subprocess.run(
                    ["powershell", "-Command", ps_script],
                    capture_output=True, timeout=15,
                )
                return True
            except Exception:
                pass
            # Fallback: msg command
            try:
                subprocess.run(
                    ["msg", "*", f"{title}: {message}"],
                    capture_output=True, timeout=5,
                )
                return True
            except Exception:
                pass
        elif sys.platform == "linux":
            try:
                subprocess.run(
                    ["notify-send", title, message],
                    capture_output=True, timeout=5,
                )
                return True
            except Exception:
                pass
        logger.debug(f"Notification: {title} — {message}")
        return False
    except Exception as e:
        logger.debug(f"Notification error: {e}")
        return False
