"""Controlled Chromium adapter for the bundled loopback fixture."""

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import websocket

from .domain import Action, Observation


OBSERVE = """(() => {
  const h = document.querySelector('main h1[data-screen]');
  if (!h) return null;
  const fields = Object.fromEntries(Array.from(document.querySelectorAll('main [data-field]'),
    e => [e.dataset.field, e.textContent.trim()]));
  const actions = Array.from(document.querySelectorAll('main [data-action]'))
    .filter(e => e.getClientRects().length > 0 && !e.disabled)
    .map(e => ({key:e.dataset.action, kind:e.dataset.kind,
      label:e.getAttribute('aria-label') || e.textContent.trim(),
      area:e.closest('section')?.getAttribute('aria-label') || 'Page navigation',
      value:e instanceof HTMLInputElement ? e.value : ''}));
  return {screen:h.dataset.screen, fields, actions};
})()"""

EXECUTE = """({key, kind, value}) => {
  const matches = [...document.querySelectorAll('main [data-action]')]
    .filter(e => e.dataset.action === key && e.dataset.kind === kind &&
      e.getClientRects().length > 0 && !e.disabled);
  if (matches.length !== 1) return false;
  const el = matches[0];
  if (kind === 'click' && el instanceof HTMLButtonElement) { el.click(); return true; }
  if (kind === 'fill' && el instanceof HTMLInputElement && el.type === 'text') {
    el.focus(); el.value = value; el.dispatchEvent(new Event('input', {bubbles:true})); return true;
  }
  return false;
}"""


def browser_executable():
    locations = [
        os.getenv("FLOWPROBE_CHROME"),
        shutil.which("chrome"), shutil.which("chromium"),
        str(Path(os.getenv("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe"),
        str(Path(os.getenv("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe"),
        str(Path(os.getenv("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe"),
    ]
    for item in locations:
        if item and Path(item).is_file():
            return item
    raise RuntimeError("Install Chromium or set FLOWPROBE_CHROME to its executable.")


class ChromeFixture:
    def __init__(self, origin):
        parsed = urlsplit(origin)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
            raise ValueError("The fixture browser requires a loopback HTTP origin and an explicit port.")
        if origin != f"http://127.0.0.1:{parsed.port}":
            raise ValueError("Expected a bare fixture origin.")
        self.origin = origin
        self.profile = self.process = self.socket = None
        self.request_id = 0

    def __enter__(self):
        try:
            self.profile = tempfile.TemporaryDirectory(prefix="flowprobe-browser-")
            self.process = subprocess.Popen([
                browser_executable(), "--headless=new", "--remote-debugging-port=0",
                "--remote-debugging-address=127.0.0.1", f"--user-data-dir={self.profile.name}",
                "--disable-background-networking", "--disable-extensions", "--disable-sync",
                "--no-first-run", "--no-default-browser-check", "--no-proxy-server",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                "--window-size=1100,850", "about:blank",
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            rendezvous = Path(self.profile.name) / "DevToolsActivePort"
            deadline = time.monotonic() + 15
            while not rendezvous.exists():
                if time.monotonic() >= deadline or self.process.poll() is not None:
                    raise RuntimeError(
                        "Chromium failed to start an isolated session. "
                        "Verify the executable can launch headlessly or choose the simulator backend."
                    )
                time.sleep(0.04)
            port = int(rendezvous.read_text(encoding="utf-8").splitlines()[0])
            with build_opener(ProxyHandler({})).open(
                f"http://127.0.0.1:{port}/json/list", timeout=5
            ) as response:
                targets = json.load(response)
            endpoint = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
            parsed = urlsplit(endpoint)
            if parsed.scheme != "ws" or parsed.hostname != "127.0.0.1" or parsed.port != port:
                raise RuntimeError("Unexpected Chromium debugging endpoint.")
            self.socket = websocket.create_connection(endpoint, timeout=8, suppress_origin=True)
            self.command("Page.enable")
            self.command("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.socket is not None:
            try:
                self.socket.send(json.dumps({"id": 0, "method": "Browser.close"}))
            except (OSError, websocket.WebSocketException):
                pass
            finally:
                self.socket.close(timeout=0.2)
        if self.process is not None:
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
        if self.profile is not None:
            self.profile.cleanup()

    def _send(self, method, params):
        self.request_id += 1
        self.socket.send(json.dumps({"id": self.request_id, "method": method, "params": params}))
        return self.request_id

    def command(self, method, params=None):
        request_id = self._send(method, params or {})
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            message = json.loads(self.socket.recv())
            if message.get("method") == "Fetch.requestPaused":
                request = message["params"]
                url = urlsplit(request["request"]["url"])
                allowed = (f"{url.scheme}://{url.netloc}" == self.origin
                           and url.path in {"/", "/app.js", "/fixture-core.js", "/style.css"}
                           and request["request"]["method"] == "GET")
                handler = "Fetch.continueRequest" if allowed else "Fetch.failRequest"
                details = {"requestId": request["requestId"]}
                if not allowed:
                    details["errorReason"] = "BlockedByClient"
                self._send(handler, details)
            if message.get("id") == request_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']['message']}")
                return message["result"]
        raise TimeoutError(f"Chromium did not respond to {method}.")

    def evaluate(self, script):
        response = self.command("Runtime.evaluate", {"expression": script, "returnByValue": True})
        if "exceptionDetails" in response:
            raise RuntimeError("The isolated browser failed to evaluate a fixture operation.")
        return response["result"].get("value")

    def load(self, path):
        if not path.startswith("/?"):
            raise ValueError("Expected a scenario path.")
        response = self.command("Page.navigate", {"url": self.origin + path})
        if response.get("errorText"):
            raise RuntimeError("The fixture could not be loaded.")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                document = self.evaluate(
                    f"location.href === {json.dumps(self.origin + path)} && ({OBSERVE})"
                )
            except RuntimeError:
                document = None  # Chromium can replace the execution context during navigation.
            if document:
                return
            time.sleep(0.025)
        raise TimeoutError("Fixture did not render the requested scenario.")

    def observe(self):
        payload = self.evaluate(f"location.origin === {json.dumps(self.origin)} && ({OBSERVE})")
        if not payload:
            raise RuntimeError("An expected fixture screen is not available.")
        candidates = tuple(Action(**item) for item in payload["actions"])
        if len({candidate.key for candidate in candidates}) != len(candidates):
            raise RuntimeError("The fixture exposed duplicate action handles.")
        return Observation(payload["screen"], payload["fields"], candidates)

    def perform(self, observation, action, value):
        if action not in observation.actions or action.kind not in {"click", "fill"}:
            raise ValueError("Only a currently observed click or fill action may be executed.")
        if len(value) > 60:
            raise ValueError("The fixture input limit is 60 characters.")
        if self.observe() != observation:
            raise RuntimeError("The browser state changed before the action could be executed.")
        data = json.dumps({"key": action.key, "kind": action.kind, "value": value})
        guard = f"location.origin === {json.dumps(self.origin)}"
        if not self.evaluate(f"{guard} && ({EXECUTE})({data})"):
            raise RuntimeError("The element no longer matches the observed action contract.")

    def screenshot(self):
        response = self.command("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        return base64.b64decode(response["data"])
