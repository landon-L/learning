"""Automotive UI automation toolkit for multi-screen IVI systems."""

from .device import DeviceProfile, Screen, DeviceRegistry, ADBDriver, DummyDriver
from .icons import IconCatalog, IconEntry
from .plan import ActionStep, PlanExecutor, TestPlan, load_plan_from_yaml
from .smart_agent import (
    AppSearchStrategy,
    BaseVoiceAdapter,
    DummyVoiceAdapter,
    KnowledgeBase,
    ScreenContext,
    SmartTestAgent,
    UnexpectedScreenHandler,
    VoiceTestCase,
)

__all__ = [
    "DeviceProfile",
    "Screen",
    "DeviceRegistry",
    "ADBDriver",
    "DummyDriver",
    "IconCatalog",
    "IconEntry",
    "ActionStep",
    "TestPlan",
    "PlanExecutor",
    "load_plan_from_yaml",
    "SmartTestAgent",
    "KnowledgeBase",
    "AppSearchStrategy",
    "UnexpectedScreenHandler",
    "VoiceTestCase",
    "BaseVoiceAdapter",
    "DummyVoiceAdapter",
    "ScreenContext",
]
