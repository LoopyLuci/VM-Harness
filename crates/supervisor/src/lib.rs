use pyo3::prelude::*;
use pyo3::types::PyDict;

pub mod wsl_backend;

#[pyclass]
pub struct QemuSupervisor {
    name: String,
    state: std::sync::Mutex<String>,
    pid: std::sync::Mutex<Option<u32>>,
}

#[pymethods]
impl QemuSupervisor {
    #[new]
    fn new(name: String) -> Self {
        Self {
            name,
            state: std::sync::Mutex::new("stopped".to_string()),
            pid: std::sync::Mutex::new(None),
        }
    }

    fn start(&self) -> PyResult<String> {
        let mut s = self
            .state
            .lock()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        *s = "booting".to_string();
        *s = "running".to_string();
        Ok("started".to_string())
    }

    fn stop(&self) -> PyResult<String> {
        let mut s = self
            .state
            .lock()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        *s = "stopped".to_string();
        Ok("stopped".to_string())
    }

    fn info<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("name", &self.name)?;
        let state = self
            .state
            .lock()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        dict.set_item("state", state.clone())?;
        let pid = self
            .pid
            .lock()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        if let Some(p) = *pid {
            dict.set_item("pid", p)?;
        }
        Ok(dict)
    }

    fn state<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let state = self
            .state
            .lock()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        let dict = PyDict::new(py);
        dict.set_item("name", &self.name)?;
        dict.set_item("state", state.clone())?;
        Ok(dict)
    }
}

#[pymodule]
fn vmharness_supervisor(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<QemuSupervisor>()?;
    m.add_class::<wsl_backend::PyWslBackend>()?;
    Ok(())
}
