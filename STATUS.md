# Status

## QEMU backend: live-tested, 7 bugs fixed

Every VM control feature was exercised against a live Omarchy VM (QEMU 11.1 with
WHPX on Windows 10). Seven genuine defects were found and fixed, each re-verified
on the running VM:

1. **Direct-kernel-boot bootindex collision** — with `-kernel`/`-initrd` in
   `extra_args`, QEMU reserves bootindex 0 for the kernel, so the generated
   disk/ISO flags collided (`The bootindex 0 has already been used`). The disk/ISO
   indices now shift one slot up when direct boot is detected.
   (`_extra_args_declare_direct_boot`, `tests/test_qemu_boot.py`)
2. **Snapshot create** — used a hardcoded node name (`drive-virtio-disk0`) that
   never exists; the disk node is a generated `#blockNNN`. Rewritten to create
   internal qcow2 snapshots via `blockdev-snapshot-internal-sync`, which works on
   WHPX (only RAM-state `savevm` is blocked).
3. **Snapshot list** — used `query-named-block-nodes`, which returns the internal
   block node ids (`#blockNNN`), not snapshots. Now parses `info snapshots`.
4. **Snapshot delete** — used HMP `delvm`; now `blockdev-snapshot-delete-internal-sync`.
5. **CD-ROM insert/eject** — hardcoded `ide0-cd0` (the device is actually
   `ide2-cd0` on q35); `insert` also used the removed `change` command. Device is
   now discovered via `query-block`, and media is swapped with
   `blockdev-change-medium`.
6. **Display password** — used `spice_set_passwd`, a command that does not exist
   (HMP-only). Now uses QMP `set_password`, with a clear error when the display
   was started without authentication.
7. **USB attach/detach** — `attach` passed string ids where QMP wants a uint64,
   and `detach` used `query-usb`, which no longer exists. Ids are parsed as
   hex-to-int and the device is given a deterministic id so it can be detached.
8. **`update_config`** — was never implemented (base backend raised
   `OperationNotSupportedError`, and the op signature required a full `VMConfig`).
   Now a partial merge validated against `VMConfig`, rejecting unknown fields and
   refusing to edit a running VM.

See `KNOWN_LIMITATIONS.md` for the environment-specific gaps that remain (WHPX
memory-snapshot support, pflash restore, SPICE auth at launch).

Lint parity is unchanged (no new ruff findings beyond the existing style).

## WSL backend complete + streaming (prior session)

Rust hypervisor crate with full lifecycle, PyO3 bindings, Python enhancements.
All 16 unit tests pass. Live WSL2 integration verified end-to-end on Ubuntu-22.04
(start/stop/status/exec/metrics/display/network) — 16/16 checks.
3 live-test bugs fixed. Committed as c9188fc.

WSL display streaming: Xvnc virtual display inside the distro, captured over RFB
by the production bridge, input over the same RFB connection. Full e2e verified
(bridge + WebSocket + distro). 384/384 tests pass.
