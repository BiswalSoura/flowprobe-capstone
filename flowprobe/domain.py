from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Action:
    key: str
    label: str
    area: str
    kind: str
    value: str = ""


@dataclass(frozen=True)
class Observation:
    screen: str
    fields: dict[str, str]
    actions: tuple[Action, ...]


@dataclass(frozen=True)
class Step:
    intent: str
    kind: str
    value: str = ""


@dataclass(frozen=True)
class Goal:
    title: str
    steps: dict[str, Step]
    checkpoint: str
    expected: dict[str, str]


class BrowserAdapter(Protocol):
    """Only the adapter sees page-specific element handles and rendering details."""

    def observe(self) -> Observation: ...
    def perform(self, observation: Observation, action: Action, value: str) -> None: ...
    def screenshot(self) -> bytes | None: ...
