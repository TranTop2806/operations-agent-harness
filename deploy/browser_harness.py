"""Run the offline model and mock tools inside the browser worker."""

import json
import re
from time import monotonic

from ops.harness import Deadline, Harness, Store
from ops.models import demo_model
from ops.tools import MockTools


class BrowserHarness(Harness):
    def invoke(self, deadline, function, *args, **kwargs):
        # WebAssembly runs in a worker without Python threads. The fixed offline
        # model and tools only compute over small local inputs.
        if monotonic() >= deadline:
            raise Deadline
        result = function(*args, **kwargs)
        if monotonic() >= deadline:
            raise Deadline
        return result


harness = BrowserHarness(Store("browser-runs.sqlite3"), demo_model, MockTools())


def dispatch(path, payload):
    body = json.loads(payload)
    if path == "/runs":
        run = harness.start(body["objective"])
    else:
        approval = re.fullmatch(r"/runs/([a-f0-9]{32})/approval", path)
        if approval is None:
            raise ValueError("Unknown action")
        run = harness.decide(approval[1], body["approval_id"], body["approved"])
    return json.dumps(run)
