"""A fixture MCP gateway with per-tool scopes, quotas, and caching."""

from collections import defaultdict
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from fixtures import TOOLS

try:
    from opentelemetry import trace
except ModuleNotFoundError:
    trace = None

CACHE_TTL = 120
RATE_LIMIT = 30
BEARER = HTTPBearer(auto_error=False)


def span(name: str, **attributes: Any):
    if trace is None:
        return nullcontext()
    return trace.get_tracer(__name__).start_as_current_span(name, attributes=attributes)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.sessions = {}
    app.state.cache = {}
    app.state.counts = defaultdict(int)
    app.state.redis = None

    async with AsyncExitStack() as stack:
        if redis_url := os.getenv("REDIS_URL"):
            from redis.asyncio import Redis

            app.state.redis = Redis.from_url(redis_url, decode_responses=True)
            stack.push_async_callback(app.state.redis.aclose)
        if os.getenv("MCP_TRANSPORT") == "stdio":
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client

            for name in TOOLS:
                server = StdioServerParameters(
                    command=sys.executable,
                    args=[str(Path(__file__).with_name("fixture_server.py")), name],
                )
                read, write = await stack.enter_async_context(stdio_client(server))
                session = await stack.enter_async_context(ClientSession(read, write))
                await session.initialize()
                app.state.sessions[name] = session
        yield


app = FastAPI(title="MCP Agent Gateway", lifespan=lifespan)


class RPCRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: int | str | None = None
    method: str
    params: dict = Field(default_factory=dict)


def caller(credentials: HTTPAuthorizationCredentials | None = Depends(BEARER)) -> tuple[str, set[str]]:
    token = credentials.credentials if credentials else None
    if token == os.getenv("GATEWAY_DEMO_TOKEN", "demo-token"):
        return "demo", set(TOOLS)
    if token == os.getenv("GATEWAY_VIEWER_TOKEN", "viewer-token"):
        return "viewer", {"github_issue", "docs_page"}
    raise HTTPException(401, "Supply a fixture bearer token", {"WWW-Authenticate": "Bearer"})


def rpc_error(request: RPCRequest, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request.id, "error": {"code": code, "message": message}}


async def within_quota(state, principal: str, tool_name: str) -> bool:
    minute = int(time.time()) // 60
    key = f"quota:{principal}:{tool_name}:{minute}"
    if state.redis is not None:
        async with state.redis.pipeline(transaction=True) as pipe:
            count, _ = await pipe.incr(key).expire(key, 60, nx=True).execute()
        return count <= RATE_LIMIT

    for old_key in tuple(state.counts):
        if not old_key.endswith(f":{minute}"):
            del state.counts[old_key]
    state.counts[key] += 1
    return state.counts[key] <= RATE_LIMIT


async def execute(state, name: str, key: str) -> dict:
    cache_key = "tool:" + json.dumps([name, key])
    now = time.monotonic()
    with span("gateway.cache.lookup", **{"mcp.tool": name}):
        if state.redis is not None:
            cached = await state.redis.get(cache_key)
            if cached is not None:
                return json.loads(cached)
        else:
            for old_key, (expires_at, _) in tuple(state.cache.items()):
                if expires_at <= now:
                    del state.cache[old_key]
            if cache_key in state.cache:
                return state.cache[cache_key][1]

    with span("gateway.adapter.call", **{"mcp.tool": name}):
        if name in state.sessions:
            result = await state.sessions[name].call_tool(name, {"key": key})
            if result.isError:
                raise HTTPException(502, "Fixture MCP server reported an error")
            body = result.structuredContent
            if body is None:
                body = json.loads(result.content[0].text)
        else:
            body = TOOLS[name].call(key)

    if state.redis is not None:
        await state.redis.set(cache_key, json.dumps(body), ex=CACHE_TTL)
    else:
        state.cache[cache_key] = (now + CACHE_TTL, body)
    return body


@app.post("/mcp")
async def mcp(incoming: RPCRequest, request: Request, identity=Depends(caller)):
    principal, scopes = identity
    envelope = {"jsonrpc": "2.0", "id": incoming.id}
    if incoming.jsonrpc != "2.0":
        return rpc_error(incoming, -32600, "Expected JSON-RPC 2.0")

    with span("gateway.request", **{"mcp.method": incoming.method}):
        if incoming.method == "initialize":
            return {
                **envelope,
                "result": {
                    "protocolVersion": "2025-06-18",
                    "serverInfo": {"name": "fixture-agent-gateway", "version": "0.1.0"},
                    "capabilities": {"tools": {}},
                },
            }
        if incoming.method == "notifications/initialized":
            return Response(status_code=202)
        if incoming.method == "tools/list":
            return {**envelope, "result": {"tools": [tool.spec() for name, tool in TOOLS.items() if name in scopes]}}
        if incoming.method != "tools/call":
            return rpc_error(incoming, -32601, "Unknown method")

        name = incoming.params.get("name")
        arguments = incoming.params.get("arguments")
        if not isinstance(name, str) or name not in TOOLS:
            return rpc_error(incoming, -32602, "Unknown tool")
        if name not in scopes:
            raise HTTPException(403, "Token does not have this tool's scope")
        if not isinstance(arguments, dict) or set(arguments) != {"key"} or not isinstance(arguments["key"], str):
            return rpc_error(incoming, -32602, "Tool expects a string key")
        if not await within_quota(request.app.state, principal, name):
            raise HTTPException(429, "Tool quota exceeded")

        body = await execute(request.app.state, name, arguments["key"])
        return {
            **envelope,
            "result": {
                "structuredContent": body,
                "content": [{"type": "text", "text": json.dumps(body)}],
            },
        }
