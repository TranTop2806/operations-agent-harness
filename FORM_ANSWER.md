# Microsoft Forms — Agent Harness

The solution exposes a local HTTP API backed by a bounded model and tool loop. It uses SQLite to persist the objective, ordered history, current status and pending approval. It validates the shape of every action, tool input and tool result. Reads retry once on timeouts or connection failures. Step and time budgets bound execution. Before an incident can be created, the API shows the exact proposed arguments and requires a matching, single-use approval. The approval transaction prevents a duplicate decision from dispatching a second write. The app runs offline with configurable mock tools and supports an optional live OpenAI model.

The repository contains the short design report, run instructions, Postman collection, mock dataset and automated tests. The tests exercise success, transient read failure, invalid input and output, malformed model responses, concurrent approval, denial, write timeout and the execution limits.

## Code to paste

- Execution loop and approval transaction — `ops/harness.py`
- Tool schemas, validation and mock tools — `ops/tools.py`
- API entry point — `ops/api.py`
- Tests — `tests/test_harness.py`

## Link fields

- [Live chatbot demo](https://toppro225-operations-agent-harness.static.hf.space/index.html)
- [GitHub repository](https://github.com/TranTop2806/operations-agent-harness)
- [Hugging Face dataset](https://huggingface.co/datasets/toppro225/operations-harness-mock)
- [Design report](https://github.com/TranTop2806/operations-agent-harness/blob/main/REPORT.md)
- [Postman collection](https://github.com/TranTop2806/operations-agent-harness/blob/main/postman/operations.postman_collection.json)
