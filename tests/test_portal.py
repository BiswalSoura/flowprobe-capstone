import json
from dataclasses import asdict
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from flowprobe.portal import PortalHandler
from flowprobe.policies import load_ranker
from flowprobe.scenarios import Case, GOALS
from flowprobe.simulator import FixtureSimulator


class PortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), PortalHandler)
        cls.server.ranker = load_ranker(Path(__file__).resolve().parents[1] / "evidence/ranker.pt")
        cls.worker = Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"
        cls.client = build_opener(ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def post(self, payload, origin=None):
        request = Request(self.origin + "/api/decision", data=json.dumps(payload).encode(),
                          headers={"Content-Type":"application/json", "Origin":origin or self.origin})
        with self.client.open(request, timeout=5) as reply:
            return json.load(reply)

    def test_site_assets_and_cross_origin_protection(self):
        for path in ("/", "/style.css", "/app.js", "/fixture-core.js", "/review", "/review.js"):
            with self.client.open(self.origin + path) as reply:
                self.assertGreater(len(reply.read()), 0)
        with self.assertRaises(HTTPError) as error:
            self.post({}, "https://example.com")
        self.assertEqual(error.exception.code, 403)

    def test_visible_workflow_scoring_contract(self):
        with FixtureSimulator() as fixture:
            for name in GOALS:
                for faulty in (False, True):
                    with self.subTest(name=name, faulty=faulty):
                        fixture.load(Case(name,5,0,faulty).path)
                        states = []
                        for _ in range(9):
                            current = fixture.observe()
                            states.append(asdict(current))
                            response = self.post({"states":states, "workflow":name, "policy":"neural", "budget":8})
                            if "result" in response:
                                break
                            command = response["next"]
                            chosen = next(a for a in current.actions if a.key==command["key"])
                            fixture.perform(current, chosen, command["value"])
                        self.assertEqual(response["result"]["outcome"], "regression" if faulty else "pass")
