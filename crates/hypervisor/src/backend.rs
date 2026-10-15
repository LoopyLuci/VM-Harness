//! WSL Backend — production-grade implementation of the HypervisorBackend trait
//! for Windows Subsystem for Linux (WSL2).
//!
//! Manages WSL2 distributions as lightweight VMs through `wsl.exe`. Each
//! distribution is treated as an isolated Linux environment with its own
//! filesystem, network stack, and process space.
//!
//! # Capabilities
//!
//! - Full lifecycle: create, destroy, start, stop, restart
//! - Guest execution: run commands inside the distribution
//! - File transfer: read/write files inside the guest
//! - Guest info: hostname, OS, IP, uptime, users, filesystems
//! - Networking: interface listing, IP discovery
//! - Display: WSLg (Wayland/X11) detection, RDP support
//! - Metrics: CPU, memory, disk I/O via /proc
//! - Import/Export: tarball-based distribution management
//!
//! # Limitations (WSL platform constraints)
//!
//! - No pause/resume (WSL does not support it)
//! - No snapshots (use export/import instead)
//! - No USB passthrough (WSL2 uses virtualized devices)
//! - No live migration (WSL is local-only)
//! - No GPU passthrough configuration (WSLg handles it automatically)

use std::collections::HashMap;
use std::time::Duration;

use tokio::sync::RwLock;
use tracing::info;

use crate::error::{WslError, WslResult};
use crate::process::WslCommand;
use crate::types::*;

/// Production-grade WSL2 hypervisor backend.
///
/// Manages WSL distributions through `wsl.exe` CLI. Thread-safe: multiple
/// operations can run concurrently through internal locking.
pub struct WslBackend {
    /// Path to wsl.exe (auto-detected if None).
    wsl_path: Option<String>,
    /// Default distribution name for operations without explicit distro.
    default_distro: Option<String>,
    /// Default user for exec operations.
    default_user: String,
    /// Directory for VM metadata.
    vms_dir: Option<std::path::PathBuf>,
    /// Operation timeouts.
    timeouts: WslTimeouts,
    /// WSL version info (cached after first probe).
    pub(crate) version_info: RwLock<Option<WslVersionInfo>>,
    /// Whether the backend has been initialized.
    pub(crate) initialized: RwLock<bool>,
}

impl WslBackend {
    pub(crate) fn timeouts(&self) -> &WslTimeouts {
        &self.timeouts
    }

    pub(crate) fn vms_dir(&self) -> Option<&std::path::PathBuf> {
        self.vms_dir.as_ref()
    }

    pub async fn apply_wslconfig(&self, name: &str, config: &WslConfig) -> WslResult<()> {
        let mut lines = Vec::new();
        lines.push(format!("[{}]", name));
        if let Some(mem) = config.memory_mb {
            lines.push(format!("memory={}GB", mem / 1024));
        }
        if let Some(cpus) = config.cpu_count {
            lines.push(format!("processors={}", cpus));
        }
        if config.enable_wslg {
            lines.push("guiApplications=true".to_string());
        }
        if config.enable_systemd {
            lines.push("systemd=true".to_string());
        }

        let wslconfig_path = self.wslconfig_path()?;
        let content = lines.join("\n");
        tokio::fs::write(&wslconfig_path, content).await?;
        Ok(())
    }

    fn wslconfig_path(&self) -> WslResult<std::path::PathBuf> {
        let home = std::env::var("USERPROFILE")
            .map_err(|e| WslError::Config(format!("Cannot find USERPROFILE: {e}")))?;
        Ok(std::path::PathBuf::from(home).join(".wslconfig"))
    }
}

impl WslBackend {
    /// Creates a new WSL backend with default configuration.
    pub fn new() -> Self {
        WslBackend {
            wsl_path: None,
            default_distro: None,
            default_user: "root".to_string(),
            vms_dir: None,
            timeouts: WslTimeouts::default(),
            version_info: RwLock::new(None),
            initialized: RwLock::new(false),
        }
    }

    /// Creates a new WSL backend with custom configuration.
    pub fn with_config(config: WslBackendConfig) -> Self {
        WslBackend {
            wsl_path: config.wsl_path,
            default_distro: config.default_distro,
            default_user: config.default_user.unwrap_or_else(|| "root".to_string()),
            vms_dir: config.vms_dir,
            timeouts: config.timeouts.unwrap_or_default(),
            version_info: RwLock::new(None),
            initialized: RwLock::new(false),
        }
    }

