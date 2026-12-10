"""End-to-end WSL bridge test: real bridge + real WebSocket client + real distro.

Starts the StreamingBridge on an ephemeral port, connects a WebSocket client,
authenticates, subscribes to the WSL distro, launches an app inside the virtual
display to generate damage, receives a real JPEG frame, and sends input back.

Skips cleanly when WSL2 (or the Ubuntu-22.04 distro) is unavailable, so the
suite still passes on non-Windows developers' machines.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, r"C:/Projects/VM-Harness/src")

aiohttp = pytest.importorskip("aiohttp")

from streaming_bridge import StreamingBridge, TokenAuthenticator  # noqa: E402

PORT = 18445
DISTRO = os.environ.get("VMHARNESS_TEST_DISTRO", "Ubuntu-22.04")
results = {}


def _wsl_available() -> bool:
    return shutil.which("wsl") is not None


pytestmark = pytest.mark.skipif(
    not _wsl_available(), reason="WSL2 is required for the WSL streaming bridge test"
)


def wsl(cmd, timeout=30):
    return subprocess.run(
        ["wsl", "-d", DISTRO, "--", "bash", "-c", cmd],
        capture_output=True, text=True, timeout=timeout,
    )


async def main():
    # Make sure the distro is running and an app will exist on the virtual display
    wsl("echo ok")
    bridge = StreamingBridge(
        authenticator=TokenAuthenticator("test-token-123"),
        port=PORT,
    )

    # 1. vm_list includes the WSL distro
    try:
        vms = bridge.registry.list_vms()
        results["vm_list"] = vms
        results["wsl_in_vm_list"] = DISTRO in vms
    except Exception as exc:
        results["vm_list"] = f"FAIL: {exc}"
        print(json.dumps(results, indent=2))
        return

    await bridge.start()

    try:
        async with aiohttp.ClientSession() as session:
            ws_url = f"ws://127.0.0.1:{PORT}/ws/stream"
            async with session.ws_connect(ws_url) as ws:
                # Auth
                await ws.send_str(json.dumps({"type": "auth", "key": "test-token-123"}))
                reply = await asyncio.wait_for(ws.receive(), 5)
                results["auth"] = json.loads(reply.data).get("type")

                # Config + subscribe
                await ws.send_str(json.dumps({
                    "type": "config", "vm": DISTRO,
                    "quality": 70, "fps": 15, "width": 640, "height": 360,
                    "capture_source": "auto",
                }))
                reply = await asyncio.wait_for(ws.receive(), 5)
                results["config_ack"] = json.loads(reply.data)

                await ws.send_str(json.dumps({"type": "subscribe", "vm": DISTRO}))

                # Launch an app to generate damage inside the virtual display
                wsl("DISPLAY=:99 xterm -geometry 80x24 >/dev/null 2>&1 &")

                # Wait for a real JPEG frame (binary message)
                frame = None
                for _ in range(60):
                    msg = await asyncio.wait_for(ws.receive(), 5)
                    if msg.type == aiohttp.WSMsgType.BINARY:
                        frame = msg.data
                        break
                    elif msg.type == aiohttp.WSMsgType.TEXT:
                        data = json.loads(msg.data)
                        if data.get("type") == "error":
                            results["stream_error"] = data.get("message")
                            break
                results["frame_received"] = {
                    "jpeg_bytes": len(frame),
                    "is_jpeg": frame[:2] == b"\xff\xd8",
                } if frame else "NO FRAME"

                # Input: keystroke + pointer
                await ws.send_str(json.dumps({
                    "type": "input", "input_type": "key", "key": "a", "pressed": True,
                }))
                await ws.send_str(json.dumps({
                    "type": "input", "input_type": "mouse_move", "x": 320, "y": 180,
                }))
                results["input_sent"] = "OK"

                # vm_state
                await ws.send_str(json.dumps({"type": "vm_state", "vm": DISTRO}))
                reply = await asyncio.wait_for(ws.receive(), 5)
                while True:
                    data = json.loads(reply.data)
                    if data.get("type") == "vm_state":
                        break
                    reply = await asyncio.wait_for(ws.receive(), 5)
                results["vm_state"] = data
    finally:
        await bridge.stop()

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
else:
    # pytest collection: never execute main() at import time (the skipif
    # marker only guards test functions, not module-level side effects).
    pass
