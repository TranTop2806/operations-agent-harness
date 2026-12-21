import json
import logging
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from queue import Empty, Queue
from threading import BoundedSemaphore, Thread
from time import monotonic

from .tools import SCHEMAS, bounded, choices, fields

LOG = logging.getLogger(__name__)


class Conflict(Exception):
    pass


class Deadline(Exception):
    pass


class Saturated(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, state TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(self.path)

    def save(self, run):
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO runs VALUES (?, ?)", (run["id"], json.dumps(run)))

    def get(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT state FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return json.loads(row[0])

    def decide(self, run_id, approval_id, approved):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                raise KeyError(run_id)
            run = json.loads(row[0])
            pending = run["pending"]
            if run["status"] != "awaiting_approval" or pending["id"] != approval_id:
                raise Conflict("Approval is stale, unknown, or already decided")
            run.update(status="running" if approved else "denied", pending=None)
            event(run, "approval_decided", approved=approved, proposal=pending)
            db.execute("UPDATE runs SET state = ? WHERE id = ?", (json.dumps(run), run_id))
        return run, pending["arguments"]


def event(run, kind, **data):
    run["history"].append({
        "at": datetime.now(timezone.utc).isoformat(), "step": run["steps"],
        "event": kind, **data,
    })
    LOG.info(json.dumps({"run_id": run["id"], "step": run["steps"], "event": kind}))


class Harness:
    def __init__(self, store, model, tools, max_steps=8, max_seconds=25,
                 call_timeout=6, read_attempts=2):
        if min(max_steps, max_seconds, call_timeout, read_attempts) <= 0:
            raise ValueError("Execution limits must be positive")
        self.store, self.model, self.tools = store, model, tools
        self.max_steps, self.max_seconds = max_steps, max_seconds
        self.call_timeout, self.read_attempts = call_timeout, read_attempts
        self.workers = BoundedSemaphore(16)

    def start(self, objective):
        fields({"objective": objective}, {"objective": bounded(2000)})
        run = {"id": uuid.uuid4().hex, "objective": objective, "steps": 0,
               "status": "running", "pending": None, "answer": None,
               "incident_attempted": False, "active_seconds": 0.0, "history": []}
        self.record(run, "started")
        return self.advance(run)

    def decide(self, run_id, approval_id, approved):
        fields({"id": approval_id, "approved": approved},
               {"id": bounded(64), "approved": lambda value: type(value) is bool})
        run, arguments = self.store.decide(run_id, approval_id, approved)
        return self.advance(run, arguments) if approved else run

    def record(self, run, kind, **data):
        event(run, kind, **data)
        self.store.save(run)

    def invoke(self, deadline, function, *args, **kwargs):
        timeout = min(deadline - monotonic(), self.call_timeout)
        if timeout <= 0:
            raise Deadline
        if not self.workers.acquire(blocking=False):
            raise Saturated
        result = Queue(maxsize=1)

        def execute():
            try:
                result.put((True, function(*args, **kwargs)))
            except Exception as error:
                result.put((False, error))
            finally:
                self.workers.release()

        try:
            Thread(target=execute, daemon=True).start()
        except Exception:
            self.workers.release()
            raise
        try:
            success, value = result.get(timeout=timeout)
        except Empty:
            raise TimeoutError from None
        if not success:
            raise value
        return value

    def call_tool(self, run, deadline, name, arguments):
        write = name == "create_incident"
        for attempt in range(1, (1 if write else self.read_attempts) + 1):
            self.record(run, "tool_started", tool=name, attempt=attempt)
            try:
                result = self.invoke(deadline, getattr(self.tools, name), **arguments)
                fields(result, SCHEMAS[name][1])
                if name == "get_service_status" and result["service_name"] != arguments["service_name"]:
                    raise ValueError("Response service mismatch")
            except Deadline:
                raise
            except Exception as error:
                self.record(run, "tool_error", tool=name, attempt=attempt,
                            error=type(error).__name__)
                if write:
                    return False
                if not isinstance(error, (TimeoutError, ConnectionError)):
                    break
            else:
                self.record(run, "tool_result", tool=name, result=result)
                return True
        return False

    def advance(self, run, approved_arguments=None):
        started = monotonic()
        deadline = started + self.max_seconds - run["active_seconds"]
        try:
            if approved_arguments is not None:
                run["incident_attempted"] = True
                if not self.call_tool(run, deadline, "create_incident", approved_arguments):
                    run["status"] = "incident_outcome_unknown"
                    return run
            while run["steps"] < self.max_steps:
                if monotonic() >= deadline:
                    raise Deadline
                run["steps"] += 1
                self.record(run, "model_started")
                try:
                    raw = self.invoke(deadline, self.model, run["objective"],
                                      json.dumps(run["history"]))
                    if not isinstance(raw, str) or len(raw) > 10000:
                        raise ValueError("Invalid model payload")
                    action = json.loads(raw)
                    if type(action) is dict and action.get("kind") == "final":
                        fields(action, {"kind": choices("final"), "answer": bounded(4000)})
                        run.update(status="completed", answer=action["answer"])
                        return run
                    fields(action, {"kind": choices("tool"), "name": choices(*SCHEMAS),
                                    "arguments": lambda value: type(value) is dict})
                    name, arguments = action["name"], action["arguments"]
                    fields(arguments, SCHEMAS[name][0])
                    if name == "create_incident" and run["incident_attempted"]:
                        raise ValueError("One incident attempt per run")
                except Deadline:
                    raise
                except (ValueError, RecursionError) as error:
                    self.record(run, "invalid_action",
                                error=str(error) if type(error) is ValueError else type(error).__name__)
                    continue
                except Exception as error:
                    self.record(run, "model_error", error=type(error).__name__)
                    continue
                self.record(run, "tool_proposed", tool=name, arguments=arguments)
                if name == "create_incident":
                    run.update(status="awaiting_approval",
                               pending={"id": uuid.uuid4().hex, "arguments": arguments})
                    return run
                self.call_tool(run, deadline, name, arguments)
            run["status"] = "step_limit"
        except Deadline:
            run["status"] = "time_limit"
        finally:
            run["active_seconds"] += monotonic() - started
            self.record(run, run["status"])
        return run
