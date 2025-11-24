"""Automotive UI automation toolkit for multi-screen IVI systems."""

from .device import DeviceProfile, Screen, DeviceRegistry, ADBDriver, DummyDriver
from .icons import IconCatalog, IconEntry
from .plan import TestPlan, PlanExecutor, load_plan_from_yaml

__all__ = [
    "DeviceProfile",
    "Screen",
    "DeviceRegistry",
    "ADBDriver",
    "DummyDriver",
    "IconCatalog",
    "IconEntry",
    "TestPlan",
    "PlanExecutor",
    "load_plan_from_yaml",
]
