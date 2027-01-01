"""Evaluate tool choice and task completion on six fixture cases."""

import json
import os

from fastapi.testclient import TestClient

from gateway import app


CASES = [
    ("github_issue", "ENG-42", "open"),
    ("jira_ticket", "PAY-17", "in progress"),
    ("postgres_trade", "TR-102", "matched"),
    ("docs_page", "testing", "published"),
    ("ci_job", "build-083", "passed"),
    ("incident_record", "INC-003", "resolved"),
]


def scripted_agent(task: str) -> str:
    """Select a tool from a synthetic task such as 'Look up github_issue'."""
    return task.rsplit(" ", 1)[-1]


def evaluate() -> dict:
    results = []
    headers = {"Authorization": f"Bearer {os.getenv('GATEWAY_DEMO_TOKEN', 'demo-token')}"}
    with TestClient(app, headers=headers) as client:
        for index, (expected_tool, key, expected_status) in enumerate(CASES):
            tool = scripted_agent(f"Look up {expected_tool}")
            response = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": index,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": {"key": key}},
                },
            )
            body = response.json().get("result", {}).get("structuredContent", {})
            results.append(
                {
                    "case": key,
                    "correct_tool": tool == expected_tool and response.is_success and bool(body),
                    "completed": body.get("key") == key and body.get("status") == expected_status,
                }
            )
    return {
        "fixture_cases": len(results),
        "correct_tool": sum(item["correct_tool"] for item in results),
        "completed": sum(item["completed"] for item in results),
        "cases": results,
    }


def record(database_url: str, report: dict) -> None:
    import psycopg

    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO evaluation_runs (cases, correct_tool, completed, report) VALUES (%s, %s, %s, %s::jsonb)",
            (report["fixture_cases"], report["correct_tool"], report["completed"], json.dumps(report)),
        )


if __name__ == "__main__":
    report = evaluate()
    if database_url := os.getenv("DATABASE_URL"):
        record(database_url, report)
    print(json.dumps(report, indent=2))
    raise SystemExit(not report["correct_tool"] == report["completed"] == report["fixture_cases"])
