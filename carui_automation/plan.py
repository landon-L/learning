"""Test plan parsing and execution."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Literal, Optional

from .device import BaseDriver, DeviceProfile, DeviceRegistry
from .icons import IconCatalog


ActionType = Literal["tap", "tap_icon", "swipe", "text", "wait", "launch"]


@dataclass
class ActionStep:
    """Single action inside a test plan."""

    type: ActionType
    screen: Optional[str] = None
    x: Optional[int] = None
    y: Optional[int] = None
    x2: Optional[int] = None
    y2: Optional[int] = None
    duration_ms: int = 300
    text: Optional[str] = None
    icon: Optional[str] = None
    activity: Optional[str] = None


@dataclass
class TestPlan:
    """A series of steps to run against a device."""

    name: str
    device_id: str
    steps: List[ActionStep] = field(default_factory=list)


class PlanExecutor:
    """Runs plans using the chosen driver and registered devices."""

    def __init__(self, registry: DeviceRegistry, catalog: IconCatalog, driver: BaseDriver):
        self.registry = registry
        self.catalog = catalog
        self.driver = driver

    def execute(self, plan: TestPlan) -> List[str]:
        device = self.registry.get(plan.device_id)
        results: List[str] = []
        for step in plan.steps:
            screen = device.screen_by_name(step.screen) if step.screen else device.screens[0]
            if step.type == "tap":
                results.append(self.driver.tap(device, screen, step.x or 0, step.y or 0))
            elif step.type == "tap_icon":
                if not step.icon:
                    raise ValueError("tap_icon requires icon name")
                icon = self.catalog.resolve(step.icon, screen.name)
                results.append(self.driver.tap(device, screen, icon.x, icon.y))
            elif step.type == "swipe":
                results.append(
                    self.driver.swipe(
                        device,
                        screen,
                        step.x or 0,
                        step.y or 0,
                        step.x2 or screen.width,
                        step.y2 or screen.height,
                        step.duration_ms,
                    )
                )
            elif step.type == "text":
                if not step.text:
                    raise ValueError("text action requires text")
                results.append(self.driver.input_text(device, step.text))
            elif step.type == "wait":
                time.sleep(step.duration_ms / 1000)
                results.append(f"WAIT {step.duration_ms}ms")
            elif step.type == "launch":
                if not step.activity:
                    raise ValueError("launch action requires activity")
                results.append(self.driver.launch_activity(device, step.activity))
            else:
                raise ValueError(f"Unsupported action {step.type}")
        return results


def load_plan_from_yaml(path: Path) -> TestPlan:
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    steps = [ActionStep(**step) for step in data.get("steps", [])]
    return TestPlan(name=data.get("name", path.stem), device_id=data["device_id"], steps=steps)