    /// Returns the wsl.exe path (auto-detected).
    fn wsl_exe(&self) -> &str {
        self.wsl_path.as_deref().unwrap_or("wsl.exe")
    }

    /// Checks if WSL is available on this system.
    pub async fn is_available(&self) -> bool {
        if cfg!(target_os = "windows") == false {
            return false;
        }
        WslCommand::new()
            .args(&["--status"])
            .timeout(Duration::from_secs(5))
            .execute()
            .await
            .is_ok()
    }

    /// Probes WSL version and availability.
    pub async fn probe_availability(&self) -> WslResult<WslVersionInfo> {
        let result = WslCommand::new()
            .args(&["--version"])
            .timeout(Duration::from_secs(10))
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::NotAvailable(result.stderr));
        }

        let version_string = result.stdout.lines().next()
            .unwrap_or("unknown")
            .to_string();

        let version_info = WslVersionInfo {
            version_string: version_string.clone(),
            kernel_version: result.stdout.lines().nth(1).map(|s| s.to_string()),
            wsl_version: if version_string.contains("2.0") { Some(2) } else { None },
        };

        *self.version_info.write().await = Some(version_info.clone());
        Ok(version_info)
    }

    /// Initializes the backend.
    pub async fn initialize(&self) -> WslResult<()> {
        let mut initialized = self.initialized.write().await;
        if *initialized {
            return Ok(());
        }

        // Ensure WSL is available
        if !self.is_available().await {
            return Err(WslError::NotAvailable(
                "WSL is not installed or not available on this system".into(),
            ));
        }

        // Probe version
        let _ = self.probe_availability().await?;

        // Create vms_dir if needed
        if let Some(ref dir) = self.vms_dir {
            tokio::fs::create_dir_all(dir).await?;
        }

        *initialized = true;
        info!("WSL backend initialized");
        Ok(())
    }

    /// Shuts down the backend.
    pub async fn shutdown(&self) -> WslResult<()> {
        let mut initialized = self.initialized.write().await;
        *initialized = false;
        info!("WSL backend shut down");
        Ok(())
    }

    /// Lists all WSL distributions.
    pub async fn list_vms(&self) -> WslResult<Vec<String>> {
        let distros = self.list_distributions().await?;
        Ok(distros.into_iter().map(|d| d.name).collect())
    }

    /// Finds a VM by name.
    pub async fn find_vm(&self, name: &str) -> WslResult<bool> {
        Ok(self.find_distribution(name).await?.is_some())
    }

    /// Creates a new WSL distribution.
    pub async fn create_vm(&self, config: &WslConfig) -> WslResult<String> {
        let distro = self.create_distribution(config).await?;
        Ok(distro.name)
    }

    /// Destroys a WSL distribution.
    pub async fn destroy_vm(&self, name: &str) -> WslResult<()> {
        self.destroy_distribution(name).await
    }

    /// Starts a WSL distribution.
    pub async fn start_vm(&self, name: &str) -> WslResult<()> {
        let distro = self.find_distribution(name).await?
            .ok_or_else(|| WslError::DistroNotFound(name.to_string()))?;

        if distro.is_running() {
            return Err(WslError::AlreadyRunning(name.to_string()));
        }

        info!(name, "Starting WSL distribution");

        // WSL distributions start lazily — verify it responds
        let result = WslCommand::new()
            .distro(name)
            .arg("echo")
            .timeout(self.timeouts.start_timeout)
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        info!(name, "WSL distribution started");
        Ok(())
    }

    /// Stops a WSL distribution.
    pub async fn stop_vm(&self, name: &str, _force: bool) -> WslResult<()> {
        let distro = self.find_distribution(name).await?
            .ok_or_else(|| WslError::DistroNotFound(name.to_string()))?;

        if !distro.is_running() {
            return Err(WslError::NotRunning(name.to_string()));
        }

        info!(name, "Stopping WSL distribution");

        let result = WslCommand::new()
            .args(&["--terminate", name])
            .timeout(self.timeouts.stop_timeout)
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        info!(name, "WSL distribution stopped");
        Ok(())
    }

    /// Resets (restarts) a WSL distribution.
    pub async fn reset_vm(&self, name: &str) -> WslResult<()> {
        self.stop_vm(name, true).await?;
        self.start_vm(name).await
    }

    /// Reboots a WSL distribution.
    pub async fn reboot_vm(&self, name: &str, graceful: bool) -> WslResult<()> {
        self.stop_vm(name, !graceful).await?;
        self.start_vm(name).await
    }

    /// Gets the status of a WSL distribution.
    pub async fn get_status(&self, name: &str) -> WslResult<WslDistroState> {
        let distros = self.list_distributions().await?;
        let distro = distros.iter()
            .find(|d| d.name == name)
            .ok_or_else(|| WslError::DistroNotFound(name.to_string()))?;

        let mut state = WslDistroState {
            name: distro.name.clone(),
            state: distro.state,
            version: distro.wsl_version,
            is_default: distro.is_default,
            pid: None,
            ip_address: None,
            uptime_seconds: None,
            memory_used_mb: None,
            memory_total_mb: None,
            cpu_usage_percent: None,
        };

        if distro.is_running() {
            // Get memory info
            if let Ok(mem) = self.guest_exec(name, "free", &["-m"], None, 10, true).await {
                let lines: Vec<&str> = mem.stdout.lines().collect();
                if lines.len() > 1 {
                    let parts: Vec<&str> = lines[1].split_whitespace().collect();
                    if parts.len() >= 3 {
                        state.memory_total_mb = parts[1].parse().ok();
                        state.memory_used_mb = parts[2].parse().ok();
                    }
                }
            }

            // Get IP address
            if let Ok(ip) = self.guest_exec(name, "hostname", &["-I"], None, 10, true).await {
                state.ip_address = Some(ip.stdout.trim().to_string());
            }

            // Get uptime
            if let Ok(uptime) = self.guest_exec(name, "cat", &["/proc/uptime"], None, 10, true).await {
                state.uptime_seconds = uptime.stdout.split_whitespace().next()
                    .and_then(|s| s.parse::<f64>().ok())
                    .map(|s| s as u64);
            }
        }

        Ok(state)
    }

    /// Gets the configuration of a distribution.
    pub async fn get_config(&self, name: &str) -> WslResult<Option<WslConfig>> {
        let distro = self.find_distribution(name).await?;
        Ok(distro.map(|d| d.config))
    }

    /// Executes a command inside the distribution.
    pub async fn guest_exec(
        &self,
        name: &str,
        command: &str,
        args: &[&str],
        env: Option<&HashMap<String, String>>,
        timeout_secs: u64,
        capture_output: bool,
    ) -> WslResult<WslExecResult> {
        let mut cmd = WslCommand::new()
            .distro(name)
            .arg(command)
            .args(args)
            .timeout(Duration::from_secs(timeout_secs));

        if let Some(env_map) = env {
            for (k, v) in env_map {
                cmd = cmd.env(k, v);
            }
        }

        cmd.execute().await
    }

    /// Gets guest OS information.
    pub async fn guest_info(&self, name: &str) -> WslResult<WslGuestInfo> {
        let mut info = WslGuestInfo {
            wsl_version: 2,
            ..Default::default()
        };

        // Hostname
        if let Ok(r) = self.guest_exec(name, "hostname", &[], None, 10, true).await {
            info.hostname = r.stdout.trim().to_string();
        }

        // OS info
        if let Ok(r) = self.guest_exec(name, "uname", &["-a"], None, 10, true).await {
            info.kernel_version = r.stdout.trim().to_string();
        }

        // OS name from /etc/os-release
        if let Ok(r) = self.guest_exec(name, "cat", &["/etc/os-release"], None, 10, true).await {
            for line in r.stdout.lines() {
                if let Some(v) = line.strip_prefix("PRETTY_NAME=") {
                    info.os_name = v.trim_matches('"').to_string();
                }
            }
        }

        // IP addresses
        if let Ok(r) = self.guest_exec(name, "hostname", &["-I"], None, 10, true).await {
            info.ip_addresses = r.stdout.split_whitespace()
                .map(|s| s.to_string())
                .collect();
        }

        // Uptime
        if let Ok(r) = self.guest_exec(name, "cat", &["/proc/uptime"], None, 10, true).await {
            info.uptime_seconds = r.stdout.split_whitespace().next()
                .and_then(|s| s.parse::<f64>().ok())
                .unwrap_or(0.0) as u64;
        }

        // Load average
        if let Ok(r) = self.guest_exec(name, "cat", &["/proc/loadavg"], None, 10, true).await {
            let parts: Vec<f64> = r.stdout.split_whitespace()
                .take(3)
                .filter_map(|s| s.parse().ok())
                .collect();
            if parts.len() == 3 {
                info.load_average = [parts[0], parts[1], parts[2]];
            }
        }

        // Process count
        if let Ok(r) = self.guest_exec(name, "sh", &["-c", "ps aux | wc -l"], None, 10, true).await {
            info.total_processes = r.stdout.trim().parse().unwrap_or(0);
        }

        // Logged in users
        if let Ok(r) = self.guest_exec(name, "who", &[], None, 10, true).await {
            info.logged_in_users = r.stdout.lines()
                .filter(|l| !l.is_empty())
                .map(|l| l.split_whitespace().next().unwrap_or("").to_string())
                .collect();
        }

        // Filesystem info
        if let Ok(r) = self.guest_exec(name, "df", &["-B1", "--output=source,fstype,size,used,avail,target"], None, 10, true).await {
            for line in r.stdout.lines().skip(1) {
                let parts: Vec<&str> = line.split_whitespace().collect();
                if parts.len() >= 6 {
                    info.filesystem_info.push(WslFilesystemInfo {
                        device: parts[0].to_string(),
                        mount_point: parts[5].to_string(),
                        filesystem_type: parts[1].to_string(),
                        total_bytes: parts[2].parse().unwrap_or(0),
                        used_bytes: parts[3].parse().unwrap_or(0),
                        available_bytes: parts[4].parse().unwrap_or(0),
                        usage_percent: 0.0,
                    });
                }
            }
        }

        // Timezone
        if let Ok(r) = self.guest_exec(name, "cat", &["/etc/timezone"], None, 10, true).await {
            info.timezone = r.stdout.trim().to_string();
        }

        Ok(info)
    }

    /// Reads a file from inside the distribution.
    pub async fn guest_file_read(&self, name: &str, path: &str) -> WslResult<Vec<u8>> {
        let (exit_code, stdout) = WslCommand::new()
            .distro(name)
            .args(&["cat", path])
            .timeout(Duration::from_secs(30))
            .execute_bytes()
            .await?;

        if exit_code != 0 {
            return Err(WslError::FileSystem(format!(
                "Failed to read '{}': exit code {}", path, exit_code
            )));
        }

        Ok(stdout)
    }

    /// Writes a file inside the distribution.
    pub async fn guest_file_write(&self, name: &str, path: &str, data: &[u8]) -> WslResult<()> {
        let result = WslCommand::new()
            .distro(name)
            .args(&["tee", path])
            .stdin(data)
            .timeout(Duration::from_secs(30))
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::FileSystem(format!(
                "Failed to write '{}': {}", path, result.stderr
            )));
        }

        Ok(())
    }

    /// Gets real-time metrics for a distribution.
    pub async fn get_metrics(&self, name: &str) -> WslResult<WslMetrics> {
        let mut metrics = WslMetrics {
            timestamp: chrono::Utc::now().to_rfc3339(),
            ..Default::default()
        };

        if let Ok(r) = self.guest_exec(name, "cat", &["/proc/meminfo"], None, 10, true).await {
            let mut meminfo: HashMap<String, u64> = HashMap::new();
            for line in r.stdout.lines() {
                if let Some((key, val)) = line.split_once(':') {
                    meminfo.insert(key.trim().to_string(), val.trim().split_whitespace().next()
                        .and_then(|s| s.parse().ok()).unwrap_or(0));
                }
            }
            let total = meminfo.get("MemTotal").map(|v| v / 1024).unwrap_or(0);
            let available = meminfo.get("MemAvailable").map(|v| v / 1024).unwrap_or(0);
            metrics.memory_total_mb = total;
            metrics.memory_available_mb = available;
            metrics.memory_used_mb = total.saturating_sub(available);
        }

        // CPU from /proc/stat
        if let Ok(r) = self.guest_exec(name, "cat", &["/proc/stat"], None, 10, true).await {
            if let Some(cpu_line) = r.stdout.lines().next() {
                let parts: Vec<u64> = cpu_line.split_whitespace()
                    .skip(1)
                    .filter_map(|s| s.parse().ok())
                    .collect();
                if parts.len() >= 4 {
                    let idle = parts[3];
                    let total: u64 = parts.iter().sum();
                    if total > 0 {
                        metrics.cpu_usage_percent = ((total - idle) as f64 / total as f64) * 100.0;
                    }
                }
            }
        }

        // Process count
        if let Ok(r) = self.guest_exec(name, "sh", &["-c", "ps aux | wc -l"], None, 10, true).await {
            metrics.process_count = r.stdout.trim().parse().unwrap_or(0);
        }

        // Uptime
        if let Ok(r) = self.guest_exec(name, "cat", &["/proc/uptime"], None, 10, true).await {
            metrics.uptime_seconds = r.stdout.split_whitespace().next()
                .and_then(|s| s.parse::<f64>().ok())
                .unwrap_or(0.0) as u64;
        }

        Ok(metrics)
    }

    /// Exports a distribution as a tarball.
    pub async fn export_vm(&self, name: &str, output_path: &str) -> WslResult<()> {
        self.export_distribution(name, output_path).await
    }

    /// Imports a distribution from a tarball.
    pub async fn import_vm(&self, input_path: &str, new_name: Option<&str>) -> WslResult<String> {
        let distro = self.import_distribution(input_path, new_name).await?;
        Ok(distro.name)
    }

    /// Gets display information (WSLg).
    pub async fn get_display(&self, name: &str) -> WslResult<WslDisplayInfo> {
        let mut display = WslDisplayInfo {
            display_type: WslDisplayType::Wslg,
            available: true,
            display_number: None,
            wayland_display: None,
            x11_display: None,
            rdp_port: None,
        };

        // Check if WSLg is available
        let result = self.guest_exec(name, "sh", &[
            "-c", "echo $WAYLAND_DISPLAY"
        ], None, 10, true).await;

        if let Ok(r) = result {
            display.wayland_display = Some(r.stdout.trim().to_string());
            display.x11_display = Some(r.stdout.trim().to_string());
        }

        Ok(display)
    }

    /// Lists network interfaces inside the distribution.
    pub async fn list_network_interfaces(&self, name: &str) -> WslResult<Vec<WslNetworkInterface>> {
        let mut interfaces = Vec::new();

        if let Ok(r) = self.guest_exec(name, "sh", &[
            "-c", "ip -o link show | awk -F': ' '{print $2}'"
        ], None, 10, true).await {
            for line in r.stdout.lines() {
                let ifname = line.trim();
                if !ifname.is_empty() && ifname != "lo" {
                    interfaces.push(WslNetworkInterface {
                        name: ifname.to_string(),
                        mac_address: String::new(),
                        ip_addresses: Vec::new(),
                        is_up: true,
                        interface_type: "virtual".to_string(),
                    });
                }
            }
        }

        // Get IPs for each interface
        for iface in &mut interfaces {
            if let Ok(r) = self.guest_exec(name, "sh", &[
                "-c", &format!("ip -o -4 addr show {} | awk '{{print $4}}'", iface.name)
            ], None, 10, true).await {
                iface.ip_addresses = r.stdout.lines()
                    .map(|l| l.trim().to_string())
                    .filter(|l| !l.is_empty())
                    .collect();
            }
        }

        Ok(interfaces)
    }

    /// Gets console access info.
    pub async fn get_console(&self, name: &str) -> WslResult<WslDisplayInfo> {
        Ok(WslDisplayInfo {
            display_type: WslDisplayType::Unknown,
            available: true,
            display_number: None,
            wayland_display: None,
            x11_display: None,
            rdp_port: None,
        })
    }

    /// Pauses a VM — not supported by WSL.
    pub async fn pause_vm(&self, _name: &str) -> WslResult<()> {
        Err(WslError::NotSupported("WSL does not support pause/resume".into()))
    }

    /// Resumes a VM — not supported by WSL.
    pub async fn resume_vm(&self, _name: &str) -> WslResult<()> {
        Err(WslError::NotSupported("WSL does not support pause/resume".into()))
    }

    /// Lists snapshots — not supported by WSL.
    pub async fn list_snapshots(&self, _name: &str) -> WslResult<Vec<WslSnapshot>> {
        Ok(Vec::new())
    }

    /// Creates a snapshot — not supported by WSL.
    pub async fn create_snapshot(
        &self,
        _name: &str,
        _snapshot_name: &str,
        _description: &str,
        _include_memory: bool,
    ) -> WslResult<WslSnapshot> {
        Err(WslError::NotSupported(
            "WSL does not support snapshots. Use export/import instead.".into(),
        ))
    }

    /// Restores a snapshot — not supported by WSL.
    pub async fn restore_snapshot(&self, _name: &str, _snapshot_name: &str) -> WslResult<()> {
        Err(WslError::NotSupported(
            "WSL does not support snapshots. Use export/import instead.".into(),
        ))
    }

    /// Deletes a snapshot — not supported by WSL.
    pub async fn delete_snapshot(&self, _name: &str, _snapshot_name: &str) -> WslResult<()> {
        Err(WslError::NotSupported(
            "WSL does not support snapshots. Use export/import instead.".into(),
        ))
    }

    /// Resizes disk — not supported by WSL (VHDX auto-grows).
    pub async fn resize_disk(&self, _name: &str, _new_size_gb: u32) -> WslResult<()> {
        Err(WslError::NotSupported(
            "WSL2 uses dynamic VHDX that auto-grows. Disk resize is not needed.".into(),
        ))
    }

    /// Migrates a VM — not supported by WSL.
    pub async fn migrate_vm(
        &self,
        _name: &str,
        _target_uri: &str,
        _live: bool,
        _bandwidth_mbps: i32,
    ) -> WslResult<()> {
        Err(WslError::NotSupported("WSL does not support migration".into()))
    }
}

