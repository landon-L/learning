"""Command-line interface for the IVI automation toolkit."""

from __future__ import annotations

import argparse
from pathlib import Path

from .device import ADBDriver, DeviceProfile, DeviceRegistry, DummyDriver, Screen
from .icons import IconCatalog, IconEntry
from .plan import PlanExecutor, load_plan_from_yaml


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="IVI UI automation helper")
    sub = parser.add_subparsers(dest="command", required=True)

    register = sub.add_parser("register", help="Register a device with screens")
    register.add_argument("device_id")
    register.add_argument("screens", help="Path to JSON file with screen definitions")

    plan = sub.add_parser("run", help="Run a YAML test plan using adb")
    plan.add_argument("plan", type=Path, help="Path to YAML plan")
    plan.add_argument("--adb", default="adb", help="adb binary path")
    plan.add_argument("--icons", type=Path, default=Path("automation_data/icons.json"))
    plan.add_argument("--devices", type=Path, default=Path("automation_data/devices.json"))

    dry = sub.add_parser("dry-run", help="Run a YAML plan without adb (prints actions)")
    dry.add_argument("plan", type=Path)

    update = sub.add_parser("update-icons", help="Merge a new icon catalog JSON")
    update.add_argument("payload", type=Path)
    update.add_argument("--icons", type=Path, default=Path("automation_data/icons.json"))

    return parser


def handle_register(args: argparse.Namespace) -> None:
    import json

    screens = [Screen(**entry) for entry in json.loads(Path(args.screens).read_text())]
    registry = DeviceRegistry.load(Path("automation_data/devices.json"))
    registry.register(DeviceProfile(device_id=args.device_id, screens=screens))
    Path("automation_data").mkdir(exist_ok=True)
    registry.persist(Path("automation_data/devices.json"))
    print(f"Registered {args.device_id} with {len(screens)} screens")


def handle_run(args: argparse.Namespace) -> None:
    plan = load_plan_from_yaml(args.plan)
    registry = DeviceRegistry.load(args.devices)
    catalog = IconCatalog.load(args.icons)
    driver = ADBDriver(adb_path=args.adb)
    executor = PlanExecutor(registry, catalog, driver)
    results = executor.execute(plan)
    for line in results:
        print(line)


def handle_dry(args: argparse.Namespace) -> None:
    plan = load_plan_from_yaml(args.plan)
    registry = DeviceRegistry.load(Path("automation_data/devices.json"))
    catalog = IconCatalog.load(Path("automation_data/icons.json"))
    driver = DummyDriver()
    executor = PlanExecutor(registry, catalog, driver)
    for line in executor.execute(plan):
        print(line)


def handle_update_icons(args: argparse.Namespace) -> None:
    import json

    payload = json.loads(args.payload.read_text())
    catalog = IconCatalog.load(args.icons)
    catalog.merge_remote(payload)
    Path(args.icons).parent.mkdir(exist_ok=True)
    catalog.persist(args.icons)
    print(f"Icon catalog updated to version {catalog.version}")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "register":
        handle_register(args)
    elif args.command == "run":
        handle_run(args)
    elif args.command == "dry-run":
        handle_dry(args)
    elif args.command == "update-icons":
        handle_update_icons(args)


if __name__ == "__main__":
    main()
