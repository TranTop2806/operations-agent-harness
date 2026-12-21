# Operations Agent Harness

A local HTTP API runs an operations assistant against three mock tools. The default model exercises the entire workflow offline. An optional OpenAI adapter uses the same execution loop and validation.

## Run and test

Requires Python 3.12 or later. The API and tests use the standard library.

```sh
python -m ops.api
python -m unittest discover -s tests -v
```

Import [the Postman collection](postman/operations.postman_collection.json) and run the requests in order. It starts a read-only run, opens an approval request, inspects the pending incident, approves it, then checks that the same approval cannot be reused. The two loops can also be exercised independently.

| Method and path | Input | Response |
| --- | --- | --- |
| `POST /runs` | `{"objective":"Investigate payments"}` | 201 and the run state |
| `GET /runs/{id}` | Run ID | 200 and the persisted state and history |
| `POST /runs/{id}/approval` | `{"approval_id":"<pending.id>","approved":true}` | 200 and the updated run. A stale or repeated decision returns 409. |

Use `Create incident for payments` to exercise approval. Review `pending.arguments` before deciding. Send `approved: false` to deny the proposal. The incident system is mocked, including after approval.

## Environment variables

No variables are needed for the offline demo. Set `OPENAI_API_KEY` and `OPENAI_MODEL` for `python -m ops.api --live`. The selected model must support JSON object output. Live mode sends the objective and execution history to OpenAI. Use fictional inputs when demonstrating it.

`--port` changes the default port of 8000. `--db` changes the default state file of `runs.sqlite3`. The server listens on loopback.

## Submission materials

- [Short design report](REPORT.md)
- [Postman collection](postman/operations.postman_collection.json)
- [Hugging Face dataset card and JSONL fixtures](datasets/ops)
- [Forms-ready answer and code references](FORM_ANSWER.md)
