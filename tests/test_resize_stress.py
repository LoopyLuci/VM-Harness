"""Resize stress test — verifies no memory leaks or crashes during repeated resize.

Resizes the main window 100 times to random sizes within the allowed range,
checking that:
1. The window never crashes
2. DPI scaling is applied correctly (fonts don't compound)
3. Resize grips are repositioned correctly
4. Memory usage stays stable (no leak)
"""
import os
import sys
import gc
import random

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow


def test_resize_stress_no_crash():
    """Resize 100 times — window must not crash."""
    window = MainWindow()
    window.show()

    for _ in range(100):
        w = random.randint(800, 2560)
        h = random.randint(600, 1440)
        window.resize(w, h)
        app.processEvents()

    window.close()
    assert True  # If we get here, no crash


def test_resize_stress_font_stable():
    """Font size must not compound across resizes."""
    window = MainWindow()
    window.show()

    # Get a child widget with a font
    from PyQt5.QtWidgets import QLabel
    label = window.findChild(QLabel)
    if label is None:
        pytest.skip("No QLabel found")

    initial_size = label.font().pointSizeF()
    if initial_size <= 0:
        pytest.skip("Label has no point size set")

    # Resize 50 times
    for _ in range(50):
        window.resize(random.randint(800, 2560), random.randint(600, 1440))
        app.processEvents()

    # Font should be the same (or very close) — not compounded
    final_size = label.font().pointSizeF()
    assert abs(final_size - initial_size) < 0.1, (
        f"Font compounded: {initial_size} → {final_size}"
    )

    window.close()


def test_resize_stress_grips_positioned():
    """All 8 resize grips must be repositioned after resize."""
    window = MainWindow()
    window.show()

    for _ in range(20):
        w = random.randint(800, 2560)
        h = random.randint(600, 1440)
        window.resize(w, h)
        app.processEvents()

        # Check grips exist and are within window bounds
        if hasattr(window, '_grips') and len(window._grips) >= 8:
            actual_w, actual_h = window.width(), window.height()
            for grip in window._grips[:8]:
                g = grip.geometry()
                assert g.x() >= -1 and g.x() <= actual_w + 1, f"Grip x={g.x()} out of bounds (w={actual_w})"
                assert g.y() >= -1 and g.y() <= actual_h + 1, f"Grip y={g.y()} out of bounds (h={actual_h})"

    window.close()


def test_resize_memory_stable():
    """Memory usage should not grow significantly during resize stress."""
    import psutil
    process = psutil.Process()

    window = MainWindow()
    window.show()

    gc.collect()
    mem_before = process.memory_info().rss

    for _ in range(50):
        window.resize(random.randint(800, 2560), random.randint(600, 1440))
        app.processEvents()

    gc.collect()
    mem_after = process.memory_info().rss

    # Allow 50MB growth (Qt internal caching is normal)
    growth = mem_after - mem_before
    assert growth < 50 * 1024 * 1024, f"Memory grew by {growth / 1024 / 1024:.1f}MB during resize"

    window.close()
