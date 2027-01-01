"""Six deterministic, read-only tool adapters and their example inputs."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    example_key: str
    example_result: dict[str, str]

    def call(self, key: str) -> dict[str, str]:
        if key == self.example_key:
            return {"key": key, **self.example_result}
        return {"key": key, "status": "missing"}

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
                "additionalProperties": False,
            },
        }


TOOLS = {
    tool.name: tool
    for tool in (
        Tool("github_issue", "Read a fixture GitHub issue", "ENG-42", {"status": "open", "title": "Validate order quantity"}),
        Tool("jira_ticket", "Read a fixture Jira ticket", "PAY-17", {"status": "in progress", "summary": "Reconcile settlements"}),
        Tool("postgres_trade", "Read a fixture PostgreSQL trade", "TR-102", {"status": "matched", "symbol": "ACME"}),
        Tool("docs_page", "Read a fixture engineering page", "testing", {"status": "published", "title": "Acceptance checks"}),
        Tool("ci_job", "Read a fixture CI job result", "build-083", {"status": "passed", "branch": "main"}),
        Tool("incident_record", "Read a fixture incident record", "INC-003", {"status": "resolved", "service": "reconciliation"}),
    )
}
