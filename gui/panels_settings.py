"""Settings panel — all configurable options grouped by category.

Provides form-based editing for QEMU binary, VM disk/ISO, RAM, CPUs,
display, SSH, QMP, logging, transport, and auth settings.
Changes are saved to .env and take effect on next server restart.
"""

from __future__ import annotations

import json
import asyncio
from pathlib import Path
from typing import Any

from gui.theme import T
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QGroupBox,
    QGridLayout,
    QLineEdit,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QCheckBox,
    QTabWidget,
    QMessageBox,
    QFileDialog,
    QSizePolicy,
)

from gui.widgets import Card, TextInput
from gui.settings_schema import load_settings, save_settings, migrate_settings


class SettingsPanel(QWidget):
    """All configurable settings organized by category."""

    #: Path to the JSON settings file (managed by settings_schema)
    JSON_SETTINGS_PATH = "gui/settings.json"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: #0f172a;")
        self._json_settings: dict[str, Any] = load_settings(self.JSON_SETTINGS_PATH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Tab widget for categories
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                background: #0f172a;
                border: 1px solid #334155;
                border-radius: 8px;
            }
            QTabBar::tab {
                background: #1e293b;
                color: #64748b;
                border: 1px solid #334155;
                border-bottom: none;
                padding: 8px 16px;
                font-size: 12px;
                min-width: 80px;
            }
            QTabBar::tab:selected {
                background: #1e3a5f;
                color: #60a5fa;
                border-color: #3b82f6;
            }
            QTabBar::tab:!selected:hover {
                background: #1e293b;
                color: #94a3b8;
            }
        """)
        layout.addWidget(self.tabs)

        # ── QEMU Settings Tab ──────────────────────────────────────────────────
        qemu_tab = QWidget()
        qemu_tab.setStyleSheet("background: #0f172a;")
        qemu_layout = QVBoxLayout(qemu_tab)
        qemu_layout.setContentsMargins(12, 12, 12, 12)
        qemu_layout.setSpacing(8)

        qemu_card = Card("QEMU Configuration")
        qemu_layout.addWidget(qemu_card)

        # QEMU Binary
        bin_row = QWidget()
        bin_row_layout = QHBoxLayout(bin_row)
        bin_row_layout.setContentsMargins(0, 0, 0, 0)
        bin_row_layout.setSpacing(8)
        bin_label = QLabel("QEMU Binary:")
        bin_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        bin_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        bin_row_layout.addWidget(bin_label)
        self.qemu_bin_input = TextInput("C:/Program Files/qemu/qemu-system-x86_64.exe")
        self.qemu_bin_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        bin_row_layout.addWidget(self.qemu_bin_input)
        bin_row_layout.addStretch()
        qemu_card.content_layout.addWidget(bin_row)

        # QEMU args
        args_row = QWidget()
        args_row_layout = QHBoxLayout(args_row)
        args_row_layout.setContentsMargins(0, 0, 0, 0)
        args_row_layout.setSpacing(8)
        args_label = QLabel("Extra QEMU Args:")
        args_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        args_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        args_row_layout.addWidget(args_label)
        self.qemu_args_input = TextInput("-machine q35,kernel_platform=")
        self.qemu_args_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        args_row_layout.addWidget(self.qemu_args_input)
        args_row_layout.addStretch()
        qemu_card.content_layout.addWidget(args_row)

        qemu_layout.addStretch()

        self.tabs.addTab(qemu_tab, "QEMU")

        # ── VM Settings Tab ────────────────────────────────────────────────────
        vm_tab = QWidget()
        vm_tab.setStyleSheet("background: #0f172a;")
        vm_layout = QVBoxLayout(vm_tab)
        vm_layout.setContentsMargins(12, 12, 12, 12)
        vm_layout.setSpacing(8)

        vm_card = Card("Virtual Machine Configuration")
        vm_layout.addWidget(vm_card)

        # VM Name
        name_row = QWidget()
        name_row_layout = QHBoxLayout(name_row)
        name_row_layout.setContentsMargins(0, 0, 0, 0)
        name_row_layout.setSpacing(8)
        name_label = QLabel("VM Name:")
        name_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        name_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        name_row_layout.addWidget(name_label)
        self.vm_name_input = TextInput("omarchy-vm")
        self.vm_name_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        name_row_layout.addWidget(self.vm_name_input)
        name_row_layout.addStretch()
        vm_card.content_layout.addWidget(name_row)

        # Disk
        disk_row = QWidget()
        disk_row_layout = QHBoxLayout(disk_row)
        disk_row_layout.setContentsMargins(0, 0, 0, 0)
        disk_row_layout.setSpacing(8)
        disk_label = QLabel("Disk Path:")
        disk_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        disk_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        disk_row_layout.addWidget(disk_label)
        self.disk_input = TextInput("C:/Users/Server/Virtual Machines/omarchy-vm/disk.qcow2")
        self.disk_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        disk_row_layout.addWidget(self.disk_input)
        disk_row_layout.addStretch()
        vm_card.content_layout.addWidget(disk_row)

        # ISO
        iso_row = QWidget()
        iso_row_layout = QHBoxLayout(iso_row)
        iso_row_layout.setContentsMargins(0, 0, 0, 0)
        iso_row_layout.setSpacing(8)
        iso_label = QLabel("ISO Path:")
        iso_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        iso_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        iso_row_layout.addWidget(iso_label)
        self.iso_input = TextInput("(no ISO — disk has OS installed)")
        self.iso_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        iso_row_layout.addWidget(self.iso_input)
        iso_row_layout.addStretch()
        vm_card.content_layout.addWidget(iso_row)

        # RAM
        ram_row = QWidget()
        ram_row_layout = QHBoxLayout(ram_row)
        ram_row_layout.setContentsMargins(0, 0, 0, 0)
        ram_row_layout.setSpacing(8)
        ram_label = QLabel("RAM (MB):")
        ram_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        ram_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        ram_row_layout.addWidget(ram_label)
        self.ram_spin = QSpinBox()
        self.ram_spin.setRange(512, 65536)
        self.ram_spin.setValue(16384)
        self.ram_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.ram_spin.setStyleSheet("""
            QSpinBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QSpinBox:hover { border-color: #3b82f6; }
        """)
        ram_row_layout.addWidget(self.ram_spin)
        ram_row_layout.addStretch()
        vm_card.content_layout.addWidget(ram_row)

        # CPUs
        cpu_row = QWidget()
        cpu_row_layout = QHBoxLayout(cpu_row)
        cpu_row_layout.setContentsMargins(0, 0, 0, 0)
        cpu_row_layout.setSpacing(8)
        cpu_label = QLabel("vCPUs:")
        cpu_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        cpu_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        cpu_row_layout.addWidget(cpu_label)
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, 128)
        self.cpu_spin.setValue(8)
        self.cpu_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cpu_spin.setStyleSheet("""
            QSpinBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QSpinBox:hover { border-color: #3b82f6; }
        """)
        cpu_row_layout.addWidget(self.cpu_spin)
        cpu_row_layout.addStretch()
        vm_card.content_layout.addWidget(cpu_row)

        # Hostname
        host_row = QWidget()
        host_row_layout = QHBoxLayout(host_row)
        host_row_layout.setContentsMargins(0, 0, 0, 0)
        host_row_layout.setSpacing(8)
        host_label = QLabel("Hostname:")
        host_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        host_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        host_row_layout.addWidget(host_label)
        self.hostname_input = TextInput("omarchy-vm")
        self.hostname_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        host_row_layout.addWidget(self.hostname_input)
        host_row_layout.addStretch()
        vm_card.content_layout.addWidget(host_row)

        vm_layout.addStretch()
        self.tabs.addTab(vm_tab, "VM")

        # ── Display Tab ────────────────────────────────────────────────────────
        disp_tab = QWidget()
        disp_tab.setStyleSheet("background: #0f172a;")
        disp_layout = QVBoxLayout(disp_tab)
        disp_layout.setContentsMargins(12, 12, 12, 12)
        disp_layout.setSpacing(8)

        disp_card = Card("Display Configuration")
        disp_layout.addWidget(disp_card)

        # Display type
        disp_row = QWidget()
        disp_row_layout = QHBoxLayout(disp_row)
        disp_row_layout.setContentsMargins(0, 0, 0, 0)
        disp_row_layout.setSpacing(8)
        disp_label = QLabel("Display Type:")
        disp_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        disp_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        disp_row_layout.addWidget(disp_label)
        self.display_combo = QComboBox()
        self.display_combo.addItems(["SDL", "GTK", "VNC", "Spice", "None"])
        self.display_combo.setCurrentText("SDL")
        self.display_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.display_combo.setStyleSheet("""
            QComboBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:hover { border-color: #3b82f6; }
        """)
        disp_row_layout.addWidget(self.display_combo)
        disp_row_layout.addStretch()
        disp_card.content_layout.addWidget(disp_row)

        # OpenGL
        gl_row = QWidget()
        gl_row_layout = QHBoxLayout(gl_row)
        gl_row_layout.setContentsMargins(0, 0, 0, 0)
        gl_row_layout.setSpacing(8)
        gl_label = QLabel("OpenGL:")
        gl_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        gl_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        gl_row_layout.addWidget(gl_label)
        self.gl_check = QCheckBox("Enable OpenGL")
        self.gl_check.setStyleSheet("color: #e2e8f0; font-size: 12px;")
        self.gl_check.setChecked(True)
        gl_row_layout.addWidget(self.gl_check)
        gl_row_layout.addStretch()
        disp_card.content_layout.addWidget(gl_row)

        # Auto-eject ISO
        eject_row = QWidget()
        eject_row_layout = QHBoxLayout(eject_row)
        eject_row_layout.setContentsMargins(0, 0, 0, 0)
        eject_row_layout.setSpacing(8)
        eject_label = QLabel("Auto-eject ISO:")
        eject_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        eject_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        eject_row_layout.addWidget(eject_label)
        self.eject_check = QCheckBox("Auto-eject CD-ROM after boot")
        self.eject_check.setStyleSheet("color: #e2e8f0; font-size: 12px;")
        self.eject_check.setChecked(True)
        eject_row_layout.addWidget(self.eject_check)
        eject_row_layout.addStretch()
        disp_card.content_layout.addWidget(eject_row)

        disp_layout.addStretch()
        self.tabs.addTab(disp_tab, "Display")

        # ── Acceleration Tab ─────────────────────────────────────────────────────
        accel_tab = QWidget()
        accel_tab.setStyleSheet("background: #0f172a;")
        accel_layout = QVBoxLayout(accel_tab)
        accel_layout.setContentsMargins(12, 12, 12, 12)
        accel_layout.setSpacing(8)

        accel_card = Card("Hardware Acceleration Mode")
        accel_layout.addWidget(accel_card)

        # Acceleration Mode
        mode_row = QWidget()
        mode_row_layout = QHBoxLayout(mode_row)
        mode_row_layout.setContentsMargins(0, 0, 0, 0)
        mode_row_layout.setSpacing(8)
        mode_label = QLabel("Acceleration Mode:")
        mode_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        mode_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        mode_row_layout.addWidget(mode_label)
        self.accel_mode_combo = QComboBox()
        self.accel_mode_combo.addItems(["whpx", "haxm", "tcg"])
        self.accel_mode_combo.setCurrentText("whpx")
        self.accel_mode_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.accel_mode_combo.setStyleSheet("""
            QComboBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:hover { border-color: #3b82f6; }
        """)
        mode_row_layout.addWidget(self.accel_mode_combo)
        mode_row_layout.addStretch()
        accel_card.content_layout.addWidget(mode_row)

        # Description label
        self.accel_desc = QLabel(
            "WHPX: Windows Hypervisor Platform — best performance on Windows 10/11.\n"
            "HAXM: Hardware Accelerator for x86 (Intel VT-x, older systems).\n"
            "TCG: Software emulation — no hardware acceleration, very slow."
        )
        self.accel_desc.setStyleSheet(f"color: {T.TEXT_SECONDARY}; font-size: 11px; padding: 4px 0;")
        self.accel_desc.setWordWrap(True)
        accel_card.content_layout.addWidget(self.accel_desc)

        # Warning when TCG selected
        self.accel_warning = QLabel("")
        self.accel_warning.setStyleSheet(
            f"color: {T.WARNING}; font-size: 11px; background: {T.WARNING_BG};"
            f" padding: 8px 12px; border-radius: 4px;"
        )
        self.accel_warning.setWordWrap(True)
        self.accel_warning.hide()
        accel_card.content_layout.addWidget(self.accel_warning)

        self.accel_mode_combo.currentTextChanged.connect(self._on_accel_mode_changed)

        accel_layout.addStretch()
        self.tabs.addTab(accel_tab, "Acceleration")

        # ── Network Tab ─────────────────────────────────────────────────────────
        net_tab = QWidget()
        net_tab.setStyleSheet("background: #0f172a;")
        net_layout = QVBoxLayout(net_tab)
        net_layout.setContentsMargins(12, 12, 12, 12)
        net_layout.setSpacing(8)

        net_card = Card("Network Configuration")
        net_layout.addWidget(net_card)

        # SSH Host
        ssh_row = QWidget()
        ssh_row_layout = QHBoxLayout(ssh_row)
        ssh_row_layout.setContentsMargins(0, 0, 0, 0)
        ssh_row_layout.setSpacing(8)
        ssh_label = QLabel("SSH Host:")
        ssh_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        ssh_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        ssh_row_layout.addWidget(ssh_label)
        self.ssh_host_input = TextInput("127.0.0.1")
        self.ssh_host_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        ssh_row_layout.addWidget(self.ssh_host_input)
        ssh_row_layout.addStretch()
        net_card.content_layout.addWidget(ssh_row)

        # SSH Port
        ssh_port_row = QWidget()
        ssh_port_row_layout = QHBoxLayout(ssh_port_row)
        ssh_port_row_layout.setContentsMargins(0, 0, 0, 0)
        ssh_port_row_layout.setSpacing(8)
        ssh_port_label = QLabel("SSH Port:")
        ssh_port_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        ssh_port_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        ssh_port_row_layout.addWidget(ssh_port_label)
        self.ssh_port_spin = QSpinBox()
        self.ssh_port_spin.setRange(1, 65535)
        self.ssh_port_spin.setValue(2222)
        self.ssh_port_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.ssh_port_spin.setStyleSheet("""
            QSpinBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QSpinBox:hover { border-color: #3b82f6; }
        """)
        ssh_port_row_layout.addWidget(self.ssh_port_spin)
        ssh_port_row_layout.addStretch()
        net_card.content_layout.addWidget(ssh_port_row)

        # Guest username
        guest_user_row = QWidget()
        guest_user_row_layout = QHBoxLayout(guest_user_row)
        guest_user_row_layout.setContentsMargins(0, 0, 0, 0)
        guest_user_row_layout.setSpacing(8)
        guest_user_label = QLabel("Guest Username:")
        guest_user_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        guest_user_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        guest_user_row_layout.addWidget(guest_user_label)
        self.guest_user_input = TextInput("omarchyvm")
        self.guest_user_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        guest_user_row_layout.addWidget(self.guest_user_input)
        guest_user_row_layout.addStretch()
        net_card.content_layout.addWidget(guest_user_row)

        net_layout.addStretch()
        self.tabs.addTab(net_tab, "Network")

        # ── Logging Tab ────────────────────────────────────────────────────────
        log_tab = QWidget()
        log_tab.setStyleSheet("background: #0f172a;")
        log_layout = QVBoxLayout(log_tab)
        log_layout.setContentsMargins(12, 12, 12, 12)
        log_layout.setSpacing(8)

        log_card = Card("Logging Configuration")
        log_layout.addWidget(log_card)

        # Log Level
        level_row = QWidget()
        level_row_layout = QHBoxLayout(level_row)
        level_row_layout.setContentsMargins(0, 0, 0, 0)
        level_row_layout.setSpacing(8)
        level_label = QLabel("Log Level:")
        level_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        level_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        level_row_layout.addWidget(level_label)
        self.log_level_combo = QComboBox()
        self.log_level_combo.addItems(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        self.log_level_combo.setCurrentText("INFO")
        self.log_level_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.log_level_combo.setStyleSheet("""
            QComboBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:hover { border-color: #3b82f6; }
        """)
        level_row_layout.addWidget(self.log_level_combo)
        level_row_layout.addStretch()
        log_card.content_layout.addWidget(level_row)

        # Log File
        log_file_row = QWidget()
        log_file_row_layout = QHBoxLayout(log_file_row)
        log_file_row_layout.setContentsMargins(0, 0, 0, 0)
        log_file_row_layout.setSpacing(8)
        log_file_label = QLabel("Log File:")
        log_file_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        log_file_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        log_file_row_layout.addWidget(log_file_label)
        self.log_file_input = TextInput("")
        self.log_file_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        log_file_row_layout.addWidget(self.log_file_input)
        log_file_row_layout.addStretch()
        log_card.content_layout.addWidget(log_file_row)

        log_layout.addStretch()
        self.tabs.addTab(log_tab, "Logging")

        # ── Snapshot Scheduler Tab ───────────────────────────────────────────────
        from gui.snapshot_scheduler import SnapshotScheduler, SnapshotSchedulerSettingsWidget

        # Create a default scheduler for the settings panel
        disk_path = self.disk_input.text().strip() or ""
        self._snapshot_scheduler = SnapshotScheduler(disk_path=disk_path)
        scheduler_settings_widget = SnapshotSchedulerSettingsWidget(self._snapshot_scheduler)
        self.tabs.addTab(scheduler_settings_widget, "Snapshots")

        # ── Resource Limits Tab (WSL .wslconfig) ──────────────────────────────
        self._build_resource_limits_tab()

        # ── Migration / Import Tab (export/import/migrate) ────────────────────
        self._build_migration_tab()

        # ── Authentication Tab ─────────────────────────────────────────────────
        auth_tab = QWidget()
        auth_tab.setStyleSheet("background: #0f172a;")
        auth_layout = QVBoxLayout(auth_tab)
        auth_layout.setContentsMargins(12, 12, 12, 12)
        auth_layout.setSpacing(8)

        auth_card = Card("Authentication Configuration")
        auth_layout.addWidget(auth_card)

        # Auth Method
        auth_method_row = QWidget()
        auth_method_row_layout = QHBoxLayout(auth_method_row)
        auth_method_row_layout.setContentsMargins(0, 0, 0, 0)
        auth_method_row_layout.setSpacing(8)
        auth_method_label = QLabel("Auth Method:")
        auth_method_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        auth_method_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        auth_method_row_layout.addWidget(auth_method_label)
        self.auth_method_combo = QComboBox()
        self.auth_method_combo.addItems(["api_key", "none", "jwt"])
        self.auth_method_combo.setCurrentText("api_key")
        self.auth_method_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.auth_method_combo.setStyleSheet("""
            QComboBox {
                background: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:hover { border-color: #3b82f6; }
        """)
        auth_method_row_layout.addWidget(self.auth_method_combo)
        auth_method_row_layout.addStretch()
        auth_card.content_layout.addWidget(auth_method_row)

        # API Key (placeholder — stored securely)
        api_key_row = QWidget()
        api_key_row_layout = QHBoxLayout(api_key_row)
        api_key_row_layout.setContentsMargins(0, 0, 0, 0)
        api_key_row_layout.setSpacing(8)
        api_key_label = QLabel("API Key:")
        api_key_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        api_key_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        api_key_row_layout.addWidget(api_key_label)
        api_key_status = QLabel("Stored securely — use Security tab")
        api_key_status.setStyleSheet("color: #64748b; font-size: 11px; font-style: italic;")
        auth_method_row_layout.addWidget(api_key_status)
        api_key_row_layout.addStretch()
        auth_card.content_layout.addWidget(api_key_row)

        auth_layout.addStretch()
        self.tabs.addTab(auth_tab, "Auth")

        # ── Save Button ────────────────────────────────────────────────────────
        save_card = Card("")
        save_card.setFixedHeight(50)
        layout.addWidget(save_card)

        save_row = QWidget()
        save_row_layout = QHBoxLayout(save_row)
        save_row_layout.setContentsMargins(0, 0, 0, 0)
        save_row_layout.setSpacing(12)

        save_btn = QPushButton("Save Settings")
        save_btn.setFixedHeight(32)
        save_btn.setStyleSheet("""
            QPushButton {
                background: #22c55e;
                color: white;
                border: none;
                border-radius: 4px;
                font-size: 13px;
                font-weight: 600;
                padding: 0 20px;
            }
            QPushButton:hover { background: #16a34a; }
        """)
        save_row_layout.addWidget(save_btn)

        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setFixedHeight(32)
        reset_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #64748b;
                border: none;
                font-size: 12px;
            }
            QPushButton:hover { color: #94a3b8; }
        """)
        save_row_layout.addWidget(reset_btn)

        save_row_layout.addStretch()
        save_card.content_layout.addWidget(save_row)
        save_card.content_layout.addStretch()

        refresh_btn = QPushButton("Refresh from .env")
        refresh_btn.setFixedHeight(32)
        refresh_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #64748b;
                border: 1px solid #334155;
                border-radius: 4px;
                font-size: 12px;
                padding: 0 16px;
            }
            QPushButton:hover { color: #94a3b8; border-color: #475569; }
        """)
        save_row_layout.addWidget(refresh_btn)

        save_btn.clicked.connect(self._save_settings)
        reset_btn.clicked.connect(self._reset_defaults)
        refresh_btn.clicked.connect(self._load_from_env)

        # Status
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(self.status_label)

    def _build_resource_limits_tab(self) -> None:
        """Build the Resource Limits tab — WSL .wslconfig memory/CPU/process settings.

        Applies per-distro resource limits via the WSL backend's apply_wslconfig.
        Note: limits take effect on the next distro start (WSL reads .wslconfig at
        start time), so a restart prompt is shown after applying.
        """
        from gui.widgets import Card  # noqa: F401 - re-imported for symmetry

        widget = QWidget()
        widget.setStyleSheet("background: #0f172a;")
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self._resource_limits_widget = widget

        card = Card("WSL Resource Limits (.wslconfig)")
        layout.addWidget(card)
        content = card.content_layout

        hint = QLabel(
            "Per-distro resource limits written to %s\\n"
            "Limits apply on the next distro start (WSL reads .wslconfig at start)."
            % (Path.home() / ".wslconfig")
        )
        hint.setStyleSheet("color: #94a3b8; font-size: 11px;")
        hint.setWordWrap(True)
        content.addWidget(hint)

        # Distribution selector
        dist_row = QWidget()
        dist_row_layout = QHBoxLayout(dist_row)
        dist_row_layout.setContentsMargins(0, 0, 0, 0)
        dist_row_layout.setSpacing(8)
        dist_label = QLabel("Distribution:")
        dist_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        dist_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        dist_row_layout.addWidget(dist_label)
        self._rl_distro_combo = QComboBox()
        self._rl_distro_combo.addItems(["Ubuntu-22.04", "Ubuntu-24.04", "Debian", "kali-linux"])
        self._rl_distro_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        dist_row_layout.addWidget(self._rl_distro_combo)
        content.addWidget(dist_row)

        # Memory (MB)
        mem_row = QWidget()
        mem_layout = QHBoxLayout(mem_row)
        mem_layout.setContentsMargins(0, 0, 0, 0)
        mem_layout.setSpacing(8)
        mem_label = QLabel("Memory (MB, 0 = unlimited):")
        mem_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        mem_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        mem_layout.addWidget(mem_label)
        self._rl_memory_spin = QSpinBox()
        self._rl_memory_spin.setRange(0, 1_048_576)
        self._rl_memory_spin.setSingleStep(512)
        self._rl_memory_spin.setValue(0)
        self._rl_memory_spin.setSuffix(" MB")
        self._rl_memory_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        mem_layout.addWidget(self._rl_memory_spin)
        content.addWidget(mem_row)

        # Processors (CPUs)
        cpu_row = QWidget()
        cpu_layout = QHBoxLayout(cpu_row)
        cpu_layout.setContentsMargins(0, 0, 0, 0)
        cpu_layout.setSpacing(8)
        cpu_label = QLabel("Processors (0 = host default):")
        cpu_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        cpu_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        cpu_layout.addWidget(cpu_label)
        self._rl_cpu_spin = QSpinBox()
        self._rl_cpu_spin.setRange(0, 256)
        self._rl_cpu_spin.setValue(0)
        self._rl_cpu_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        cpu_layout.addWidget(self._rl_cpu_spin)
        content.addWidget(cpu_row)

        # Swap
        swap_row = QWidget()
        swap_layout = QHBoxLayout(swap_row)
        swap_layout.setContentsMargins(0, 0, 0, 0)
        swap_layout.setSpacing(8)
        swap_label = QLabel("Swap (MB, 0 = none):")
        swap_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        swap_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        swap_layout.addWidget(swap_label)
        self._rl_swap_spin = QSpinBox()
        self._rl_swap_spin.setRange(0, 1_048_576)
        self._rl_swap_spin.setValue(0)
        self._rl_swap_spin.setSuffix(" MB")
        self._rl_swap_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        swap_layout.addWidget(self._rl_swap_spin)
        content.addWidget(swap_row)

        # Apply button
        apply_btn = QPushButton("Apply Resource Limits")
        apply_btn.setFixedHeight(32)
        apply_btn.setStyleSheet("""
            QPushButton {
                background: #2563eb;
                color: white;
                border: none;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 600;
                padding: 0 16px;
            }
            QPushButton:hover { background: #1d4ed8; }
            QPushButton:disabled { background: #1e293b; color: #475569; }
        """)
        apply_btn.clicked.connect(self._apply_resource_limits)
        content.addWidget(apply_btn)

        # Status
        self._rl_status = QLabel("")
        self._rl_status.setStyleSheet("color: #64748b; font-size: 11px;")
        self._rl_status.setWordWrap(True)
        content.addWidget(self._rl_status)
        content.addStretch()

        layout.addWidget(card)
        layout.addStretch()

        # Register the tab with the settings tab widget
        self.tabs.addTab(widget, "Resource Limits")

    def _apply_resource_limits(self) -> None:
        """Apply WSL resource limits to the selected distribution."""
        distro = self._rl_distro_combo.currentText()
        memory_mb = self._rl_memory_spin.value()
        cpus = self._rl_cpu_spin.value()
        swap_mb = self._rl_swap_spin.value()

        try:
            from vm_harness.hypervisor.wsl.backend import WSLBackend
            backend = WSLBackend()
            # apply_wslconfig writes memory/cpus/wslg/systemd; swap handled via .wslconfig swap key
            backend.apply_wslconfig(distro, memory_mb=memory_mb, cpus=cpus)
            # Add swap if requested
            if swap_mb > 0:
                config_path = Path.home() / ".wslconfig"
                if config_path.exists():
                    text = config_path.read_text(encoding="utf-8")
                    if f"swap={swap_mb // 1024}GB" not in text:
                        # insert swap into the distro section
                        lines = text.splitlines()
                        new_lines = []
                        in_section = False
                        for line in lines:
                            if line.strip() == f"[{distro}]":
                                in_section = True
                                new_lines.append(line)
                                new_lines.append(f"swap={swap_mb // 1024}GB")
                                continue
                            if in_section and line.strip().startswith("[") and line.strip() != f"[{distro}]":
                                in_section = False
                            new_lines.append(line)
                        config_path.write_text("\n".join(new_lines), encoding="utf-8")
            self._rl_status.setText(
                f"✅ Applied to {distro}: memory={memory_mb // 1024}GB, "
                f"cpus={cpus or 'default'}, swap={swap_mb // 1024}GB. "
                f"Restart the distro to activate (wsl --terminate {distro})."
            )
            self._rl_status.setStyleSheet("color: #22c55e; font-size: 11px;")
        except Exception as exc:
            self._rl_status.setText(f"❌ Failed to apply: {exc}")
            self._rl_status.setStyleSheet("color: #ef4444; font-size: 11px;")

    def _build_migration_tab(self) -> None:
        """Build the Migration / Import tab — export, import, and migrate VMs."""
        widget = QWidget()
        widget.setStyleSheet("background: #0f172a;")
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self._migration_widget = widget

        hint = QLabel(
            "Export a VM to a tarball/qcow2, import from one, or live-migrate to "
            "another host URI. Export/import are WSL-native (wsl --export/--import)."
        )
        hint.setStyleSheet("color: #94a3b8; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # ── Export ────────────────────────────────────────────────────────────
        export_card = Card("Export VM to file")
        layout.addWidget(export_card)
        export_content = export_card.content_layout

        exp_name_row = QWidget()
        exp_name_layout = QHBoxLayout(exp_name_row)
        exp_name_layout.setContentsMargins(0, 0, 0, 0)
        exp_name_layout.setSpacing(8)
        exp_name_label = QLabel("VM name:")
        exp_name_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        exp_name_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        exp_name_layout.addWidget(exp_name_label)
        self._mig_export_name = QLineEdit()
        self._mig_export_name.setPlaceholderText("e.g. ubuntu-22.04")
        self._mig_export_name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        exp_name_layout.addWidget(self._mig_export_name)
        export_content.addWidget(exp_name_row)

        exp_path_row = QWidget()
        exp_path_layout = QHBoxLayout(exp_path_row)
        exp_path_layout.setContentsMargins(0, 0, 0, 0)
        exp_path_layout.setSpacing(8)
        exp_path_label = QLabel("Output path:")
        exp_path_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        exp_path_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        exp_path_layout.addWidget(exp_path_label)
        self._mig_export_path = QLineEdit()
        self._mig_export_path.setPlaceholderText(str(Path.home() / "vm-export.tar"))
        self._mig_export_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        exp_path_layout.addWidget(self._mig_export_path)
        browse_btn = QPushButton("Browse…")
        browse_btn.setFixedHeight(28)
        browse_btn.clicked.connect(lambda: self._browse_export_path())
        exp_path_layout.addWidget(browse_btn)
        export_content.addWidget(exp_path_row)

        export_btn = QPushButton("Export")
        export_btn.setFixedHeight(32)
        export_btn.setStyleSheet("""
            QPushButton { background: #2563eb; color: white; border: none;
                border-radius: 4px; font-size: 12px; font-weight: 600; padding: 0 16px; }
            QPushButton:hover { background: #1d4ed8; }
        """)
        export_btn.clicked.connect(self._export_vm)
        export_content.addWidget(export_btn)

        # ── Import ────────────────────────────────────────────────────────────
        import_card = Card("Import VM from file")
        layout.addWidget(import_card)
        import_content = import_card.content_layout

        imp_path_row = QWidget()
        imp_path_layout = QHBoxLayout(imp_path_row)
        imp_path_layout.setContentsMargins(0, 0, 0, 0)
        imp_path_layout.setSpacing(8)
        imp_path_label = QLabel("Tarball path:")
        imp_path_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        imp_path_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        imp_path_layout.addWidget(imp_path_label)
        self._mig_import_path = QLineEdit()
        self._mig_import_path.setPlaceholderText(str(Path.home() / "vm-export.tar"))
        self._mig_import_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        imp_path_layout.addWidget(self._mig_import_path)
        imp_browse = QPushButton("Browse…")
        imp_browse.setFixedHeight(28)
        imp_browse.clicked.connect(lambda: self._browse_import_path())
        imp_path_layout.addWidget(imp_browse)
        import_content.addWidget(imp_path_row)

        imp_name_row = QWidget()
        imp_name_layout = QHBoxLayout(imp_name_row)
        imp_name_layout.setContentsMargins(0, 0, 0, 0)
        imp_name_layout.setSpacing(8)
        imp_name_label = QLabel("New name (optional):")
        imp_name_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        imp_name_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        imp_name_layout.addWidget(imp_name_label)
        self._mig_import_name = QLineEdit()
        self._mig_import_name.setPlaceholderText("defaults to tarball name")
        self._mig_import_name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        imp_name_layout.addWidget(self._mig_import_name)
        import_content.addWidget(imp_name_row)

        import_btn = QPushButton("Import")
        import_btn.setFixedHeight(32)
        import_btn.setStyleSheet("""
            QPushButton { background: #16a34a; color: white; border: none;
                border-radius: 4px; font-size: 12px; font-weight: 600; padding: 0 16px; }
            QPushButton:hover { background: #15803d; }
        """)
        import_btn.clicked.connect(self._import_vm)
        import_content.addWidget(import_btn)

        # ── Migrate ───────────────────────────────────────────────────────────
        migrate_card = Card("Migrate VM to another host")
        layout.addWidget(migrate_card)
        migrate_content = migrate_card.content_layout

        mig_name_row = QWidget()
        mig_name_layout = QHBoxLayout(mig_name_row)
        mig_name_layout.setContentsMargins(0, 0, 0, 0)
        mig_name_layout.setSpacing(8)
        mig_name_label = QLabel("VM name:")
        mig_name_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        mig_name_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        mig_name_layout.addWidget(mig_name_label)
        self._mig_migrate_name = QLineEdit()
        self._mig_migrate_name.setPlaceholderText("e.g. ubuntu-22.04")
        self._mig_migrate_name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        mig_name_layout.addWidget(self._mig_migrate_name)
        migrate_content.addWidget(mig_name_row)

        mig_uri_row = QWidget()
        mig_uri_layout = QHBoxLayout(mig_uri_row)
        mig_uri_layout.setContentsMargins(0, 0, 0, 0)
        mig_uri_layout.setSpacing(8)
        mig_uri_label = QLabel("Target URI:")
        mig_uri_label.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        mig_uri_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        mig_uri_layout.addWidget(mig_uri_label)
        self._mig_migrate_uri = QLineEdit()
        self._mig_migrate_uri.setPlaceholderText("qemu+ssh://user@host/system")
        self._mig_migrate_uri.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        mig_uri_layout.addWidget(self._mig_migrate_uri)
        migrate_content.addWidget(mig_uri_row)

        migrate_btn = QPushButton("Migrate")
        migrate_btn.setFixedHeight(32)
        migrate_btn.setStyleSheet("""
            QPushButton { background: #7c3aed; color: white; border: none;
                border-radius: 4px; font-size: 12px; font-weight: 600; padding: 0 16px; }
            QPushButton:hover { background: #6d28d9; }
        """)
        migrate_btn.clicked.connect(self._migrate_vm)
        migrate_content.addWidget(migrate_btn)

        # Status
        self._mig_status = QLabel("")
        self._mig_status.setStyleSheet("color: #64748b; font-size: 11px;")
        self._mig_status.setWordWrap(True)
        layout.addWidget(self._mig_status)
        layout.addStretch()

        # Register the tab with the settings tab widget
        self.tabs.addTab(widget, "Migration / Import")

    def _browse_export_path(self) -> None:
        path = QFileDialog.getSaveFileName(self, "Export VM", str(Path.home() / "vm-export.tar"), "Tarball (*.tar);;All files (*)")
        if path and path[0]:
            self._mig_export_path.setText(path[0])

    def _browse_import_path(self) -> None:
        path = QFileDialog.getOpenFileName(self, "Import VM", str(Path.home()), "Tarball (*.tar);;All files (*)")
        if path and path[0]:
            self._mig_import_path.setText(path[0])

    def _set_mig_status(self, message: str, ok: bool = True) -> None:
        self._mig_status.setText(message)
        self._mig_status.setStyleSheet(
            f"color: {'#22c55e' if ok else '#ef4444'}; font-size: 11px;"
        )

    def _migrate_vm(self) -> None:
        """Migrate the named VM to the target URI."""
        name = self._mig_migrate_name.text().strip()
        uri = self._mig_migrate_uri.text().strip()
        if not name or not uri:
            self._set_mig_status("❌ VM name and target URI are required.", ok=False)
            return
        self._mig_status.setText("Migrating…")
        try:
            async def _run():
                # Try WSL backend (export/import based) then QEMU
                from vm_harness.hypervisor.wsl.backend import WSLBackend
                from vm_harness.hypervisor.qemu.backend import QEMUBackend
                try:
                    backend = WSLBackend()
                    if hasattr(backend, "migrate_vm"):
                        await backend.migrate_vm(name, uri)
                        return "migrated (wsl)"
                except Exception:
                    pass
                backend = QEMUBackend()
                await backend.migrate_vm(name, uri)
                return "migrated (qemu)"

            result = asyncio.run(_run())
            self._set_mig_status(f"✅ {result}: {name} → {uri}")
        except Exception as exc:
            self._set_mig_status(f"❌ Migration failed: {exc}", ok=False)

    def _export_vm(self) -> None:
        """Export the named VM to the given path (WSL tarball)."""
        name = self._mig_export_name.text().strip()
        path = self._mig_export_path.text().strip()
        if not name or not path:
            self._set_mig_status("❌ VM name and output path are required.", ok=False)
            return
        self._mig_status.setText("Exporting…")
        try:
            from vm_harness.hypervisor.wsl.backend import WSLBackend

            async def _run():
                backend = WSLBackend()
                await backend.export_vm(name, path)
                return path

            result = asyncio.run(_run())
            self._set_mig_status(f"✅ Exported {name} → {result}")
        except Exception as exc:
            self._set_mig_status(f"❌ Export failed: {exc}", ok=False)

    def _import_vm(self) -> None:
        """Import a VM from the given tarball."""
        path = self._mig_import_path.text().strip()
        name = self._mig_import_name.text().strip() or None
        if not path:
            self._set_mig_status("❌ Tarball path is required.", ok=False)
            return
        self._mig_status.setText("Importing…")
        try:
            from vm_harness.hypervisor.wsl.backend import WSLBackend

            async def _run():
                backend = WSLBackend()
                return await backend.import_vm(path, name)

            result = asyncio.run(_run())
            self._set_mig_status(f"✅ Imported as {result}")
        except Exception as exc:
            self._set_mig_status(f"❌ Import failed: {exc}", ok=False)

    def _on_accel_mode_changed(self, mode: str):
        """Handle acceleration mode change — show warning for TCG."""
        if mode == "tcg":
            self.accel_warning.setText(
                "⚠️ TCG mode uses software emulation only. The VM will be extremely slow "
                "(10-100x slower than hardware-accelerated). Only use for debugging or "
                "when hardware virtualization is unavailable."
            )
            self.accel_warning.show()
        else:
            self.accel_warning.hide()

    def _load_from_env(self):
        """Reload all fields from the current .env file."""
        from pathlib import Path
        import os

        env_path = Path(".env")
        if not env_path.exists():
            self.status_label.setText("✗ No .env file found")
            self.status_label.setStyleSheet("color: #ef4444; font-size: 12px;")
            return

        # Load into a fresh settings object to get processed values
        from vm_harness.config import VmMCPSettings

        # Temporarily point settings at this env file
        os.environ["VM_MCP_ENV_FILE"] = str(env_path.resolve())
        settings = VmMCPSettings()

        self.qemu_bin_input.setText(settings.qemu_binary)
        self.qemu_args_input.setText(settings.qemu_extra_args or "")
        self.vm_name_input.setText(settings.vm_name)
        self.disk_input.setText(settings.vm_disk_path)
        self.iso_input.setText(settings.vm_iso_path)
        self.ram_spin.setValue(settings.vm_ram_mb)
        self.cpu_spin.setValue(settings.vm_cpus)
        self.hostname_input.setText(settings.vm_hostname)
        self.display_combo.setCurrentText(settings.display.upper() if settings.display else "SDL")
        self.gl_check.setChecked(settings.gl)
        self.eject_check.setChecked(settings.auto_eject_iso)
        accel_mode = getattr(settings, "vm_acceleration", "whpx").lower()
        if accel_mode in ("whpx", "haxm", "tcg"):
            self.accel_mode_combo.setCurrentText(accel_mode)
        self.ssh_host_input.setText(settings.ssh_host)
        self.ssh_port_spin.setValue(settings.ssh_port)
        self.guest_user_input.setText(settings.ssh_username)
        self.log_level_combo.setCurrentText(getattr(settings, "log_level", "INFO").upper())
        self.log_file_input.setText(settings.log_file or "")
        auth = getattr(settings, "auth_method", "api_key").lower()
        if auth in ("api_key", "none", "jwt"):
            self.auth_method_combo.setCurrentText(auth)
        self.status_label.setText("✓ Settings reloaded from .env")
        self.status_label.setStyleSheet("color: #22c55e; font-size: 12px;")
        # Remove the env override so subsequent loads use the default
        os.environ.pop("VM_MCP_ENV_FILE", None)

    def _save_settings(self):
        """Save all settings to .env with validation and feedback."""
        from pathlib import Path

        env_path = Path(".env")

        # ── Validate ───────────────────────────────────────────────────────────
        errors = []

        # Check QEMU binary exists
        qemu_bin = self.qemu_bin_input.text().strip()
        if not Path(qemu_bin).is_file():
            errors.append(f"QEMU binary not found: {qemu_bin}")

        # Check disk exists
        disk = self.disk_input.text().strip()
        if not Path(disk).is_file():
            errors.append(f"VM disk not found: {disk}")

        # Validate SSH port
        ssh_port = self.ssh_port_spin.value()
        if ssh_port < 1 or ssh_port > 65535:
            errors.append(f"Invalid SSH port: {ssh_port} (must be 1-65535)")

        # Validate RAM
        ram = self.ram_spin.value()
        if ram < 256:
            errors.append(f"RAM too low: {ram}MB (minimum 256MB)")
        if ram > 131072:
            errors.append(f"RAM too high: {ram}MB (maximum 131072MB)")

        # Validate CPUs
        cpus = self.cpu_spin.value()
        if cpus < 1:
            errors.append(f"CPUs too low: {cpus} (minimum 1)")
        if cpus > 128:
            errors.append(f"CPUs too high: {cpus} (maximum 128)")

        if errors:
            QMessageBox.warning(
                self,
                "Validation Errors",
                "Please fix the following errors:\n\n" + "\n".join(f"• {e}" for e in errors),
            )
            return

        settings = {}

        # QEMU
        settings["QEMU_BINARY"] = qemu_bin
        settings["QEMU_EXTRA_ARGS"] = self.qemu_args_input.text()

        # VM
        settings["VM_NAME"] = self.vm_name_input.text()
        settings["VM_DISK"] = disk
        settings["VM_ISO"] = self.iso_input.text()
        settings["VM_RAM_MB"] = str(ram)
        settings["VM_CPUS"] = str(cpus)
        settings["VM_HOSTNAME"] = self.hostname_input.text()

        # Display
        settings["DISPLAY"] = self.display_combo.currentText()
        settings["OPENGL"] = "1" if self.gl_check.isChecked() else "0"
        settings["AUTO_EJECT_ISO"] = "1" if self.eject_check.isChecked() else "0"

        # Acceleration
        settings["VM_ACCELERATION"] = self.accel_mode_combo.currentText()

        # Network
        settings["SSH_HOST"] = self.ssh_host_input.text()
        settings["SSH_PORT"] = str(ssh_port)
        settings["SSH_USERNAME"] = self.guest_user_input.text()

        # Logging
        settings["LOG_LEVEL"] = self.log_level_combo.currentText()

        # Auth
        settings["AUTH_METHOD"] = self.auth_method_combo.currentText()

        try:
            # Read existing .env
            existing = {}
            if env_path.exists():
                for line in env_path.read_text().splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, val = line.partition("=")
                        existing[key.strip()] = val.strip()

            # Merge
            existing.update(settings)

            # Write back
            lines = ["# VM-Harness Configuration — auto-saved from GUI"]
            for key, val in sorted(existing.items()):
                lines.append(f'{key}="{val}"')
            env_path.write_text("\n".join(lines) + "\n")
            env_path.chmod(0o600)

            self.status_label.setText("✓ Settings saved to .env")
            self.status_label.setStyleSheet("color: #22c55e; font-size: 12px;")
            QMessageBox.information(self, "Settings Saved", "Settings have been saved to .env. Restart the server to apply changes.")
        except Exception as e:
            self.status_label.setText(f"✗ Failed to save: {e}")
            self.status_label.setStyleSheet("color: #ef4444; font-size: 12px;")
            QMessageBox.critical(self, "Save Failed", f"Could not save settings: {e}")

    def _reset_defaults(self):
        """Reset all fields to default values."""
        self.qemu_bin_input.setText("C:/Program Files/qemu/qemu-system-x86_64.exe")
        self.qemu_args_input.setText("-machine q35,kernel_platform=")
        self.vm_name_input.setText("omarchy-vm")
        self.disk_input.setText("C:/Users/Server/Virtual Machines/omarchy-vm/disk.qcow2")
        self.iso_input.setText("(no ISO — disk has OS installed)")
        self.ram_spin.setValue(16384)
        self.cpu_spin.setValue(8)
        self.hostname_input.setText("omarchy-vm")
        self.display_combo.setCurrentText("SDL")
        self.gl_check.setChecked(True)
        self.eject_check.setChecked(True)
        self.ssh_host_input.setText("127.0.0.1")
        self.ssh_port_spin.setValue(2222)
        self.guest_user_input.setText("omarchyvm")
        self.log_level_combo.setCurrentText("INFO")
        self.log_file_input.setText("")
        self.auth_method_combo.setCurrentText("api_key")
        self.status_label.setText("Settings reset to defaults")
        self.status_label.setStyleSheet("color: #f59e0b; font-size: 12px;")

    def _save_json_settings(self):
        """Persist the JSON-backed settings dict via settings_schema."""
        save_settings(self._json_settings, self.JSON_SETTINGS_PATH)
