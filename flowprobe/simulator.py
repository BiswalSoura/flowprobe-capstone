"""Run the demo portal's shared workflow logic without a browser or network."""

import json
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
from threading import Thread

from .domain import Action, Observation


class FixtureSimulator:
    def __enter__(self):
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Install Node.js to use the fixture simulator.")
        worker = Path(__file__).with_name("fixture_engine.cjs")
        self.process = subprocess.Popen([node, str(worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf-8")
        self.responses = Queue()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()
        return self

    def _read(self):
        for line in self.process.stdout:
            self.responses.put(line)
        self.responses.put(None)

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
        self.reader.join(timeout=2)
        self.process.stdout.close()

    def command(self, method, **params):
        self.process.stdin.write(json.dumps({"method": method, **params}) + "\n")
        self.process.stdin.flush()
        try:
            response = self.responses.get(timeout=5)
        except Empty as error:
            raise TimeoutError("The fixture simulator stopped responding.") from error
        if response is None:
            raise RuntimeError("The fixture simulator exited unexpectedly.")
        payload = json.loads(response)
        if "error" in payload:
            raise RuntimeError(payload["error"])
        return payload["result"]

    def load(self, path):
        if not path.startswith("/?"):
            raise ValueError("Expected a fixture scenario.")
        self.command("load", path=path)

    def observe(self):
        payload = self.command("observe")
        return Observation(payload["screen"], payload["fields"],
                           tuple(Action(**row) for row in payload["actions"]))

    def perform(self, observation, action, value):
        if action not in observation.actions or self.observe() != observation:
            raise ValueError("Only a currently observed fixture action may be executed.")
        self.command("perform", key=action.key, kind=action.kind, value=value)

    def screenshot(self):
        return None
