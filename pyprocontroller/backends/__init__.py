"""Backend implementations.

The nxbt backend is intentionally NOT imported here — it depends on
nxbt + BlueZ, which only install on Linux. The ``PPCController`` facade
imports it lazily when needed.
"""
from .base import ControllerBackend
from .mock_backend import MockBackend

__all__ = ["ControllerBackend", "MockBackend"]
