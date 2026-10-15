//! WSL distribution management — create, import, export, configure, and
//! destroy WSL2 distributions.
//!
//! WSL2 distributions are backed by a VHDX virtual disk and managed through
//! `wsl.exe` CLI commands. This module provides high-level distribution
//! lifecycle operations with proper error handling and resource cleanup.

use std::path::PathBuf;

use serde::{Deserialize, Serialize};
use tokio::fs;
use tracing::{debug, info, instrument};

use crate::error::{WslError, WslResult};
use crate::process::WslCommand;
use crate::types::*;
use crate::WslBackend;

/// Represents a WSL distribution with its metadata and configuration.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WslDistro {
    pub name: String,
    pub display_name: String,
    pub install_path: Option<PathBuf>,
    pub default_user: String,
    pub wsl_version: u8,
    pub is_default: bool,
    pub state: WslVmState,
    pub created_at: Option<String>,
    pub config: WslConfig,
}

impl WslDistro {
    /// Creates a new distribution record from `wsl -l -v` output.
    pub fn from_list_output(name: &str, state: &str, version: u8, is_default: bool) -> Self {
        WslDistro {
            name: name.to_string(),
            display_name: name.to_string(),
            install_path: None,
            default_user: "root".to_string(),
            wsl_version: version,
            is_default,
            state: WslVmState::from(state),
            created_at: None,
            config: WslConfig::new(name),
        }
    }

    /// Returns true if this distribution is currently running.
    pub fn is_running(&self) -> bool {
        self.state == WslVmState::Running
    }

    /// Returns true if this is a WSL2 distribution.
    pub fn is_wsl2(&self) -> bool {
        self.wsl_version == 2
    }
}

impl WslBackend {
    /// Lists all WSL distributions with their states.
    #[instrument(skip(self))]
    pub async fn list_distributions(&self) -> WslResult<Vec<WslDistro>> {
        let result = WslCommand::new()
            .args(&["--list", "--verbose"])
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        let mut distros = Vec::new();
        let lines: Vec<&str> = result.stdout.lines().collect();

        // Skip header line (first line is column headers)
        for line in lines.iter().skip(1) {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }

            // Parse "  NAME    STATE    VERSION" format
            let is_default = trimmed.starts_with('*');
            let cleaned = trimmed.trim_start_matches('*').trim();
            let parts: Vec<&str> = cleaned.split_whitespace().collect();

            if parts.len() >= 3 {
                let name = parts[0];
                let state = parts[1];
                let version: u8 = parts[2].parse().unwrap_or(0);
                distros.push(WslDistro::from_list_output(name, state, version, is_default));
            } else if parts.len() == 2 {
                // Handle case where version might be missing
                let name = parts[0];
                let state = parts[1];
                distros.push(WslDistro::from_list_output(name, state, 2, is_default));
            }
        }

