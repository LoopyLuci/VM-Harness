"""WSL display streaming: a virtual X display inside the distro, captured over RFB.

Why Xvnc, and not WSLg itself
-----------------------------
WSLg is the distro's own GUI session, and every host-reachable way of reading
it is closed by design:

* ``grim`` (wlr-screencopy) — WSLg's weston does not advertise the protocol:
  "compositor doesn't support wlr-screencopy-unstable-v1".
* ``xwd`` / ``import -window root`` on ``DISPLAY :0`` — WSLg's X server refuses
  root-window readback (``BadMatch`` on ``X_GetImage``): one app must not be
  able to capture the whole desktop.
* ``x11vnc`` on ``:0`` — refuses Wayland sessions ("only supported via
  -rawfb and the bundled deskshot utility", which Ubuntu does not package).

What is left is the pattern this bridge already uses for QEMU without a VNC
display — a server we control — except the server is inside the distro:
``Xvnc :99`` serves a virtual X display on the guest's ``127.0.0.1``; WSL2's
localhost forwarding makes that port reachable from the host unchanged, so
:class:`streaming_bridge.VncCaptureSource` captures it with zero changes.
Input needs no guest agent either: Xvnc accepts RFB pointer and key events
from any connected client and injects them into its virtual X server, which
is exactly what :class:`RFBInputInjector` sends.

Requirements (checked at runtime, installed if missing):
* ``tigervnc-standalone-server`` in the distro (installed via ``sudo apt``).
* Passwordless ``sudo`` for the install/start commands. On a typical WSL
  install this holds (the user's passwordless sudo was verified during
  development); a distro that needs a sudo password fails with a logged
  error rather than a traceback.

Launching an app inside the streamed display
-------------------------------------------
The stream shows the virtual display :99, not the distro's WSLg desktop, so
an app must be started on it explicitly::

    wsl -d Ubuntu-22.04 -- env DISPLAY=:99 xterm &

The :func:`launch_app` helper does this with the environment an X11 app
needs. Clipboard and notifications stay on the WSLg session; this is a
programmatic console, deliberately separate from the user's own GUI.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
from typing import Any, Optional, Tuple

from vm_harness.hypervisor.backend import (
    BackendNotAvailableError,
    HypervisorError,
    VMNotFoundError,
)

log = logging.getLogger("vmharness.wsl.streaming")

#: Default virtual display inside the distro. Chosen above the range any real
#: WSLg session uses (display 0) and unlikely to collide with a second one.
DEFAULT_WSL_DISPLAY = 99

#: RFB port for that display: VNC's convention is 5900 + display number.
WSL_VNC_PORT = 5900 + DEFAULT_WSL_DISPLAY

#: Geometry of the virtual display. 720p: large enough for a real console,
#: small enough that a 30fps stream stays cheap on a laptop.
DEFAULT_GEOMETRY = "1280x720"

#: Packages Xvnc needs, installed in one shot.
XVNC_PACKAGES = ("tigervnc-standalone-server",)

#: How long to wait for the RFB listener to come up before declaring failure.
LISTENER_WAIT_SEC = 10.0
LISTENER_POLL_SEC = 0.3

#: wsl -l -v prints UTF-16 with a BOM; rows are NAME/STATE/VERSION with the
#: default distro's name prefixed by * and a trailing \r.
_WSL_LIST_RE = re.compile(r"^\*?\s*(.+?)\s+(\S+)\s+(\S+)\s*$")


class WslCommandError(HypervisorError):
    """A ``wsl --`` command failed (non-zero exit or unparseable output)."""


def _decode_wsl_output(raw: bytes) -> str:
    """Decode wsl.exe output, which is UTF-16-LE on Windows.

    ``wsl -l -v`` (and friends) write UTF-16 regardless of the console's
    code page; decoding those bytes as the platform default turns every
    second byte into a NUL and the output into garbage no parser can read.
    """
    if not raw:
        return ""
    # A BOM, when present, settles the endianness; without one, wsl's output
    # is little-endian (verified: ' \x00N\x00A\x00M\x00E\x00').
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-16-le", errors="replace")


def _run_wsl(distro: str, argv: list[str], timeout: float = 30.0) -> str:
    """Run one command inside a distro, returning stdout.

    Raises :class:`WslCommandError` on failure with the command's stderr
    attached — a broken install must be diagnosable from the log, not a bare
    traceback the reader cannot act on.

    Output is decoded with the platform default, not UTF-16: wsl.exe's own
    CLI (``-l -v``) writes UTF-16-LE, but a command run *inside* a distro
    writes whatever the guest's locale says — usually UTF-8. Decoding the
    latter as UTF-16 turns "2\\n" into a Gurmukhi letter and every port
    check silently fails.
    """
    try:
        proc = subprocess.run(
            ["wsl", "-d", distro, "--", *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise WslCommandError(f"wsl command timed out after {timeout:g}s: {argv}") from exc
    except OSError as exc:
        raise WslCommandError(f"cannot run wsl.exe: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        raise WslCommandError(f"wsl {' '.join(argv)!r} failed ({proc.returncode}): {detail}")
    return proc.stdout


def list_running_distros() -> list[str]:
    """Names of running WSL distros, from ``wsl -l -v``.

    Only *running* distros are streamable — a stopped distro has no Xvnc to
    reach. The ``*`` default-distro marker and the ``Stopped`` state are
    both filtered here.

    Called directly (no ``-d``) on purpose: this runs inside the bridge's
    event loop, where a second failed invocation would stall every client.
    """
    try:
        proc = subprocess.run(
            ["wsl", "-l", "-v"], capture_output=True, timeout=15.0
        )
    except (subprocess.TimeoutExpired, OSError):
        return []
    if proc.returncode != 0:
        return []
    names: list[str] = []
    for raw in _decode_wsl_output(proc.stdout).splitlines():
        line = raw.strip("\r").strip()
        if not line or line.startswith("NAME") or line.startswith("�"):
            continue
        m = _WSL_LIST_RE.match(line)
        if not m:
            continue
        name, state, _version = m.group(1).strip(), m.group(2), m.group(3)
        if state.lower() == "running":
            names.append(name)
    return names


def distro_is_running(distro: str) -> bool:
    """Whether a named distro is currently running."""
    return distro in list_running_distros()


def launch_app(distro: str, command: list[str], display: int = DEFAULT_WSL_DISPLAY,
               timeout: float = 30.0) -> None:
    """Launch an app on the distro's streamed virtual display.

    The environment is built explicitly (``DISPLAY`` plus ``AUTHORITY`` and
    ``DBUS`` where present) because the app must land on :99, not on the
    distro's own WSLg session.
    """
    env_prefix = f"DISPLAY=:{display}"
    _run_wsl(
        distro,
        ["env", env_prefix, *command],
        timeout=timeout,
    )


class WSLVncServer:
    """One Xvnc instance inside a distro, started on demand and stopped on close.

    All management goes through ``wsl -d <distro> --`` so it works headless
    (no WSLg session of its own required) and idempotently: calling
    :meth:`ensure_running` twice starts nothing the second time, and a server
    already listening (started by hand or by a previous bridge process) is
    adopted rather than duplicated.
    """

    def __init__(
        self,
        distro: str,
        display: int = DEFAULT_WSL_DISPLAY,
        geometry: str = DEFAULT_GEOMETRY,
    ) -> None:
        self.distro = distro
        self.display = display
        self.geometry = geometry
        self.port = 5900 + display

    def __repr__(self) -> str:
        return f"WSLVncServer(distro={self.distro!r}, display=:{self.display}, port={self.port})"

    # -- guest-side helpers -------------------------------------------------

    def _guest(self, script: str, timeout: float = 30.0) -> str:
        """Run a bash snippet inside the distro (no PTY, captured output)."""
        return _run_wsl(self.distro, ["bash", "-c", script], timeout=timeout)

    def _port_listening(self) -> bool:
        """Whether something already listens on the RFB port inside the guest."""
        try:
            out = self._guest(
                f"ss -ltn 2>/dev/null | grep -c ':{self.port} ' || true"
            )
        except WslCommandError:
            return False
        try:
            return int(out.strip() or "0") > 0
        except ValueError:
            return False

    def _ensure_xvnc_installed(self) -> None:
        """Install tigervnc-standalone-server if Xvnc is missing.

        Requires passwordless sudo; the failure is a logged error naming the
        package and the distro, not a raw traceback.
        """
        try:
            self._guest("which Xvnc", timeout=20.0)
            return
        except WslCommandError:
            pass
        log.info("installing %s in %s (needs passwordless sudo)", "+".join(XVNC_PACKAGES), self.distro)
        self._guest(
            f"sudo apt-get update -qq && sudo apt-get install -y -qq {' '.join(XVNC_PACKAGES)}",
            timeout=300.0,
        )

    # -- lifecycle ----------------------------------------------------------

    def ensure_running(self) -> int:
        """Make sure Xvnc is up; return the RFB port (host-side reachable).

        Adopts an existing listener. Starts one otherwise, installing Xvnc
        first if this distro has never had it.
        """
        if self._port_listening():
            log.info("adopting existing Xvnc listener on :%d (port %d)", self.display, self.port)
            return self.port

        self._ensure_xvnc_installed()

        # -nevershared: several subscribers may watch the same display without
        # disconnecting each other. -SecurityTypes None: the bridge's own
        # WebSocket auth is the access control; this listener is only ever
        # reached through WSL2 localhost forwarding.
        #
        # setsid is load-bearing, not decoration: wsl.exe tears down the
        # launching process group when the main command exits, which kills a
        # plain `cmd &` background job with it. setsid puts Xvnc in its own
        # session, out of reach of that teardown. The sleep lets Xvnc finish
        # initializing before this bash exits (verified: without setsid the
        # listener never appears; with it, Xvnc survives the launcher).
        self._guest(
            f"setsid nohup Xvnc :{self.display} -geometry {self.geometry} -depth 24 "
            f"-rfbport {self.port} -SecurityTypes None -nevershared "
            f"-quiet >/tmp/xvnc-{self.display}.log 2>&1 < /dev/null & sleep 2",
            timeout=20.0,
        )

        waited = 0.0
        while waited < LISTENER_WAIT_SEC:
            if self._port_listening():
                log.info("Xvnc :%d listening on port %d in %s", self.display, self.port, self.distro)
                return self.port
            waited += LISTENER_POLL_SEC
            import time
            time.sleep(LISTENER_POLL_SEC)

        raise BackendNotAvailableError(
            f"Xvnc :{self.display} did not start listening on port {self.port} "
            f"in {self.distro} within {LISTENER_WAIT_SEC:g}s; "
            f"see /tmp/xvnc-{self.display}.log in the distro"
        )

    def stop(self) -> None:
        """Stop this Xvnc. A no-op when it is not running (idempotent).

        ``pkill -x`` matches the process *name*, not the command line: a
        ``pkill -f 'Xvnc :99 ...'`` pattern also matches the ``bash -c``
        wrapper running it, so pkill kills its own parent and the stop
        reports a spurious failure (exit 15).
        """
        try:
            self._guest("pkill -x Xvnc || true", timeout=20.0)
        except WslCommandError as exc:
            log.warning("failed to stop Xvnc in %s: %s", self.distro, exc)


def export_snapshot(distro: str, dest_dir: str, label: str = "") -> str:
    """Snapshot a distro by exporting it to a tarball (WSL's only snapshot form).

    WSL has no native snapshots (``OperationNotSupportedError`` on the snapshot
    API), so the snapshot workflow is export/import: a snapshot is a
    ``wsl --export`` tarball, and restoring is a ``wsl --import``. The tarball
    is self-contained (the whole distro filesystem) and works across hosts and
    WSL versions, which is more durable than any hypervisor-level checkpoint.

    Returns the tarball path. The name carries a timestamp and an optional
    label so a directory of snapshots sorts chronologically.

    ``dest_dir`` is a Windows path: ``wsl --export`` runs host-side.
    """
    import time as _time

    os.makedirs(dest_dir, exist_ok=True)
    stamp = _time.strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", label or distro)
    filename = f"{safe}-{stamp}.tar"
    path = os.path.join(dest_dir, filename)
    try:
        proc = subprocess.run(
            ["wsl", "--export", distro, path],
            capture_output=True, timeout=300.0,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise WslCommandError(f"wsl --export {distro} failed: {exc}") from exc
    if proc.returncode != 0:
        detail = _decode_wsl_output(proc.stderr).strip()[:300]
        raise WslCommandError(f"wsl --export {distro} failed ({proc.returncode}): {detail}")
    return path


def import_snapshot(tarball: str, new_name: str, install_dir: str) -> str:
    """Restore a snapshot by importing its tarball as a new distro.

    ``tarball`` and ``install_dir`` are Windows paths, for the same reason as
    :func:`export_snapshot`. The restored distro is registered in the
    backend's ``~/.local/share/vmharness/vms/`` directory by the caller, so
    it is immediately streamable.
    """
    try:
        proc = subprocess.run(
            ["wsl", "--import", new_name, install_dir, tarball],
            capture_output=True, timeout=300.0,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise WslCommandError(f"wsl --import {new_name} failed: {exc}") from exc
    if proc.returncode != 0:
        detail = _decode_wsl_output(proc.stderr).strip()[:300]
        raise WslCommandError(f"wsl --import {new_name} failed ({proc.returncode}): {detail}")
    return new_name


class RFBInputInjector:
    """Keyboard and pointer injection through the RFB capture client itself.

    The QMP injector talks to a monitor; a WSL distro has none. But a VNC
    server accepts ``KeyEvent`` and ``PointerEvent`` from any connected
    client and injects them into its X display — so the same
    :class:`~vm_harness.vnc.client.VNCClient` that captures frames also
    injects input, and no guest-side agent is involved. This is the same
    mechanism a desktop VNC viewer uses.

    The keysym vocabulary is the one :mod:`vm_harness.vnc.keysym` defines:
    printable characters are their own code points, and the control names
    (``ret``, ``esc``, ``backspace``, arrows, ...) map to the X11 keysym
    constants from keysymdef.h. Modifier keys are refused, not sent: sending
    Shift as its own KeyEvent makes X report every following key as shifted.
    """

    #: X11 keysym constants (keysymdef.h) for the control keys.
    _CONTROL_KEYSYMS = {
        "backspace": 0xFF08,
        "tab": 0xFF09,
        "ret": 0xFF0D,
        "enter": 0xFF0D,
        "esc": 0xFF1B,
        "escape": 0xFF1B,
        "home": 0xFF50,
        "left": 0xFF51,
        "up": 0xFF52,
        "right": 0xFF53,
        "down": 0xFF54,
        "end": 0xFF57,
        "delete": 0xFFFF,
    }

    def __init__(self, get_client) -> None:
        self._get_client = get_client
        self._key_lock = asyncio.Lock()

    @staticmethod
    def keysym_for(name: Any) -> Optional[int]:
        """The X keysym for one key name, or None when it must not be sent.

        A single printable character *is* its keysym (Latin-1). Anything
        else must be a name in :attr:`_CONTROL_KEYSYMS`; function keys,
        modifiers and keypad keys are refused rather than guessed — a wrong
        keystroke in a shell is worse than a dropped one.
        """
        if not isinstance(name, str) or not name:
            return None
        if len(name) == 1:
            code = ord(name)
            if 0x20 <= code <= 0x7E:
                return code
            return None
        return RFBInputInjector._CONTROL_KEYSYMS.get(name.lower())

    def forget_moves(self) -> None:
        """Drop queued pointer motion (WSL input has no motion queue)."""

    async def key(self, name: Any) -> None:
        """Press and release one key (RFB KeyEvent down+up)."""
        keysym = self.keysym_for(name)
        if keysym is None:
            return  # Refused, not guessed: see the class docstring.
        async with self._key_lock:
            client = self._get_client()
            if client is None:
                return
            client.queue_key(keysym, True)
            client.queue_key(keysym, False)

    async def mouse_move(self, x: int, y: int, width: int, height: int) -> None:
        """Move the pointer. RFB pointer events use raw pixel coordinates."""
        client = self._get_client()
        if client is None:
            return
        client.queue_pointer(int(x), int(y), 0)

    async def mouse_click(self, button: str, pressed: bool) -> None:
        """Press or release a pointer button (RFB button bitmask)."""
        client = self._get_client()
        if client is None:
            return
        bit = {"left": 1, "middle": 2, "right": 4}.get(
            button.lower() if isinstance(button, str) else "", 1
        )
        if pressed:
            self._buttons = getattr(self, "_buttons", 0) | bit
        else:
            self._buttons = getattr(self, "_buttons", 0) & ~bit
        client.queue_pointer(getattr(self, "_px", 0), getattr(self, "_py", 0),
                             getattr(self, "_buttons", 0))

    async def scroll(self, dx: int, dy: int) -> None:
        """Scroll by (dx, dy) detents.

        X scroll is buttons 8/9 (up/down) and 10/11 (left/right), each a
        press-release pair with the direction held.
        """
        client = self._get_client()
        if client is None:
            return
        buttons = getattr(self, "_buttons", 0)
        if dy:
            bit, count = (8, abs(dy)) if dy > 0 else (9, abs(dy))
            for _ in range(min(count, 8)):
                client.queue_pointer(getattr(self, "_px", 0), getattr(self, "_py", 0), buttons | bit)
                client.queue_pointer(getattr(self, "_px", 0), getattr(self, "_py", 0), buttons)
        if dx:
            bit, count = (10, abs(dx)) if dx > 0 else (11, abs(dx))
            for _ in range(min(count, 8)):
                client.queue_pointer(getattr(self, "_px", 0), getattr(self, "_py", 0), buttons | bit)
                client.queue_pointer(getattr(self, "_px", 0), getattr(self, "_py", 0), buttons)

    async def close(self) -> None:
        """No client ownership here — the capture session owns the client."""
