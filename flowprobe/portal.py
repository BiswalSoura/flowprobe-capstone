"""Serve Orchard Supply and score the visible order controls on the local machine."""
import argparse
from dataclasses import asdict
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import webbrowser

from .domain import Action, Observation
from .engine import run
from .fixture import FixtureHandler
from .policies import load_ranker, rule_scores
from .scenarios import GOALS


class NextAction(Exception):
    def __init__(self, command):
        self.command = command


class ObservedPath:
    """Reconstruct policy state from the short sequence observed in the browser."""
    def __init__(self, states):
        self.states = states
        self.position = 0

    def observe(self):
        return self.states[self.position]

    def perform(self, observation, action, value):
        if self.position + 1 == len(self.states):
            raise NextAction({"key": action.key, "label": action.label, "kind": action.kind, "value": value})
        self.position += 1


def decode_state(row):
    if not isinstance(row, dict) or not isinstance(row.get("screen"), str):
        raise ValueError("Invalid screen.")
    fields = row.get("fields")
    actions = row.get("actions")
    if not isinstance(fields, dict) or len(fields) > 12 or not isinstance(actions, list) or len(actions)>24:
        raise ValueError("Invalid observation.")
    if not all(isinstance(k,str) and isinstance(v,str) and max(len(k),len(v))<=120 for k,v in fields.items()):
        raise ValueError("Invalid field value.")
    items = []
    for raw in actions:
        if not isinstance(raw,dict) or set(raw) != {"key","label","kind","value","area"}:
            raise ValueError("Invalid control.")
        if not all(isinstance(v,str) and len(v)<=120 for v in raw.values()) or raw["kind"] not in {"click","fill"}:
            raise ValueError("Invalid control value.")
        items.append(Action(**raw))
    if len(set(a.key for a in items)) != len(items):
        raise ValueError("Ambiguous control.")
    return Observation(row["screen"], fields, tuple(items))


def decide(body, neural):
    budget = body["budget"]
    states = body["states"]
    if type(budget) is not int or not 1 <= budget <= 20 or not isinstance(states,list) or not 1 <= len(states) <= budget+1:
        raise ValueError("Invalid run length.")
    policy = {"neural": neural, "rules": rule_scores}[body["policy"]]
    goal = GOALS[body["workflow"]]
    try:
        result = run(ObservedPath([decode_state(row) for row in states]), goal, policy, budget)
    except NextAction as pending:
        return {"next": pending.command}
    return {"result": asdict(result)}


class PortalHandler(FixtureHandler):
    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin") != "http://"+host:
            self.send_error(403)
            return
        if urlsplit(self.path).path != "/api/decision":
            self.send_error(404)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(415)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 96000:
                self.send_error(413)
                return
            result = decide(json.loads(self.rfile.read(size)), self.server.ranker.scores)
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            self.send_error(400, "Invalid workflow observation")
            return
        body = json.dumps(result, allow_nan=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="Start the local Orchard Supply portal.")
    parser.add_argument("--port", type=int, default=8674)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    model = load_ranker(Path(__file__).resolve().parents[1] / "evidence/ranker.pt")
    with ThreadingHTTPServer(("127.0.0.1", args.port), PortalHandler) as server:
        server.ranker = model
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Orchard Supply  {url}/\nWorkflow review  {url}/review", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
