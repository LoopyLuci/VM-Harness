# VM-Harness WSL Backend — Handover Document

## Project Overview

VM-Harness is a hybrid Rust+Python VM management platform. This project added a production-grade WSL (Windows Subsystem for Linux) hypervisor backend, enabling management of WSL2 distributions as lightweight VMs.

## What Was Accomplished

### 1. Rust Hypervisor Crate (`crates/hypervisor/`)

A complete WSL backend implementation in Rust with async/await support:

- **`error.rs`** — Typed error hierarchy (`WslError`) with conversion to `VmError`
- **`types.rs`** — All WSL-specific types:
  - `WslVmState` — Running/Stopped/Installing/etc.
  - `WslConfig` — Distribution configuration (name, version, memory, CPUs, rootfs, WSLg, systemd)
  - `WslDistroState` — Runtime state (PID, IP, uptime, memory, CPU)
  - `WslExecResult` — Command execution result (exit code, stdout, stderr, timeout)
  - `WslGuestInfo` — Guest OS info (hostname, OS, kernel, IPs, uptime, users, filesystems, load avg)
  - `WslMetrics` — Real-time metrics (CPU, RAM, disk I/O, process count)
  - `WslDisplayInfo` — Display info (WSLg, RDP, X11, Wayland)
  - `WslNetworkInterface` — Network interface details
  - `WslSnapshot` — Snapshot metadata (not supported by WSL)
  - `WslTimeouts` — Configurable operation timeouts
- **`process.rs`** — `WslProcess` (managed child process with Drop cleanup) and `WslCommand` (builder for wsl.exe with stdin/stdout/stderr, timeout, env vars)
- **`distro.rs`** — `WslDistro` (distribution metadata) and distribution CRUD operations (create, destroy, export, import, find, metadata persistence)
- **`backend.rs`** — `WslBackend` with full lifecycle: initialize, list, find, create, destroy, start, stop, reset, reboot, status, config, exec, guest_info, file_read, file_write, metrics, display, networking, import, export

### 2. PyO3 Bindings (`crates/supervisor/src/wsl_backend.rs`)

Python-facing `WslBackend` class with methods:
- `list_vms()`, `find_vm(name)`, `create_vm(name, rootfs, user)`, `destroy_vm(name)`
- `start_vm(name)`, `stop_vm(name, force)`, `get_status(name)`
- `guest_exec(name, command, args, timeout)`, `guest_info(name)`
- `guest_file_read(name, path)`, `guest_file_write(name, path, data)`
- `get_metrics(name)`, `export_vm(name, path)`, `import_vm(path, new_name)`
- `list_network_interfaces(name)`, `get_display(name)`

### 3. Python WSL Backend (`src/vm_harness/hypervisor/wsl/backend.py`)

Enhanced existing Python backend with:
- Full `get_metrics()`: CPU, memory, process count, uptime via /proc
- `get_display()`: WSLg detection via WAYLAND_DISPLAY
- `list_network_interfaces()`: Interface listing with IP addresses
- `apply_wslconfig()`: Generate ~/.wslconfig with memory, CPU, WSLg, systemd settings

### 4. Registry Integration

WSL backend is registered in `HypervisorRegistry` via lazy import:
```python
("wsl", "vm_harness.hypervisor.wsl.backend", "WSLBackend"),
```
Priority order on Windows: QEMU > VMware > VirtualBox > Hyper-V > WSL > KVM

## Test Results

| Component | Tests | Status |
|-----------|-------|--------|
| vmharness-hypervisor | 16 | PASS |
| vmharness-core | 0 | N/A (stub) |
| vmharness-state | 0 | N/A (stub) |
| vmharness-supervisor | 0 | N/A (PyO3) |
| Total workspace | 16 | PASS |

## Key Design Decisions

