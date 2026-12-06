"""Target-owned lifecycle for approved functional test scenarios."""
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from typing import ContextManager, Protocol

from .browser import ChromeFixture
from .domain import BrowserAdapter, Goal
from .fixture import serve_fixture
from .scenarios import Case, GOALS, SPLITS
from .simulator import FixtureSimulator


@dataclass(frozen=True)
class TestSession:
    browser: BrowserAdapter
    reset: Callable[[], None]


class WorkflowTarget(Protocol):
    name: str
    version: str

    def goal(self, case: Case) -> Goal: ...
    def session(self, case: Case, backend: str) -> ContextManager[TestSession]: ...


@contextmanager
def local_browser(backend="simulator"):
    if backend == "chromium":
        with serve_fixture() as origin, ChromeFixture(origin) as browser:
            yield browser
    elif backend == "simulator":
        with FixtureSimulator() as simulator:
            yield simulator
    else:
        raise ValueError("Unknown fixture backend.")


class OrchardTarget:
    name = "orchard-supply"
    version = "1"

    def goal(self, case):
        if (case.workflow not in GOALS or type(case.family) is not int
                or case.family not in sum(SPLITS.values(), ()) or type(case.variant) is not int
                or not 0 <= case.variant <= 4 or type(case.faulty) is not bool):
            raise ValueError("Case is outside the bundled fixture.")
        return GOALS[case.workflow]

    @contextmanager
    def session(self, case, backend):
        self.goal(case)
        with local_browser(backend) as browser:
            def reset():
                browser.load(case.path)
            reset()
            yield TestSession(browser, reset)
