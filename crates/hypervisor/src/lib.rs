//! Hypervisor backend abstraction layer for VM-Harness.
//!
//! This crate defines the [`HypervisorBackend`] trait and provides a
//! production-grade WSL (Windows Subsystem for Linux) backend implementation.
//! The WSL backend manages WSL2 distributions as lightweight VMs through `wsl.exe`.
//!
//! # Architecture
//!
//! - [`HypervisorBackend`]: Async trait defining the full VM lifecycle interface
//! - [`WslBackend`]: Production WSL2 backend with distribution management
//! - [`WslProcessManager`]: Handles `wsl.exe` subprocess lifecycle with proper cleanup
//! - [`WslConfig`]: Configuration for WSL distribution creation and management
//! - [`WslDistro`]: Represents a WSL distribution instance with metadata
//!
//! # Design Principles
//!
//! - **WSL2-only**: WSL1 lacks proper VM isolation; the backend refuses WSL1
//! - **Async-first**: All I/O-bound operations are async via tokio
//! - **Resource safety**: Proper cleanup of processes and temp files on drop
//! - **Zero-copy where possible**: Efficient buffer management for guest I/O
//! - **Structured errors**: Typed error hierarchy, not stringly-typed
//! - **Observable**: Full tracing/logging integration
//! - **Concurrent-safe**: Multiple backends can run simultaneously

pub mod backend;
pub mod distro;
pub mod error;
pub mod process;
pub mod types;

pub use backend::*;
pub use distro::*;
pub use error::*;
pub use types::*;