1. **WSL2-only**: WSL1 lacks proper VM isolation; backend refuses WSL1
2. **Async-first**: All I/O operations are async via tokio
3. **Resource safety**: WslProcess implements Drop for cleanup; WslCommand is builder-pattern
4. **No snapshots**: WSL doesn't support them; use export/import tarballs instead
5. **No pause/resume**: WSL doesn't support it; raises OperationNotSupportedError
6. **No migration**: WSL is local-only
7. **No USB passthrough**: WSL2 uses virtualized devices
8. **Chrono with clock feature**: Required for Utc::now() in metrics timestamps

## What Is Left To Be Done

### CI/CD Pipeline
- **Local on-device pipeline** (`ci/pipeline.py`, 695 lines): preflight → static → tests → smoke → android → build → deploy
- **Preflight checks**: Python version, venv, dependencies, git state, disk space, QEMU, JDK
- **Static checks**: compileall, ruff (E9,F63,F7,F82,B006,B008), bare except, secret detection, big file detection
- **Tests**: pytest with xdist parallel, flaky rerun, JUnit XML, timeout
- **Smoke tests**: real hub in throwaway VMH_HOME, health/catalog/MCP over HTTP and stdio, clean shutdown
- **Android build**: gradlew testDebugUnitTest assembleDebug (when android/ changed and JDK present)
- **Build**: PyInstaller executable
- **Deploy**: restart running hub from this checkout
- **Lock mechanism**: one pipeline at a time (ci/.pipeline.lock)
- **Change-aware**: git diff detection skips unneeded stages
- **Reports**: JSON + history.jsonl + logs
- **CLI**: --full, --fast, --only, --build, --no-deploy, --list
- **Git hooks**: pre-push hook runs full pipeline on every push
- **Triggers**: file watcher, scheduler (ci/triggers/)

### Not Yet Implemented
1. **Snapshot Support**: Could implement via export/import tarball workflow
2. **Migration**: Could implement via export to one host + import on another
3. **USB Passthrough**: Could integrate with `usbipd-win` for USB device sharing
4. **Resource Limits**: .wslconfig generation exists but memory/CPU limits need guest restart to apply
5. **GPU Configuration**: WSLg handles GPU automatically but no explicit control exposed

### Done Since Handover
- **WSLg Display Capture** (gap #1): implemented in `src/vm_harness/hypervisor/wsl/streaming.py` +
  `streaming_bridge.py`. WSLg's own compositor refuses screen capture (no wlr-screencopy,
  root-window X11 readback blocked), so the stream uses an Xvnc virtual display inside the
  distro — started on demand, stopped with the last viewer — captured over RFB by the
  bridge's production VncCaptureSource, with input injected through the same RFB
  connection (Xvnc injects pointer/key events). Verified end-to-end: real bridge + real
  WebSocket client + real distro (auth → subscribe → 1280x720 JPEG frame → input →
  vm_state:running). Permanent test: `tests/test_wsl_streaming_bridge.py`.
- **Fixed two real bugs found by streaming Xvnc**: `VNCClient.serve()` sent 0x0 update
  requests (Xvnc answers with an empty update — QEMU masked this), and `wsl.exe` output
  decoding (CLI listing is UTF-16-LE, in-distro command output is native UTF-8).

### Testing Gaps
- Live WSL distribution tests (requires Windows with WSL2 installed)
- Integration with streaming bridge (requires display capture)
- Performance benchmarking against QEMU backend

## How to Build and Test

```bash
# Build workspace
cargo build

# Run all tests
cargo test

# Run hypervisor tests specifically
cargo test -p vmharness-hypervisor
```

## File Structure

```
crates/hypervisor/
  Cargo.toml
  src/
    lib.rs       — Module declarations
    error.rs     — WslError types
    types.rs     — All WSL type definitions
    process.rs   — WslProcess + WslCommand
    distro.rs    — WslDistro + distribution CRUD
    backend.rs   — WslBackend implementation (700+ lines)

crates/supervisor/
  Cargo.toml     — Updated with vmharness-hypervisor dependency
  src/
    lib.rs       — Updated with wsl_backend module
    wsl_backend.rs — PyO3 bindings

src/vm_harness/hypervisor/wsl/backend.py — Enhanced Python backend
```
