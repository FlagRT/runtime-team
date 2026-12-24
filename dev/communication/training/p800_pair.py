"""Bind native controls to the host-selected P800 pair, even when the device name is 'GPU'."""
import os
from uuid import UUID


def checked_chip(cuda):
    """Set P800_UUIDS to the two comma-separated UUIDs selected by host xpu-smi -q."""
    requested = os.environ.get("P800_UUIDS", "").split(",")
    if len(requested) != 2 or cuda.device_count() != 2:
        raise ValueError("require two host-verified P800 UUIDs and exactly two visible devices")
    expected = {UUID(v.removeprefix("GPU-")) for v in requested}
    actual = {UUID(str(cuda.get_device_properties(i).uuid).removeprefix("GPU-")) for i in range(2)}
    if len(expected) != 2 or actual != expected:
        raise ValueError("visible pair differs from the host-verified P800 pair")
    return "Kunlun P800"
