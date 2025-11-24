"""FastAPI backend exposing automation capabilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .device import ADBDriver, DeviceProfile, DeviceRegistry, Screen
from .icons import IconCatalog
from .plan import ActionStep, PlanExecutor, TestPlan

DATA_DIR = Path("automation_data")
DATA_DIR.mkdir(exist_ok=True)

device_store = DeviceRegistry.load(DATA_DIR / "devices.json")
icon_catalog = IconCatalog.load(DATA_DIR / "icons.json")
adb_driver = ADBDriver()
executor = PlanExecutor(device_store, icon_catalog, adb_driver)

app = FastAPI(title="IVI UI Automation Service", version="1.0")

app.mount("/frontend", StaticFiles(directory=Path(__file__).parent / "frontend"), name="frontend")


@app.get("/devices")
def list_devices() -> List[Dict[str, Any]]:
    return [
        {
            "device_id": device.device_id,
            "icon_catalog_version": device.icon_catalog_version,
            "metadata": device.metadata,
            "screens": [screen.__dict__ for screen in device.screens],
        }
        for device in device_store.all()
    ]


@app.post("/devices")
def register_device(payload: Dict[str, Any]) -> Dict[str, str]:
    screens = [Screen(**screen) for screen in payload.get("screens", [])]
    profile = DeviceProfile(
        device_id=payload["device_id"],
        screens=screens,
        icon_catalog_version=payload.get("icon_catalog_version", icon_catalog.version),
        metadata=payload.get("metadata", {}),
    )
    device_store.register(profile)
    device_store.persist(DATA_DIR / "devices.json")
    return {"status": "ok"}


@app.post("/icons/update")
def update_icons(payload: Dict[str, Any]) -> Dict[str, str]:
    try:
        icon_catalog.merge_remote(payload)
    finally:
        icon_catalog.persist(DATA_DIR / "icons.json")
    for device in device_store.all():
        device.icon_catalog_version = icon_catalog.version
    device_store.persist(DATA_DIR / "devices.json")
    return {"status": "ok", "version": icon_catalog.version}


@app.get("/icons")
def list_icons() -> Dict[str, Any]:
    return icon_catalog.to_dict()


@app.post("/plans/run")
def run_plan(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        steps_payload = payload.get("steps", [])
        steps = [ActionStep(**step) for step in steps_payload]
        plan = TestPlan(
            name=payload.get("name", "ad-hoc"),
            device_id=payload["device_id"],
            steps=steps,
        )
        results = executor.execute(plan)
        return {"status": "ok", "results": results}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/frontend/ui")
def open_frontend() -> FileResponse:
    index = Path(__file__).parent / "frontend" / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="Frontend not available")
    return FileResponse(index)
