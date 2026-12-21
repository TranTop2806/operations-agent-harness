import json
import uuid
from pathlib import Path


def fields(value, schema):
    if type(value) is not dict or value.keys() != schema.keys():
        raise ValueError(f"Expected fields: {', '.join(schema)}")
    for name, check in schema.items():
        if not check(value[name]):
            raise ValueError(f"Invalid field: {name}")
    return value


def bounded(limit):
    return lambda value: isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def choices(*options):
    return lambda value: isinstance(value, str) and value in options


DOCUMENT = {"title": bounded(200), "summary": bounded(1000)}
STATUS = {"service_name": bounded(80), "status": choices("healthy", "degraded", "down", "unknown")}
INCIDENT = {"title": bounded(160), "description": bounded(2000),
            "severity": choices("SEV1", "SEV2", "SEV3")}


def documents(value):
    if not isinstance(value, list) or len(value) > 5:
        return False
    for document in value:
        fields(document, DOCUMENT)
    return True


SCHEMAS = {
    "search_knowledge_base": ({"query": bounded(300)}, {"matches": documents}),
    "get_service_status": ({"service_name": bounded(80)}, STATUS),
    "create_incident": (INCIDENT, {"incident_id": bounded(80), "status": choices("created")}),
}


class MockTools:
    def __init__(self):
        path = Path(__file__).resolve().parents[1] / "datasets" / "ops" / "fixtures.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.documents = [{"title": row["name"], "summary": row["value"]}
                          for row in rows if row["kind"] == "document"]
        self.services = {row["name"]: row["value"] for row in rows if row["kind"] == "service"}

    def search_knowledge_base(self, query):
        tokens = set(query.lower().split())
        return {"matches": [
            doc for doc in self.documents
            if tokens.intersection((doc["title"] + " " + doc["summary"]).lower().split())
        ][:5]}

    def get_service_status(self, service_name):
        return {"service_name": service_name,
                "status": self.services.get(service_name.lower(), "unknown")}

    def create_incident(self, title, description, severity):
        return {"incident_id": f"INC-{uuid.uuid4().hex[:12]}", "status": "created"}
