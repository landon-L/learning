"""Icon catalog management with versioning and update hooks."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class IconEntry:
    """Metadata for a single icon used in automation flows."""

    name: str
    screen: str
    x: int
    y: int
    description: str = ""


class IconCatalog:
    """Stores icon coordinates and version information."""

    def __init__(self, version: str = "0.0.0", icons: Optional[List[IconEntry]] = None):
        self.version = version
        self.icons: Dict[str, IconEntry] = {}
        icons = icons or []
        for icon in icons:
            self.icons[icon.name] = icon

    def resolve(self, name: str, screen: Optional[str] = None) -> IconEntry:
        if name not in self.icons:
            raise KeyError(f"Icon '{name}' not found")
        icon = self.icons[name]
        if screen and icon.screen != screen:
            raise KeyError(f"Icon '{name}' is defined for screen '{icon.screen}' not '{screen}'")
        return icon

    def add_or_update(self, entry: IconEntry) -> None:
        self.icons[entry.name] = entry

    def available_icons(self) -> List[IconEntry]:
        return list(self.icons.values())

    def to_dict(self) -> Dict:
        return {
            "version": self.version,
            "icons": [
                {
                    "name": icon.name,
                    "screen": icon.screen,
                    "x": icon.x,
                    "y": icon.y,
                    "description": icon.description,
                }
                for icon in self.icons.values()
            ],
        }

    @staticmethod
    def from_dict(payload: Dict) -> "IconCatalog":
        icons = [IconEntry(**entry) for entry in payload.get("icons", [])]
        return IconCatalog(version=payload.get("version", "0.0.0"), icons=icons)

    @staticmethod
    def load(path: Path) -> "IconCatalog":
        if not path.exists():
            return IconCatalog()
        data = JsonSerializer.loads(path.read_text(encoding="utf-8"))
        return IconCatalog.from_dict(data)

    def persist(self, path: Path) -> None:
        path.write_text(JsonSerializer.dumps(self.to_dict()), encoding="utf-8")

    def merge_remote(self, payload: Dict) -> None:
        """Update the catalog using a remote payload (e.g., versioned CDN)."""

        incoming_version = payload.get("version", self.version)
        if incoming_version == self.version:
            return
        merged = IconCatalog.from_dict(payload)
        self.version = merged.version
        for icon in merged.available_icons():
            self.add_or_update(icon)


class JsonSerializer:
    @staticmethod
    def dumps(data: object) -> str:
        import json

        return json.dumps(data, ensure_ascii=False, indent=2)

    @staticmethod
    def loads(payload: str):
        import json

        return json.loads(payload)
