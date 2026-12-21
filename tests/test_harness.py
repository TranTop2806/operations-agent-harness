import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

from ops.api import handler_for
from ops.harness import Conflict, Harness, Store
from ops.models import demo_model, tool
from ops.tools import MockTools


class HarnessTests(unittest.TestCase):
    def setUp(self):
        work = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(work) / "runs.sqlite3"
        self.store = Store(self.path)
        self.tools = MockTools()
        self.incident_calls = 0
        create = self.tools.create_incident

        def count(**kwargs):
            self.incident_calls += 1
            return create(**kwargs)

        self.tools.create_incident = count

    def harness(self, model=demo_model, **limits):
        return Harness(self.store, model, self.tools, **limits)

    def test_success_and_trace_persist(self):
        run = self.harness().start("Investigate payments")
        self.assertEqual(run["status"], "completed")
        self.assertIn("degraded", run["answer"])
        results = [item["tool"] for item in run["history"] if item["event"] == "tool_result"]
        self.assertEqual(results, ["get_service_status", "search_knowledge_base"])
        self.assertEqual(Store(self.path).get(run["id"]), run)

    def test_transient_read_recovers(self):
        real = self.tools.get_service_status
        calls = []

        def flaky(service_name):
            calls.append(service_name)
            if len(calls) == 1:
                raise ConnectionError
            return real(service_name)

        self.tools.get_service_status = flaky
        run = self.harness().start("Investigate payments")
        self.assertEqual(calls, ["payments", "payments"])
        self.assertIn("degraded", run["answer"])
        self.assertIn("tool_error", {item["event"] for item in run["history"]})

    def test_bad_output_is_not_forwarded(self):
        self.tools.get_service_status = lambda **_: {"status": "invented"}
        run = self.harness().start("Investigate payments")
        self.assertIn("unavailable", run["answer"])
        self.assertNotIn("invented", json.dumps(run["history"]))

    def test_malformed_model_and_invalid_inputs(self):
        script = iter(["broken JSON", tool("get_service_status", service_name=42),
                       '{"kind":"final","answer":"No observations."}'])
        run = self.harness(lambda *_: next(script)).start("Triage")
        self.assertEqual(run["status"], "completed")
        self.assertEqual(sum(e["event"] == "invalid_action" for e in run["history"]), 2)
        self.assertNotIn("tool_started", {e["event"] for e in run["history"]})

    def test_approval_can_resume_after_restart_and_is_claimed_once(self):
        run = self.harness().start("Create incident for payments")
        self.assertEqual(run["status"], "awaiting_approval")
        self.assertEqual(self.incident_calls, 0)
        approval = run["pending"]["id"]

        def decide():
            try:
                resumed = Harness(Store(self.path), demo_model, self.tools)
                return resumed.decide(run["id"], approval, True)["status"]
            except Conflict:
                return "conflict"

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: decide(), range(2)))
        self.assertCountEqual(outcomes, ["completed", "conflict"])
        self.assertEqual(self.incident_calls, 1)

    def test_stale_and_denied_approval_never_call_write(self):
        harness = self.harness()
        run = harness.start("Create incident for identity")
        with self.assertRaises(Conflict):
            harness.decide(run["id"], "wrong", True)
        denied = harness.decide(run["id"], run["pending"]["id"], False)
        self.assertEqual(denied["status"], "denied")
        self.assertEqual(self.incident_calls, 0)

    def test_write_timeout_is_not_retried(self):
        harness = self.harness(call_timeout=0.1)
        run = harness.start("Create incident for payments")
        release = Event()
        attempts = []
        self.addCleanup(release.set)

        def slow(**kwargs):
            attempts.append(kwargs)
            release.wait(2)

        self.tools.create_incident = slow
        result = harness.decide(run["id"], run["pending"]["id"], True)
        self.assertEqual(result["status"], "incident_outcome_unknown")
        self.assertEqual(attempts, [run["pending"]["arguments"]])

    def test_step_limit(self):
        model = lambda *_: tool("get_service_status", service_name="payments")
        run = self.harness(model, max_steps=2).start("Run forever")
        self.assertEqual((run["status"], run["steps"]), ("step_limit", 2))

    def test_elapsed_limit_with_blocking_model(self):
        release = Event()
        self.addCleanup(release.set)
        run = self.harness(lambda *_: release.wait(2), max_seconds=0.15).start("Stall")
        self.assertEqual(run["status"], "time_limit")

    def test_http_approval_flow(self):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0),
                                                      handler_for(self.harness())))
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"

        def call(path, body=None):
            data = json.dumps(body).encode() if body is not None else None
            with urlopen(Request(base + path, data=data, headers={
                "Content-Type": "application/json"
            }), timeout=3) as response:
                return response.status, json.load(response)

        code, run = call("/runs", {"objective": "Create incident for payments"})
        self.assertEqual(code, 201)
        path = "/runs/" + run["id"]
        self.assertEqual(call(path)[1]["status"], "awaiting_approval")
        approval = {"approval_id": run["pending"]["id"], "approved": True}
        self.assertEqual(call(path + "/approval", approval)[1]["status"], "completed")
        with self.assertRaises(HTTPError) as caught:
            call(path + "/approval", approval)
        self.assertEqual(caught.exception.code, 409)
        caught.exception.close()
