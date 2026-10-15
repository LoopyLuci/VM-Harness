//! PyO3 bindings for the WSL backend.
//!
//! Exposes the WSL hypervisor backend to Python through PyO3, enabling
//! seamless integration with the existing VM-Harness Python ecosystem.

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use vmharness_hypervisor::backend::{WslBackend, WslBackendConfig};
use vmharness_hypervisor::types::*;

/// Python-facing WSL backend wrapper.
#[pyclass(name = "WslBackend", module = "vmharness_supervisor")]
pub struct PyWslBackend {
    inner: WslBackend,
}

#[pymethods]
impl PyWslBackend {
    /// Creates a new WSL backend.
    #[new]
    #[pyo3(signature = (config=None))]
    fn new(config: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        let backend_config = config
            .and_then(|d| parse_backend_config(d).ok())
            .unwrap_or_default();

        Ok(PyWslBackend {
            inner: WslBackend::with_config(backend_config),
        })
    }

    /// Returns whether WSL is available on this system.
    #[getter]
    fn is_available(&self) -> bool {
        true
    }

    /// Returns the display name.
    #[getter]
    fn display_name(&self) -> String {
        "Windows Subsystem for Linux (WSL)".to_string()
    }

    /// Returns the default name.
    #[getter]
    fn default_name(&self) -> String {
        "wsl".to_string()
    }

    /// Returns supported features as a Python set.
    #[getter]
    fn supported_features(&self) -> PyResult<Py<PyList>> {
        let features = vec![
            "create", "destroy", "start", "stop", "status", "list",
            "exec", "export", "import", "console", "guest_agent",
            "metrics", "network", "display",
        ];
        unsafe {
            let py = Python::assume_attached();
            PyList::new(py, features).map(|l| l.unbind())
        }
    }

