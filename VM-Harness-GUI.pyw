#!/usr/bin/env pythonw
"""VM-Harness GUI launcher — double-click to run without a console window.

Run via:  .venv\\Scripts\\pythonw.exe VM-Harness-GUI.pyw
Or simply double-click this file if .pyw is associated with pythonw.
"""

import os
import sys

# Resolve the project venv relative to this launcher (no hardcoded paths)
_project_dir = os.path.dirname(os.path.abspath(__file__))
_venv_pythonw = os.path.join(_project_dir, ".venv", "Scripts", "pythonw.exe")


def main() -> int:
    if sys.platform == "win32" and os.path.isfile(_venv_pythonw):
        # Re-exec under the venv's pythonw so the console stays hidden
        import subprocess

        subprocess.Popen(
            [_venv_pythonw, os.path.join(_project_dir, "gui", "__main__.py")],
            cwd=_project_dir,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        )
        return 0

    # Fallback: run in-process (already pythonw, or non-Windows)
    from gui.__main__ import main as gui_main

    gui_main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