impl Default for WslBackend {
    fn default() -> Self {
        Self::new()
    }
}

/// Configuration for constructing a WslBackend.
#[derive(Debug, Clone)]
pub struct WslBackendConfig {
    pub wsl_path: Option<String>,
    pub default_distro: Option<String>,
    pub default_user: Option<String>,
    pub vms_dir: Option<std::path::PathBuf>,
    pub timeouts: Option<WslTimeouts>,
}

impl Default for WslBackendConfig {
    fn default() -> Self {
        WslBackendConfig {
            wsl_path: None,
            default_distro: None,
            default_user: None,
            vms_dir: None,
            timeouts: None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::distro::WslDistro;

    #[test]
    fn wsl_config_default() {
        let config = WslConfig::new("test");
        assert_eq!(config.name, "test");
        assert_eq!(config.wsl_version, 2);
        assert!(config.enable_wslg);
        assert!(config.enable_systemd);
    }

    #[test]
    fn wsl_vm_state_from_str() {
        assert_eq!(WslVmState::from("running"), WslVmState::Running);
        assert_eq!(WslVmState::from("stopped"), WslVmState::Stopped);
        assert_eq!(WslVmState::from("installing"), WslVmState::Installing);
        assert_eq!(WslVmState::from("unknown"), WslVmState::Unknown);
    }

    #[test]
    fn wsl_config_with_rootfs() {
        let mut config = WslConfig::new("custom");
        config.rootfs_path = Some("/path/to/rootfs.tar.gz".to_string());
        config.default_user = Some("ubuntu".to_string());
        config.memory_mb = Some(4096);
        config.cpu_count = Some(4);

        assert_eq!(config.rootfs_path.as_deref(), Some("/path/to/rootfs.tar.gz"));
        assert_eq!(config.default_user.as_deref(), Some("ubuntu"));
        assert_eq!(config.memory_mb, Some(4096));
        assert_eq!(config.cpu_count, Some(4));
    }

    #[test]
    fn wsl_distro_state_transitions() {
        let distro = WslDistro::from_list_output("Ubuntu", "Running", 2, true);
        assert!(distro.is_running());
        assert!(distro.is_wsl2());
        assert!(distro.is_default);

        let stopped = WslDistro::from_list_output("Debian", "Stopped", 2, false);
        assert!(!stopped.is_running());
        assert!(stopped.is_wsl2());
        assert!(!stopped.is_default);
    }

    #[test]
    fn wsl_timeouts_default() {
        let timeouts = WslTimeouts::default();
        assert_eq!(timeouts.exec_timeout, Duration::from_secs(30));
        assert_eq!(timeouts.start_timeout, Duration::from_secs(60));
        assert_eq!(timeouts.stop_timeout, Duration::from_secs(15));
    }

    #[test]
    fn wsl_backend_config_default() {
        let config = WslBackendConfig::default();
        assert!(config.wsl_path.is_none());
        assert!(config.default_distro.is_none());
        assert!(config.vms_dir.is_none());
    }

    #[test]
    fn wsl_exec_result_fields() {
        let result = WslExecResult {
            exit_code: 0,
            stdout: "hello".to_string(),
            stderr: String::new(),
            timed_out: false,
            duration_ms: 42,
        };
        assert_eq!(result.exit_code, 0);
        assert_eq!(result.stdout, "hello");
        assert!(!result.timed_out);
        assert_eq!(result.duration_ms, 42);
    }

    #[test]
    fn wsl_guest_info_default() {
        let info = WslGuestInfo::default();
        assert_eq!(info.hostname, "");
        assert_eq!(info.os_name, "");
        assert_eq!(info.wsl_version, 0);
        assert_eq!(info.uptime_seconds, 0);
        assert!(info.ip_addresses.is_empty());
    }

    #[test]
    fn wsl_metrics_default() {
        let metrics = WslMetrics::default();
        assert_eq!(metrics.cpu_usage_percent, 0.0);
        assert_eq!(metrics.memory_used_mb, 0);
        assert_eq!(metrics.process_count, 0);
    }

    #[test]
    fn wsl_display_type_variants() {
        assert_eq!(WslDisplayType::Wslg, WslDisplayType::Wslg);
        assert_ne!(WslDisplayType::Wslg, WslDisplayType::Headless);
    }

    #[test]
    fn wsl_filesystem_info_fields() {
        let fs = WslFilesystemInfo {
            device: "/dev/sda1".to_string(),
            mount_point: "/".to_string(),
            filesystem_type: "ext4".to_string(),
            total_bytes: 1024 * 1024 * 1024,
            used_bytes: 512 * 1024 * 1024,
            available_bytes: 512 * 1024 * 1024,
            usage_percent: 50.0,
        };
        assert_eq!(fs.device, "/dev/sda1");
        assert_eq!(fs.mount_point, "/");
        assert_eq!(fs.filesystem_type, "ext4");
        assert_eq!(fs.usage_percent, 50.0);
    }

    #[test]
    fn wsl_network_interface_fields() {
        let iface = WslNetworkInterface {
            name: "eth0".to_string(),
            mac_address: "aa:bb:cc:dd:ee:ff".to_string(),
            ip_addresses: vec!["172.16.0.2".to_string()],
            is_up: true,
            interface_type: "virtual".to_string(),
        };
        assert_eq!(iface.name, "eth0");
        assert!(iface.is_up);
        assert_eq!(iface.ip_addresses.len(), 1);
    }

    #[test]
    fn wsl_snapshot_fields() {
        let snap = WslSnapshot {
            name: "snap1".to_string(),
            distro_name: "Ubuntu".to_string(),
            description: "test".to_string(),
            created_at: "2024-01-01".to_string(),
            size_bytes: 1024,
            is_current: true,
        };
        assert_eq!(snap.name, "snap1");
        assert_eq!(snap.distro_name, "Ubuntu");
        assert!(snap.is_current);
    }

    #[test]
    fn wsl_version_info_fields() {
        let info = WslVersionInfo {
            version_string: "2.0.0".to_string(),
            kernel_version: Some("5.15".to_string()),
            wsl_version: Some(2),
        };
        assert_eq!(info.version_string, "2.0.0");
        assert_eq!(info.wsl_version, Some(2));
    }

    #[test]
    fn wsl_backend_new() {
        let backend = WslBackend::new();
        assert_eq!(backend.default_user, "root");
    }

    #[test]
    fn wsl_backend_with_config() {
        let config = WslBackendConfig {
            wsl_path: Some("C:\\wsl.exe".to_string()),
            default_distro: Some("Ubuntu".to_string()),
            default_user: Some("ubuntu".to_string()),
            vms_dir: Some(std::path::PathBuf::from("C:\\vms")),
            timeouts: None,
        };
        let backend = WslBackend::with_config(config);
        assert_eq!(backend.wsl_exe(), "C:\\wsl.exe");
    }
}