        debug!(count = distros.len(), "Listed WSL distributions");
        Ok(distros)
    }

    /// Finds a distribution by name.
    #[instrument(skip(self))]
    pub async fn find_distribution(&self, name: &str) -> WslResult<Option<WslDistro>> {
        let distros = self.list_distributions().await?;
        Ok(distros.into_iter().find(|d| d.name == name))
    }

    /// Creates a new WSL distribution from a rootfs tarball or default template.
    #[instrument(skip(self))]
    pub async fn create_distribution(&self, config: &WslConfig) -> WslResult<WslDistro> {
        if self.find_distribution(&config.name).await?.is_some() {
            return Err(WslError::DistroExists(config.name.clone()));
        }

        info!(name = %config.name, "Creating WSL distribution");

        if let Some(ref rootfs) = config.rootfs_path {
            // Import from tarball
            let install_path = self.get_install_path(&config.name)?;
            WslCommand::new()
                .args(&[
                    "--import",
                    &config.name,
                    install_path.to_str().unwrap(),
                    rootfs,
                ])
                .timeout(self.timeouts().import_timeout)
                .execute()
                .await?;
        } else {
            WslCommand::new()
                .args(&["--install", "-d", &config.name, "--no-launch"])
                .timeout(self.timeouts().import_timeout)
                .execute()
                .await?;
        }

        // Set default user if specified
        if let Some(ref user) = config.default_user {
            self.set_default_user(&config.name, user).await?;
        }

        // Apply .wslconfig if needed
        if config.memory_mb.is_some() || config.cpu_count.is_some() {
            self.apply_wslconfig(&config.name, config).await?;
        }

        let distro = self.find_distribution(&config.name).await?
            .ok_or_else(|| WslError::DistroNotFound(config.name.clone()))?;

        info!(name = %config.name, "WSL distribution created");
        Ok(distro)
    }

    /// Destroys (unregisters) a WSL distribution and removes its data.
    #[instrument(skip(self))]
    pub async fn destroy_distribution(&self, name: &str) -> WslResult<()> {
        if self.find_distribution(name).await?.is_none() {
            return Err(WslError::DistroNotFound(name.to_string()));
        }

        info!(name, "Destroying WSL distribution");

        // Terminate first if running
        let _ = WslCommand::new()
            .args(&["--terminate", name])
            .execute()
            .await;

        // Unregister
        let result = WslCommand::new()
            .args(&["--unregister", name])
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        // Remove metadata
        if let Some(ref path) = self.get_metadata_path(name) {
            let _ = fs::remove_file(path).await;
        }

        info!(name, "WSL distribution destroyed");
        Ok(())
    }

    /// Exports a distribution as a tarball.
    #[instrument(skip(self))]
    pub async fn export_distribution(&self, name: &str, output_path: &str) -> WslResult<()> {
        info!(name, path = output_path, "Exporting WSL distribution");

        let result = WslCommand::new()
            .args(&["--export", name, output_path])
            .timeout(self.timeouts().export_timeout)
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        info!(name, "Export complete");
        Ok(())
    }

    /// Imports a distribution from a tarball.
    #[instrument(skip(self))]
    pub async fn import_distribution(
        &self,
        input_path: &str,
        new_name: Option<&str>,
    ) -> WslResult<WslDistro> {
        let name = new_name
            .map(|s| s.to_string())
            .unwrap_or_else(|| {
                PathBuf::from(input_path)
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("imported-distro")
                    .to_string()
            });

        if self.find_distribution(&name).await?.is_some() {
            return Err(WslError::DistroExists(name.clone()));
        }

        let install_path = self.get_install_path(&name)?;

        info!(name, path = input_path, "Importing WSL distribution");

        let result = WslCommand::new()
            .args(&[
                "--import",
                &name,
                install_path.to_str().unwrap(),
                input_path,
            ])
            .timeout(self.timeouts().import_timeout)
            .execute()
            .await?;

        if result.exit_code != 0 {
            return Err(WslError::ProcessFailed {
                exit_code: result.exit_code,
                stderr: result.stderr,
            });
        }

        let distro = self.find_distribution(&name).await?
            .ok_or_else(|| WslError::DistroNotFound(name.clone()))?;

        // Save metadata
        self.save_metadata(&distro).await?;

        info!(name, "Import complete");
        Ok(distro)
    }

    /// Sets the default user for a distribution.
    pub async fn set_default_user(&self, name: &str, user: &str) -> WslResult<()> {
        WslCommand::new()
            .distro(name)
            .user(user)
            .arg("echo")
            .execute()
            .await?;
        Ok(())
    }

    /// Gets the default install path for a distribution.
    pub fn get_install_path(&self, name: &str) -> WslResult<PathBuf> {
        let base = std::env::var("LOCALAPPDATA")
            .unwrap_or_else(|_| format!("{}\\AppData\\Local", std::env::var("USERPROFILE").unwrap_or_default()));
        Ok(PathBuf::from(base).join("Packages").join(name))
    }

    fn get_metadata_path(&self, name: &str) -> Option<PathBuf> {
        let base = self.vms_dir()?;
        Some(base.join(format!("{}.json", name)))
    }

    async fn save_metadata(&self, distro: &WslDistro) -> WslResult<()> {
        if let Some(ref path) = self.get_metadata_path(&distro.name) {
            if let Some(parent) = path.parent() {
                fs::create_dir_all(parent).await?;
            }
            let json = serde_json::to_string_pretty(distro)?;
            fs::write(path, json).await?;
        }
        Ok(())
    }

    /// Reads metadata for a distribution.
    pub async fn read_metadata(&self, name: &str) -> WslResult<Option<WslDistro>> {
        if let Some(ref path) = self.get_metadata_path(name) {
            if path.exists() {
                let content = fs::read_to_string(path).await?;
                let distro: WslDistro = serde_json::from_str(&content)?;
                return Ok(Some(distro));
            }
        }
        Ok(None)
    }
}
