"""Hardware and runtime environment detection (platform-independent core).

Heavy libraries are never imported here; PyTorch is probed lazily and only if
already installed.
"""

from openvideolab.hardware.collect import collect_hardware_profile
from openvideolab.hardware.profile import SCHEMA_VERSION, HardwareProfile

__all__ = ["SCHEMA_VERSION", "HardwareProfile", "collect_hardware_profile"]
