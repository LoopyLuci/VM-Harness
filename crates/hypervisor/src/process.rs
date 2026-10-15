use std::process::Stdio;
use tokio::io::AsyncWriteExt;
use tokio::process::{Child, Command};
use tokio::time::{timeout, Duration};

use crate::error::{WslError, WslResult};
use crate::types::WslExecResult;
use tracing::{debug, info, instrument, warn};

pub struct WslProcess {
    child: Option<Child>,
    distro_name: String,
}

impl WslProcess {
    pub fn spawn(distro_name: &str, args: &[&str]) -> WslResult<Self> {
        let mut cmd = Command::new("wsl.exe");
        cmd.arg("-d")
            .arg(distro_name)
            .arg("-e")
            .args(args)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }

        let child = cmd.spawn()?;
        Ok(WslProcess { child: Some(child), distro_name: distro_name.to_string() })
    }

    pub async fn wait_with_output(mut self) -> WslResult<(std::process::ExitStatus, Vec<u8>, Vec<u8>)> {
        let child = self.child.take().unwrap();
        let output = child.wait_with_output().await?;
        Ok((output.status, output.stdout, output.stderr))
    }

    pub fn pid(&self) -> Option<u32> {
        self.child.as_ref().and_then(|c| c.id())
    }

    pub async fn terminate(&mut self) -> WslResult<()> {
        if let Some(pid) = self.pid() {
            debug!(pid, "Terminating WSL process");
        }
        if let Some(ref mut child) = self.child {
            let _ = child.start_kill();
            let _ = child.wait().await;
        }
        self.child = None;
        Ok(())
    }
}

impl Drop for WslProcess {
    fn drop(&mut self) {
        if self.child.is_some() {
            warn!(distro = %self.distro_name, "WSL process not cleaned up properly");
        }
    }
}

#[derive(Debug, Default)]
pub struct WslCommand {
    distro: Option<String>,
    user: Option<String>,
    args: Vec<String>,
    env_vars: Vec<(String, String)>,
    working_dir: Option<String>,
    stdin_data: Option<Vec<u8>>,
    timeout: Option<Duration>,
}

impl WslCommand {
    pub fn new() -> Self {
        WslCommand::default()
    }

    pub fn distro(mut self, name: &str) -> Self {
        self.distro = Some(name.to_string());
        self
    }

    pub fn user(mut self, user: &str) -> Self {
        self.user = Some(user.to_string());
        self
    }

    pub fn arg(mut self, arg: &str) -> Self {
        self.args.push(arg.to_string());
        self
    }

    pub fn args(mut self, args: &[&str]) -> Self {
        self.args.extend(args.iter().map(|s| s.to_string()));
        self
    }

    pub fn env(mut self, key: &str, value: &str) -> Self {
        self.env_vars.push((key.to_string(), value.to_string()));
        self
    }

    pub fn working_dir(mut self, dir: &str) -> Self {
        self.working_dir = Some(dir.to_string());
        self
    }

    pub fn stdin(mut self, data: &[u8]) -> Self {
        self.stdin_data = Some(data.to_vec());
        self
    }

    pub fn timeout(mut self, duration: Duration) -> Self {
        self.timeout = Some(duration);
        self
    }

    #[instrument(skip(self), fields(distro = ?self.distro, args = ?self.args))]
    pub async fn execute(&self) -> WslResult<WslExecResult> {
        let start = std::time::Instant::now();
        let mut cmd = Command::new("wsl.exe");

        if let Some(ref distro) = self.distro {
            cmd.arg("-d").arg(distro);
        }
        if let Some(ref user) = self.user {
            cmd.arg("-u").arg(user);
        }
        if let Some(ref dir) = self.working_dir {
            cmd.arg("--cd").arg(dir);
        }
        for (key, value) in &self.env_vars {
            cmd.arg("--env").arg(format!("{}={}", key, value));
        }
        if !self.args.is_empty() {
            cmd.arg("--exec");
            cmd.arg(&self.args.join(" "));
        }

        cmd.stdin(if self.stdin_data.is_some() { Stdio::piped() } else { Stdio::null() })
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }

        debug!(?cmd, "Spawning wsl.exe");
        let mut child = cmd.spawn()?;

        if let Some(ref data) = self.stdin_data {
            if let Some(ref mut stdin) = child.stdin {
                if let Err(e) = stdin.write_all(data).await {
                    drop(child.stdin.take());
                    let _ = child.start_kill();
                    let _ = child.wait().await;
                    return Err(WslError::Io(e));
                }
            }
        }

        let result = if let Some(t) = self.timeout {
            match timeout(t, child.wait_with_output()).await {
                Ok(Ok(output)) => {
                    let duration_ms = start.elapsed().as_millis() as u64;
                    WslExecResult {
                        exit_code: output.status.code().unwrap_or(-1),
                        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
                        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
                        timed_out: false,
                        duration_ms,
                    }
                }
                Ok(Err(e)) => {
                    return Err(WslError::Io(e));
                }
                Err(_) => {
                    WslExecResult {
                        exit_code: -1,
                        stdout: String::new(),
                        stderr: format!("Timed out after {}s", t.as_secs()),
                        timed_out: true,
                        duration_ms: t.as_millis() as u64,
                    }
                }
            }
        } else {
            match child.wait_with_output().await {
                Ok(output) => {
                    let duration_ms = start.elapsed().as_millis() as u64;
                    WslExecResult {
                        exit_code: output.status.code().unwrap_or(-1),
                        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
                        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
                        timed_out: false,
                        duration_ms,
                    }
                }
                Err(e) => {
                    return Err(WslError::Io(e));
                }
            }
        };

        info!(exit_code = result.exit_code, duration_ms = result.duration_ms, "wsl.exe completed");
        Ok(result)
    }

    pub async fn execute_bytes(&self) -> WslResult<(i32, Vec<u8>)> {
        let mut cmd = Command::new("wsl.exe");
        if let Some(ref distro) = self.distro {
            cmd.arg("-d").arg(distro);
        }
        if let Some(ref user) = self.user {
            cmd.arg("-u").arg(user);
        }
        cmd.arg("--exec");
        cmd.arg(&self.args.join(" "));
        cmd.stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }

        let output = cmd.output().await?;
        Ok((output.status.code().unwrap_or(-1), output.stdout))
    }
}
