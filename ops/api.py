import argparse
import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .harness import Conflict, Harness, Store
from .models import OpenAIModel, demo_model
from .tools import MockTools, bounded, fields

RUN = re.compile(r"/runs/([a-f0-9]{32})")
APPROVAL = re.compile(r"/runs/([a-f0-9]{32})/approval")


def handler_for(harness, mode="Offline demo"):
    page = Path(__file__).with_name("chat.html").read_text(encoding="utf-8")
    chat = page.replace("{{mode}}", mode).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def reply(self, code, payload):
            data = json.dumps(payload).encode("utf-8")
            self.send_data(code, data, "application/json")

        def send_data(self, code, data, content_type):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def body(self):
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 8192:
                raise ValueError("Expected 1 to 8192 bytes of JSON")
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Expected Content-Type application/json")
            return json.loads(self.rfile.read(size))

        def do_GET(self):
            if self.path == "/":
                self.send_data(200, chat, "text/html; charset=utf-8")
                return
            match = RUN.fullmatch(self.path)
            if match:
                try:
                    self.reply(200, harness.store.get(match[1]))
                    return
                except KeyError:
                    pass
            self.reply(404, {"error": "Run or route not found"})

        def do_POST(self):
            try:
                if self.path == "/runs":
                    arguments = fields(self.body(), {"objective": bounded(2000)})
                    self.reply(201, harness.start(**arguments))
                elif match := APPROVAL.fullmatch(self.path):
                    arguments = fields(self.body(), {"approval_id": bounded(64),
                                                      "approved": lambda value: type(value) is bool})
                    self.reply(200, harness.decide(match[1], **arguments))
                else:
                    self.reply(404, {"error": "Route not found"})
            except (ValueError, RecursionError, TimeoutError):
                self.reply(400, {"error": "Invalid JSON or request fields"})
            except KeyError:
                self.reply(404, {"error": "Run not found"})
            except Conflict as error:
                self.reply(409, {"error": str(error)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Local operations harness API")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="runs.sqlite3")
    parser.add_argument("--live", action="store_true", help="Use OpenAI instead of the local model")
    args = parser.parse_args()
    model = demo_model
    if args.live:
        key, name = os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_MODEL")
        if not key or not name:
            parser.error("--live requires OPENAI_API_KEY and OPENAI_MODEL")
        model = OpenAIModel(key, name)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    harness = Harness(Store(args.db), model, MockTools())
    mode = "OpenAI · mock tools" if args.live else "Offline demo · mock tools"
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(harness, mode)) as server:
        print(f"Listening on http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
