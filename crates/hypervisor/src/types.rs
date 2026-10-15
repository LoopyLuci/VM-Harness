//! Type definitions for the WSL hypervisor backend.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::time::Duration;

/// High-level VM state for WSL distributions.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum WslVmState {
    Stopped,
    Running,
    Installing,
    Converting,
    Uninstalling,
    Booting,
    Paused,
    Crashed,
    Unknown,
}

impl From<&str> for WslVmState {
    fn from(s: &str) -> Self {
        match s.to_lowercase().as_str() {
            "running" => WslVmState::Running,
            "stopped" => WslVmState::Stopped,
            "installing" => WslVmState::Installing,
            "converting" => WslVmState::Converting,
            "uninstalling" => WslVmState::Uninstalling,
            "booting" => WslVmState::Booting,
            "paused" => WslVmState::Paused,
            _ => WslVmState::Unknown,
        }
    }
}

/// Configuration for creating a new WSL distribution.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslConfig {
    /// Distribution name (unique identifier).
    pub name: String,
    /// Display name for UI.
    pub display_name: Option<String>,
    /// WSL version (1 or 2). WSL2 is the default and recommended.
    pub wsl_version: u8,
    /// Path to a rootfs .tar.gz for import, or None to use default.
    pub rootfs_path: Option<String>,
    /// Default user for exec operations.
    pub default_user: Option<String>,
    /// Memory limit in MB (via .wslconfig).
    pub memory_mb: Option<u32>,
    /// CPU limit (via .wslconfig).
    pub cpu_count: Option<u16>,
    /// Disk size hint in GB (WSL2 uses dynamic VHDX).
    pub disk_size_gb: Option<u32>,
    /// Enable WSLg (GUI applications).
    pub enable_wslg: bool,
    /// Enable systemd.
    pub enable_systemd: bool,
    /// Custom environment variables for the distribution.
    pub env_vars: HashMap<String, String>,
    /// Additional wsl.exe arguments.
    pub extra_args: Vec<String>,
    /// Tags for organization.
    pub tags: Vec<String>,
    /// Description.
    pub description: Option<String>,
}

impl WslConfig {
    /// Creates a minimal config for the given distribution name.
    pub fn new(name: impl Into<String>) -> Self {
        WslConfig {
            name: name.into(),
            display_name: None,
            wsl_version: 2,
            rootfs_path: None,
            default_user: None,
            memory_mb: None,
            cpu_count: None,
            disk_size_gb: None,
            enable_wslg: true,
            enable_systemd: true,
            env_vars: HashMap::new(),
            extra_args: Vec::new(),
            tags: Vec::new(),
            description: None,
        }
    }

    /// Returns true if this config requests WSL2.
    pub fn is_wsl2(&self) -> bool {
        self.wsl_version == 2
    }
}

impl Default for WslConfig {
    fn default() -> Self {
        WslConfig::new("Ubuntu")
    }
}

/// Runtime state of a WSL distribution.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslDistroState {
    pub name: String,
    pub state: WslVmState,
    pub version: u8,
    pub is_default: bool,
    pub pid: Option<u32>,
    pub ip_address: Option<String>,
    pub uptime_seconds: Option<u64>,
    pub memory_used_mb: Option<u64>,
    pub memory_total_mb: Option<u64>,
    pub cpu_usage_percent: Option<f64>,
}

/// Result of a guest exec operation.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslExecResult {
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub timed_out: bool,
    pub duration_ms: u64,
}

/// Guest OS information gathered from inside the distribution.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WslGuestInfo {
    pub hostname: String,
    pub os_name: String,
    pub os_version: String,
    pub kernel_version: String,
    pub timezone: String,
    pub ip_addresses: Vec<String>,
    pub uptime_seconds: u64,
    pub logged_in_users: Vec<String>,
    pub filesystem_info: Vec<WslFilesystemInfo>,
    pub load_average: [f64; 3],
    pub total_processes: u32,
    pub wsl_version: u8,
}

/// Filesystem information for a mount point.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslFilesystemInfo {
    pub device: String,
    pub mount_point: String,
    pub filesystem_type: String,
    pub total_bytes: u64,
    pub used_bytes: u64,
    pub available_bytes: u64,
    pub usage_percent: f64,
}

/// Network interface information from inside WSL.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslNetworkInterface {
    pub name: String,
    pub mac_address: String,
    pub ip_addresses: Vec<String>,
    pub is_up: bool,
    pub interface_type: String,
}

/// Display configuration for WSLg or RDP.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslDisplayInfo {
    pub display_type: WslDisplayType,
    pub available: bool,
    pub display_number: Option<String>,
    pub wayland_display: Option<String>,
    pub x11_display: Option<String>,
    pub rdp_port: Option<u16>,
}

/// Display type for WSL.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum WslDisplayType {
    Wslg,
    Rdp,
    X11,
    Wayland,
    Headless,
    Unknown,
}

/// Snapshot metadata for a WSL distribution.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslSnapshot {
    pub name: String,
    pub distro_name: String,
    pub description: String,
    pub created_at: String,
    pub size_bytes: u64,
    pub is_current: bool,
}

/// Metrics snapshot for a running WSL distribution.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WslMetrics {
    pub timestamp: String,
    pub cpu_usage_percent: f64,
    pub memory_used_mb: u64,
    pub memory_total_mb: u64,
    pub memory_available_mb: u64,
    pub disk_read_bytes: u64,
    pub disk_write_bytes: u64,
    pub net_rx_bytes: u64,
    pub net_tx_bytes: u64,
    pub process_count: u32,
    pub uptime_seconds: u64,
}

/// Timeout configuration for WSL operations.
#[derive(Debug, Clone, Copy)]
pub struct WslTimeouts {
    pub exec_timeout: Duration,
    pub start_timeout: Duration,
    pub stop_timeout: Duration,
    pub import_timeout: Duration,
    pub export_timeout: Duration,
}

impl Default for WslTimeouts {
    fn default() -> Self {
        WslTimeouts {
            exec_timeout: Duration::from_secs(30),
            start_timeout: Duration::from_secs(60),
            stop_timeout: Duration::from_secs(15),
            import_timeout: Duration::from_secs(300),
            export_timeout: Duration::from_secs(120),
        }
    }
}

/// WSL version information.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslVersionInfo {
    pub version_string: String,
    pub kernel_version: Option<String>,
    pub wsl_version: Option<u8>,
}
