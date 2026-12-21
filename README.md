# Operations Agent Harness

A local HTTP API runs an operations assistant against three mock tools. The default model exercises the entire workflow offline. An optional OpenAI adapter uses the same execution loop and validation.

## Public chatbot demo

Open the [public Hugging Face demo](https://toppro225-operations-agent-harness.static.hf.space/index.html) without an account. It runs the Python harness and mock tools in a browser worker using Pyodide. SQLite state and traces stay in the current browser tab and reset on reload. The hosted demo calls no model API and creates synthetic incident receipts.

To rebuild the static deployment, run `python deploy/build_space.py <output-folder>` and upload the four generated files to the [Static Space](https://huggingface.co/spaces/toppro225/operations-agent-harness). The browser demo uses synchronous calls to the bundled mock tools. The local API exercises threaded call timeouts and supports the optional live model.

## Run and test

Requires Python 3.12 or later. The API and tests use the standard library.

```sh
python -m ops.api
python -m unittest discover -s tests -v
```

Open [the local chatbot](http://127.0.0.1:8000/) while the server is running. Select a sample objective and click **Send**. For incident creation, review the proposed title, description and severity before approving or denying it. Expand **Execution trace** to inspect the run.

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
