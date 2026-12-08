"""Tencent SCF upload-root entrypoints.

Create two event functions from the same zip package:
- collector: execution method index.collector_handler
- API: execution method index.api_handler
"""

from hotboard.handlers import api_handler, collector_handler

__all__ = ["api_handler", "collector_handler"]
