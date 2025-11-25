"""Smart UI and voice test agent for automotive systems."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .device import BaseDriver, DeviceRegistry
from .icons import IconCatalog
from .plan import ActionStep, PlanExecutor, TestPlan


@dataclass
class AppSearchStrategy:
    """How to locate and open an app across heterogeneous launcher UIs."""

    app_name: str
    icon_aliases: List[str] = field(default_factory=list)
    discovery_paths: List[List[ActionStep]] = field(default_factory=list)
    fallback_steps: List[ActionStep] = field(default_factory=list)


@dataclass
class ScreenContext:
    """Lightweight context extracted from the current screen."""

    text: str = ""
    tags: List[str] = field(default_factory=list)

    def matches(self, keywords: List[str]) -> bool:
        haystack = (self.text or "").lower() + " " + " ".join(self.tags).lower()
        return all(keyword.lower() in haystack for keyword in keywords)


@dataclass
class UnexpectedScreenHandler:
    """Recovery actions for non-happy-path UI states such as login or errors."""

    name: str
    keywords: List[str]
    recovery_steps: List[ActionStep]

    def should_trigger(self, context: ScreenContext) -> bool:
        return context.matches(self.keywords)


@dataclass
class VoiceTestCase:
    """Represents a single voice intent and the expected outcome."""

    phrase: str
    expected_keywords: List[str] = field(default_factory=list)
    post_actions: List[ActionStep] = field(default_factory=list)


class BaseVoiceAdapter:
    """Abstraction for issuing voice commands to the IVI system."""

    def send_voice_command(self, device_id: str, phrase: str) -> str:
        raise NotImplementedError


class DummyVoiceAdapter(BaseVoiceAdapter):
    """Adapter that records voice calls for offline development."""

    def __init__(self) -> None:
        self.log: List[str] = []

    def send_voice_command(self, device_id: str, phrase: str) -> str:
        message = f"VOICE {device_id}: {phrase}"
        self.log.append(message)
        return message


class KnowledgeBase:
    """Stores reusable patterns for app discovery and unexpected screen recovery."""

    def __init__(self) -> None:
        self.app_strategies: Dict[str, AppSearchStrategy] = {}
        self.handlers: List[UnexpectedScreenHandler] = []

    def register_app_strategy(self, strategy: AppSearchStrategy) -> None:
        self.app_strategies[strategy.app_name] = strategy

    def add_handler(self, handler: UnexpectedScreenHandler) -> None:
        self.handlers.append(handler)

    def get_strategy(self, app_name: str) -> Optional[AppSearchStrategy]:
        return self.app_strategies.get(app_name)

    def find_handler(self, context: ScreenContext) -> Optional[UnexpectedScreenHandler]:
        for handler in self.handlers:
            if handler.should_trigger(context):
                return handler
        return None


class SmartTestAgent:
    """Combines heuristic planning, knowledge base, and voice adapters."""

    def __init__(
        self,
        registry: DeviceRegistry,
        catalog: IconCatalog,
        driver: BaseDriver,
        knowledge_base: Optional[KnowledgeBase] = None,
        voice_adapter: Optional[BaseVoiceAdapter] = None,
    ) -> None:
        self.registry = registry
        self.catalog = catalog
        self.driver = driver
        self.executor = PlanExecutor(registry, catalog, driver)
        self.knowledge_base = knowledge_base or KnowledgeBase()
        self.voice_adapter = voice_adapter or DummyVoiceAdapter()

    def plan_for_app(self, device_id: str, app_name: str, screen: str = "main") -> TestPlan:
        strategy = self.knowledge_base.get_strategy(app_name)
        if not strategy:
            raise KeyError(f"No strategy registered for app '{app_name}'")
        steps: List[ActionStep] = []
        for path in strategy.discovery_paths:
            steps.extend(path)
            for alias in strategy.icon_aliases:
                steps.append(ActionStep(type="tap_icon", screen=screen, icon=alias))
        steps.extend(strategy.fallback_steps)
        return TestPlan(name=f"open-{app_name}", device_id=device_id, steps=steps)

    def open_app(self, device_id: str, app_name: str, screen: str = "main") -> List[str]:
        plan = self.plan_for_app(device_id, app_name, screen=screen)
        return self.executor.execute(plan)

    def recover_if_needed(self, device_id: str, context: ScreenContext) -> Optional[List[str]]:
        handler = self.knowledge_base.find_handler(context)
        if not handler:
            return None
        plan = TestPlan(
            name=f"recover-{handler.name}",
            device_id=device_id,
            steps=handler.recovery_steps,
        )
        return self.executor.execute(plan)

    def run_voice_case(self, device_id: str, case: VoiceTestCase) -> List[str]:
        responses: List[str] = []
        responses.append(self.voice_adapter.send_voice_command(device_id, case.phrase))
        if case.post_actions:
            plan = TestPlan(
                name=f"voice-followup-{case.phrase}",
                device_id=device_id,
                steps=case.post_actions,
            )
            responses.extend(self.executor.execute(plan))
        return responses
