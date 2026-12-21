# Operations Agent Harness

## Approach

The API accepts an operations objective. The harness sends the objective and observations to a model, which returns one JSON action per turn. A tool action passes an exact-field input validator and an allowlist before dispatch. The harness validates the output before appending it as an observation. A final action completes the run with an answer. The demo ships with a deterministic model and three synthetic tools. The optional OpenAI adapter consumes the same action protocol.

| Technology | Role |
| --- | --- |
| Python 3.12 standard library | Local HTTP API, validation, tool execution, structured events and tests |
| SQLite in WAL mode | Durable run snapshots with approval transactions |
| OpenAI Chat Completions | Optional live model |
| JSONL and Postman | Reproducible mock inputs and API walkthrough |

## State and database

`runs(id TEXT PRIMARY KEY, state TEXT NOT NULL)` stores one JSON snapshot per run. The snapshot includes the objective, lifecycle status, step count, active execution time, pending proposal, final answer and ordered history. The approval transaction acquires a write lock, checks the run status and exact proposal ID, records the decision, and consumes the pending proposal before any incident dispatch. Denying terminates the run. Approving resumes it with the stored arguments. Concurrent or repeated decisions receive a conflict.

History records UTC timestamps, modeling turns, proposals, attempts, validated results and outcomes. Console events include the run ID and step number for correlation. Raw malformed model content and invalid tool output stay out of the observation history.

## Execution and safety

Runs have eight model turns and 25 seconds of active execution by default. Pausing for approval preserves the accumulated budget. A single invocation waits at most six seconds. Reads retry once on timeouts or connection errors. Malformed actions and provider failures consume model turns. A worker cap limits the number of in-flight model and tool calls. Incident creation is attempted at most once per run and only after approval. A failed or timed-out write returns `incident_outcome_unknown`; an operator would reconcile that result before issuing a new request.

The Postman collection exercises an investigation and the full approval flow. The automated suite covers successful tool calls, persistent history, transient read errors, invalid tool output, malformed model actions, denied and concurrent approvals, an ambiguous write timeout, and step and time limits.

## Limitations and future improvements

The mock incident tool issues a synthetic receipt. The local API trusts callers on loopback. A deployment would add authenticated run ownership, reviewer permissions, approval expiration, and audit retention. Tool data is treated as untrusted in the model prompt. The allowlist and approval gate enforce side-effect controls in code.

Thread timeouts bound caller waits. Underlying operations can continue until they return, and a process crash can leave a run marked `running`. A production incident integration would use provider deadlines, an outbox or durable job queue, provider idempotency keys and reconciliation. Larger deployments would add per-user quotas, tracing and metrics, history retention, and a relational event table for querying audit events independently of snapshots.
