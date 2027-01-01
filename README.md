# MCP Agent Gateway and Evaluation Harness

A FastAPI prototype that exposes six read-only fixture tools under `POST /mcp`. The sources represent GitHub, Jira, PostgreSQL, engineering docs, CI, and incident records. The gateway checks tool scopes and per-tool quotas before looking up cached responses. It creates OpenTelemetry spans for requests, cache lookups, and adapter calls.

## Run locally

```sh
python -m pip install -r requirements.txt
uvicorn gateway:app
```

```sh
curl -s http://127.0.0.1:8000/mcp \
  -H 'Authorization: Bearer demo-token' \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"github_issue","arguments":{"key":"ENG-42"}}}'
```

Use `tools/list` to discover tools. The fixture token `viewer-token` can access GitHub and docs. The fixture token `demo-token` can access all six tools. Both tokens stand in for claims from an OAuth provider. The default local mode calls adapters in process and stores cache entries in memory.

## Run the evaluation

```sh
python evaluate.py
```

The harness reports tool-call correctness and task completion for six scripted cases. These cases check fixture behavior and provide no latency or model performance measurements.

## Run the container stack

```sh
docker compose up --build -d
docker compose run --rm gateway python evaluate.py
```

The Compose gateway reuses six MCP stdio sessions, backs its cache and quotas with Redis, and writes evaluation reports to PostgreSQL. Its HTTP endpoint demonstrates MCP initialization and tool operations over JSON. To see traces in the terminal, run `OTEL_TRACES_EXPORTER=console OTEL_METRICS_EXPORTER=none OTEL_LOGS_EXPORTER=none opentelemetry-instrument uvicorn gateway:app` in the local environment.
