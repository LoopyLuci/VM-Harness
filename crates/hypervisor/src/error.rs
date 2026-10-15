//! Error types for the WSL hypervisor backend.
//!
//! Structured error hierarchy mapping WSL-specific failures to the
//! core [`VmError`] type while preserving context.

use vmharness_core::VmError;
use thiserror::Error;

/// Errors specific to WSL backend operations.
#[derive(Debug, Error)]
pub enum WslError {
    #[error("WSL is not installed or not available: {0}")]
    NotAvailable(String),

    #[error("WSL distribution '{0}' not found")]
    DistroNotFound(String),

    #[error("WSL distribution '{0}' already exists")]
    DistroExists(String),

    #[error("WSL distribution '{0}' is already running")]
    AlreadyRunning(String),

    #[error("WSL distribution '{0}' is not running")]
    NotRunning(String),

    #[error("WSL process failed (exit {exit_code}): {stderr}")]
    ProcessFailed { exit_code: i32, stderr: String },

    #[error("WSL process timed out after {0}s")]
    Timeout(u64),

    #[error("WSL operation not supported: {0}")]
    NotSupported(String),

    #[error("WSL configuration error: {0}")]
    Config(String),

    #[error("WSL networking error: {0}")]
    Network(String),

    #[error("WSL display error: {0}")]
    Display(String),

    #[error("WSL filesystem error: {0}")]
    FileSystem(String),

    #[error("WSL guest agent error: {0}")]
    GuestAgent(String),

    #[error("IO error: {0}")]
    Io(#[from] std::io::Error),

    #[error("Serialization error: {0}")]
    Serialization(String),

    #[error("Invalid state: {0}")]
    InvalidState(String),

    #[error("WSL version error: {0}")]
    Version(String),
}

pub type WslResult<T> = std::result::Result<T, WslError>;

impl From<WslError> for VmError {
    fn from(e: WslError) -> Self {
        match e {
            WslError::DistroNotFound(name) => VmError::VmNotFound(name),
            WslError::DistroExists(name) => VmError::VmAlreadyExists(name),
            WslError::Io(e) => VmError::IoError(e),
            WslError::Serialization(msg) => VmError::SerializationError(msg),
            WslError::InvalidState(msg) => VmError::InvalidState(msg),
            other => VmError::InvalidState(other.to_string()),
        }
    }
}

impl From<serde_json::Error> for WslError {
    fn from(e: serde_json::Error) -> Self {
        WslError::Serialization(e.to_string())
    }
}
