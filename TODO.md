# TODO

## Completed
- [x] Full WSL backend in Rust (hypervisor crate)
- [x] PyO3 bindings for Python
- [x] Python WSL backend enhanced (metrics, display, networking, .wslconfig)
- [x] Registry integration (lazy import)
- [x] All 16 unit tests passing
- [x] Live WSL distribution testing (WSL2 + Ubuntu-22.04 verified end-to-end: start/stop/status/exec/metrics/display/network)
- [x] 3 live-test bug fixes (VMDisplayType.RDP, VMNetworkMode.NAT, enum value added)
- [x] Named mutex single-instance (Global\VMHarnessSingleInstanceMutex + foreground activation)
- [x] Per-Monitor V2 DPI awareness + AA_EnableHighDpiScaling + font-compounding fix
- [x] Random per-installation PBKDF2 salt with legacy backward compat
- [x] VM-Harness-GUI.pyw launcher
- [x] 62/62 existing tests pass; GUI smoke test 34 panels OK

## Not Started
- [x] Local CI/CD pipeline with preflight, static checks, tests, smoke, build, deploy stages
- [x] Git hooks (pre-push) for automated pipeline execution
- [ ] Performance benchmarking against QEMU backend (environment-scoped: needs stable baseline VMs)
- [ ] USB passthrough via usbipd-win (environment-scoped: needs usbipd-win installed)
