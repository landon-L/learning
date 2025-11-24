"""Device and driver abstractions for IVI UI automation."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


class CommandError(RuntimeError):
    """Raised when an underlying automation command fails."""


@dataclass
class Screen:
    """Represents a physical screen on the IVI system."""

    name: str
    width: int
    height: int
    index: int = 0
    offset_x: int = 0
    offset_y: int = 0

    def translate_coordinates(self, x: int, y: int) -> tuple[int, int]:
        """Translate logical coordinates to absolute values for the device."""

        if x < 0 or y < 0:
            raise ValueError("Coordinates must be non-negative")
        if x > self.width or y > self.height:
            raise ValueError(
                f"Coordinates ({x}, {y}) exceed screen bounds {self.width}x{self.height}"
            )
        return x + self.offset_x, y + self.offset_y


@dataclass
class DeviceProfile:
    """A connected IVI device with potentially multiple screens."""

    device_id: str
    screens: List[Screen] = field(default_factory=list)
    icon_catalog_version: str = "0.0.0"
    metadata: Dict[str, str] = field(default_factory=dict)

    def screen_by_name(self, name: str) -> Screen:
        for screen in self.screens:
            if screen.name == name:
                return screen
        raise KeyError(f"Screen '{name}' not found on device {self.device_id}")


class BaseDriver:
    """Common driver interface."""

    def tap(self, device: DeviceProfile, screen: Screen, x: int, y: int) -> str:
        raise NotImplementedError

    def swipe(
        self, device: DeviceProfile, screen: Screen, x1: int, y1: int, x2: int, y2: int, duration_ms: int
    ) -> str:
        raise NotImplementedError

    def input_text(self, device: DeviceProfile, text: str) -> str:
        raise NotImplementedError

    def launch_activity(self, device: DeviceProfile, activity: str) -> str:
        raise NotImplementedError


class ADBDriver(BaseDriver):
    """ADB-based driver that mirrors common human interactions."""

    def __init__(self, adb_path: str = "adb"):
        self.adb_path = adb_path

    def _run(self, device_id: str, args: List[str]) -> str:
        cmd = [self.adb_path, "-s", device_id] + args
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise CommandError(result.stderr.strip() or "ADB command failed")
        return result.stdout.strip()

    def tap(self, device: DeviceProfile, screen: Screen, x: int, y: int) -> str:
        tx, ty = screen.translate_coordinates(x, y)
        return self._run(device.device_id, ["shell", "input", "tap", str(tx), str(ty)])

    def swipe(
        self, device: DeviceProfile, screen: Screen, x1: int, y1: int, x2: int, y2: int, duration_ms: int
    ) -> str:
        sx1, sy1 = screen.translate_coordinates(x1, y1)
        sx2, sy2 = screen.translate_coordinates(x2, y2)
        return self._run(
            device.device_id,
            ["shell", "input", "swipe", str(sx1), str(sy1), str(sx2), str(sy2), str(duration_ms)],
        )

    def input_text(self, device: DeviceProfile, text: str) -> str:
        return self._run(device.device_id, ["shell", "input", "text", text])

    def launch_activity(self, device: DeviceProfile, activity: str) -> str:
        return self._run(device.device_id, ["shell", "am", "start", "-n", activity])


class DummyDriver(BaseDriver):
    """Driver that records actions without touching hardware (useful for testing)."""

    def __init__(self) -> None:
        self.log: List[str] = []

    def tap(self, device: DeviceProfile, screen: Screen, x: int, y: int) -> str:
        tx, ty = screen.translate_coordinates(x, y)
        message = f"TAP {device.device_id} {screen.name} ({tx},{ty})"
        self.log.append(message)
        return message

    def swipe(
        self, device: DeviceProfile, screen: Screen, x1: int, y1: int, x2: int, y2: int, duration_ms: int
    ) -> str:
        sx1, sy1 = screen.translate_coordinates(x1, y1)
        sx2, sy2 = screen.translate_coordinates(x2, y2)
        message = f"SWIPE {device.device_id} {screen.name} ({sx1},{sy1})->({sx2},{sy2}) {duration_ms}ms"
        self.log.append(message)
        return message

    def input_text(self, device: DeviceProfile, text: str) -> str:
        message = f"TEXT {device.device_id} '{text}'"
        self.log.append(message)
        return message

    def launch_activity(self, device: DeviceProfile, activity: str) -> str:
        message = f"ACTIVITY {device.device_id} {activity}"
        self.log.append(message)
        return message


class DeviceRegistry:
    """Tracks available devices and their screen layouts."""

    def __init__(self):
        self.devices: Dict[str, DeviceProfile] = {}

    def register(self, profile: DeviceProfile) -> None:
        self.devices[profile.device_id] = profile

    def get(self, device_id: str) -> DeviceProfile:
        if device_id not in self.devices:
            raise KeyError(f"Device '{device_id}' is not registered")
        return self.devices[device_id]

    def all(self) -> List[DeviceProfile]:
        return list(self.devices.values())

    def persist(self, path: Path) -> None:
        payload = []
        for device in self.devices.values():
            payload.append(
                {
                    "device_id": device.device_id,
                    "icon_catalog_version": device.icon_catalog_version,
                    "metadata": device.metadata,
                    "screens": [
                        {
                            "name": s.name,
                            "width": s.width,
                            "height": s.height,
                            "index": s.index,
                            "offset_x": s.offset_x,
                            "offset_y": s.offset_y,
                        }
                        for s in device.screens
                    ],
                }
            )
        path.write_text(JsonSerializer.dumps(payload), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "DeviceRegistry":
        registry = DeviceRegistry()
        if not path.exists():
            return registry
        data = JsonSerializer.loads(path.read_text(encoding="utf-8"))
        for item in data:
            screens = [Screen(**screen) for screen in item.get("screens", [])]
            profile = DeviceProfile(
                device_id=item["device_id"],
                screens=screens,
                icon_catalog_version=item.get("icon_catalog_version", "0.0.0"),
                metadata=item.get("metadata", {}),
            )
            registry.register(profile)
        return registry


class JsonSerializer:
    """Lightweight serializer to avoid external dependencies here."""

    @staticmethod
    def dumps(data: object) -> str:
        import json

        return json.dumps(data, ensure_ascii=False, indent=2)

    @staticmethod
    def loads(payload: str):
        import json

        return json.loads(payload)
