"""Pipeline stages."""
from .build import BuildStage
from .lint import LintStage
from .package import PackageStage
from .report import ReportStage
from .test import TestStage

__all__ = [
    "BuildStage",
    "LintStage",
    "PackageStage",
    "ReportStage",
    "TestStage",
]
