"""CLI entry point — delegates to the pipeline's main()."""
from __future__ import annotations

import sys

from .pipeline import main

if __name__ == "__main__":
    sys.exit(main())
