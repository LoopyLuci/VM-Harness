"""Build and test caching for pipeline performance."""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import shutil
import time
from pathlib import Path
from typing import Any

from .config import CACHE_DIR, PROJECT_ROOT
from .logger import setup_logger

logger = setup_logger("ci.cache")


class CacheManager:
    """Manages pipeline caches for builds and test results."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.cache_dir = CACHE_DIR
        self.cache_dir.mkdir(exist_ok=True)
        self._metadata_file = self.cache_dir / "cache_metadata.json"
        self._metadata = self._load_metadata()

    def _load_metadata(self) -> dict[str, Any]:
        if self._metadata_file.exists():
            try:
                return json.loads(self._metadata_file.read_text())
            except Exception:
                pass
        return {}

    def _save_metadata(self) -> None:
        self._metadata_file.write_text(json.dumps(self._metadata, indent=2))

    def compute_fingerprint(self, paths: list[Path]) -> str:
        """Compute a fingerprint from file contents."""
        hasher = hashlib.blake3()
        for path in sorted(paths):
            if path.exists():
                hasher.update(str(path.relative_to(PROJECT_ROOT)).encode())
                hasher.update(path.read_bytes())
        return hasher.hexdigest()[:16]

    def get_rust_fingerprint(self) -> str:
        """Compute fingerprint for Rust workspace."""
        cargo_toml = PROJECT_ROOT / "Cargo.toml"
        cargo_lock = PROJECT_ROOT / "Cargo.lock"
        rust_files = list(PROJECT_ROOT.rglob("*.rs"))
        return self.compute_fingerprint([cargo_toml, cargo_lock] + rust_files)

    def get_python_fingerprint(self) -> str:
        """Compute fingerprint for Python source."""
        pyproject = PROJECT_ROOT / "pyproject.toml"
        python_files = list(PROJECT_ROOT.rglob("*.py"))
        return self.compute_fingerprint([pyproject] + python_files)

    def get_test_fingerprint(self) -> str:
        """Compute fingerprint for test files."""
        test_files = list(PROJECT_ROOT.rglob("test_*.py"))
        return self.compute_fingerprint(test_files)

    def is_rust_cache_valid(self) -> bool:
        """Check if Rust build cache is valid."""
        if not self.enabled:
            return False
        fingerprint = self.get_rust_fingerprint()
        cached = self._metadata.get("rust_fingerprint")
        return cached == fingerprint and (PROJECT_ROOT / "target" / "release").exists()

    def is_python_cache_valid(self) -> bool:
        """Check if Python build cache is valid."""
        if not self.enabled:
            return False
        fingerprint = self.get_python_fingerprint()
        cached = self._metadata.get("python_fingerprint")
        return cached == fingerprint

    def is_test_cache_valid(self) -> bool:
        """Check if test results cache is valid."""
        if not self.enabled:
            return False
        fingerprint = self.get_test_fingerprint()
        cached = self._metadata.get("test_fingerprint")
        return cached == fingerprint

    def save_rust_cache(self) -> None:
        """Save Rust build cache metadata."""
        self._metadata["rust_fingerprint"] = self.get_rust_fingerprint()
        self._metadata["rust_cache_time"] = time.time()
        self._save_metadata()

    def save_python_cache(self) -> None:
        """Save Python build cache metadata."""
        self._metadata["python_fingerprint"] = self.get_python_fingerprint()
        self._metadata["python_cache_time"] = time.time()
        self._save_metadata()

    def save_test_cache(self) -> None:
        """Save test results cache metadata."""
        self._metadata["test_fingerprint"] = self.get_test_fingerprint()
        self._metadata["test_cache_time"] = time.time()
        self._save_metadata()

    def invalidate(self, cache_type: str = "all") -> None:
        """Invalidate cache entries."""
        if cache_type in ("all", "rust"):
            self._metadata.pop("rust_fingerprint", None)
        if cache_type in ("all", "python"):
            self._metadata.pop("python_fingerprint", None)
        if cache_type in ("all", "test"):
            self._metadata.pop("test_fingerprint", None)
        self._save_metadata()
        logger.info(f"Cache invalidated: {cache_type}")

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        stats: dict[str, Any] = {"enabled": self.enabled}
        for key in ("rust", "python", "test"):
            fp_key = f"{key}_fingerprint"
            time_key = f"{key}_cache_time"
            if fp_key in self._metadata:
                stats[key] = {
                    "fingerprint": self._metadata[fp_key],
                    "cached_at": self._metadata.get(time_key, 0),
                }
        return stats