    /// Lists all WSL distributions.
    fn list_vms<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let vms = rt.block_on(async {
            self.inner.list_vms().await.unwrap_or_default()
        });
        PyList::new(py, vms)
    }

    /// Finds a VM by name.
    fn find_vm(&self, name: &str) -> PyResult<bool> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        Ok(rt.block_on(async {
            self.inner.find_vm(name).await.unwrap_or(false)
        }))
    }

    /// Creates a new WSL distribution.
    #[pyo3(signature = (name, rootfs=None, user=None))]
    fn create_vm(
        &self,
        name: &str,
        rootfs: Option<&str>,
        user: Option<&str>,
    ) -> PyResult<String> {
        let mut config = WslConfig::new(name);
        config.rootfs_path = rootfs.map(|s| s.to_string());
        config.default_user = user.map(|s| s.to_string());

        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.create_vm(&config).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Destroys a WSL distribution.
    fn destroy_vm(&self, name: &str) -> PyResult<()> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.destroy_vm(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Starts a WSL distribution.
    fn start_vm(&self, name: &str) -> PyResult<()> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.start_vm(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Stops a WSL distribution.
    #[pyo3(signature = (name, force=false))]
    fn stop_vm(&self, name: &str, force: bool) -> PyResult<()> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.stop_vm(name, force).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Gets the status of a distribution.
    fn get_status<'py>(&self, py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyDict>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let status = rt.block_on(async {
            self.inner.get_status(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let dict = PyDict::new(py);
        dict.set_item("name", status.name)?;
        dict.set_item("state", format!("{:?}", status.state))?;
        dict.set_item("version", status.version)?;
        dict.set_item("is_default", status.is_default)?;
        dict.set_item("pid", status.pid)?;
        dict.set_item("ip_address", status.ip_address)?;
        dict.set_item("uptime_seconds", status.uptime_seconds)?;
        dict.set_item("memory_used_mb", status.memory_used_mb)?;
        dict.set_item("memory_total_mb", status.memory_total_mb)?;
        dict.set_item("cpu_usage_percent", status.cpu_usage_percent)?;
        Ok(dict)
    }

    /// Executes a command inside the distribution.
    #[pyo3(signature = (name, command, args=None, timeout=30))]
    fn guest_exec<'py>(
        &self,
        py: Python<'py>,
        name: &str,
        command: &str,
        args: Option<Vec<String>>,
        timeout: u64,
    ) -> PyResult<Bound<'py, PyDict>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let arg_refs: Vec<&str> = args.as_ref()
            .map(|v| v.iter().map(|s| s.as_str()).collect())
            .unwrap_or_default();

        let result = rt.block_on(async {
            self.inner.guest_exec(name, command, &arg_refs, None, timeout, true).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let dict = PyDict::new(py);
        dict.set_item("exit_code", result.exit_code)?;
        dict.set_item("stdout", result.stdout)?;
        dict.set_item("stderr", result.stderr)?;
        dict.set_item("timed_out", result.timed_out)?;
        dict.set_item("duration_ms", result.duration_ms)?;
        Ok(dict)
    }

    /// Gets guest OS information.
    fn guest_info<'py>(&self, py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyDict>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let info = rt.block_on(async {
            self.inner.guest_info(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let dict = PyDict::new(py);
        dict.set_item("hostname", info.hostname)?;
        dict.set_item("os_name", info.os_name)?;
        dict.set_item("kernel_version", info.kernel_version)?;
        dict.set_item("timezone", info.timezone)?;
        dict.set_item("ip_addresses", PyList::new(py, &info.ip_addresses)?)?;
        dict.set_item("uptime_seconds", info.uptime_seconds)?;
        dict.set_item("logged_in_users", PyList::new(py, &info.logged_in_users)?)?;
        dict.set_item("load_average", PyList::new(py, info.load_average.to_vec())?)?;
        dict.set_item("total_processes", info.total_processes)?;
        dict.set_item("wsl_version", info.wsl_version)?;
        Ok(dict)
    }

    /// Reads a file from the guest.
    fn guest_file_read(&self, name: &str, path: &str) -> PyResult<Vec<u8>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.guest_file_read(name, path).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Writes a file inside the guest.
    fn guest_file_write(&self, name: &str, path: &str, data: &[u8]) -> PyResult<()> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.guest_file_write(name, path, data).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Gets real-time metrics.
    fn get_metrics<'py>(&self, py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyDict>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let metrics = rt.block_on(async {
            self.inner.get_metrics(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let dict = PyDict::new(py);
        dict.set_item("timestamp", metrics.timestamp)?;
        dict.set_item("cpu_usage_percent", metrics.cpu_usage_percent)?;
        dict.set_item("memory_used_mb", metrics.memory_used_mb)?;
        dict.set_item("memory_total_mb", metrics.memory_total_mb)?;
        dict.set_item("memory_available_mb", metrics.memory_available_mb)?;
        dict.set_item("process_count", metrics.process_count)?;
        dict.set_item("uptime_seconds", metrics.uptime_seconds)?;
        Ok(dict)
    }

    /// Exports a distribution.
    fn export_vm(&self, name: &str, output_path: &str) -> PyResult<()> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.export_vm(name, output_path).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Imports a distribution.
    #[pyo3(signature = (input_path, new_name=None))]
    fn import_vm(&self, input_path: &str, new_name: Option<&str>) -> PyResult<String> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        rt.block_on(async {
            self.inner.import_vm(input_path, new_name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })
    }

    /// Lists network interfaces.
    fn list_network_interfaces<'py>(&self, py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyList>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let interfaces = rt.block_on(async {
            self.inner.list_network_interfaces(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let list = PyList::empty(py);
        for iface in interfaces {
            let dict = PyDict::new(py);
            dict.set_item("name", iface.name)?;
            dict.set_item("ip_addresses", PyList::new(py, iface.ip_addresses)?)?;
            dict.set_item("is_up", iface.is_up)?;
            dict.set_item("interface_type", iface.interface_type)?;
            list.append(dict)?;
        }
        Ok(list)
    }

    /// Gets display info.
    fn get_display<'py>(&self, py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyDict>> {
        let rt = tokio::runtime::Runtime::new().unwrap();
        let display = rt.block_on(async {
            self.inner.get_display(name).await
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
        })?;

        let dict = PyDict::new(py);
        dict.set_item("display_type", format!("{:?}", display.display_type))?;
        dict.set_item("available", display.available)?;
        dict.set_item("wayland_display", display.wayland_display)?;
        dict.set_item("x11_display", display.x11_display)?;
        Ok(dict)
    }
}

fn parse_backend_config(dict: &Bound<'_, PyDict>) -> PyResult<WslBackendConfig> {
    let mut config = WslBackendConfig::default();

    if let Ok(v) = dict.get_item("wsl_path") {
        config.wsl_path = v.and_then(|v| v.extract::<String>().ok());
    }
    if let Ok(v) = dict.get_item("default_distro") {
        config.default_distro = v.and_then(|v| v.extract::<String>().ok());
    }
    if let Ok(v) = dict.get_item("default_user") {
        config.default_user = v.and_then(|v| v.extract::<String>().ok());
    }
    if let Ok(v) = dict.get_item("vms_dir") {
        if let Some(s) = v.and_then(|v| v.extract::<String>().ok()) {
            config.vms_dir = Some(std::path::PathBuf::from(s));
        }
    }

    Ok(config)
}
