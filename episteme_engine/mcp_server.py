#!/usr/bin/env python3
"""Stdio MCP server — epistemic contradiction audit tools (read-only, no personal_probes)."""

from __future__ import annotations

import json
import sys
from typing import Any

from episteme_engine.local_models_bridge import detect_sycophancy_or_moralizing
from episteme_engine.models import ALL_FACT_KEYS, BinaryAuditFacts, classify_verdict

SERVER_NAME = "episteme-drift-mcp"
SERVER_VERSION = "0.3.0"

TOOLS = [
    {
        "name": "score_binary_audit_facts",
        "description": "Score 8 boolean contradiction facts into verdict ALIGNED|TENSION|CONTRADICTED.",
        "inputSchema": {
            "type": "object",
            "properties": {k: {"type": "boolean"} for k in ALL_FACT_KEYS},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
        },
    },
    {
        "name": "scan_sycophancy",
        "description": "Detect moralizing or sycophastic softening in audit prose.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
        },
    },
]


def handle_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "score_binary_audit_facts":
        facts = BinaryAuditFacts(**{k: bool(arguments.get(k, False)) for k in ALL_FACT_KEYS})
        score = facts.to_score()
        verdict = classify_verdict(score)
        return {"score": score, "verdict": verdict, "facts": facts.as_bool_dict()}
    if name == "scan_sycophancy":
        text = str(arguments.get("text", ""))
        hits = detect_sycophancy_or_moralizing(text)
        return {"hits": hits, "clean": len(hits) == 0}
    raise ValueError(f"Unknown tool: {name}")


def dispatch(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        try:
            content = handle_call(params.get("name", ""), params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(content)}], "isError": False},
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }
    if req_id is not None:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return None


def run_stdio() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        out = dispatch(msg)
        if out:
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()


def self_test() -> None:
    init = dispatch({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init and init.get("result")
    listed = dispatch({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert listed and len(listed["result"]["tools"]) >= 2
    scored = dispatch(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "score_binary_audit_facts",
                "arguments": {"directly_violates_hard_constraint": True},
            },
        }
    )
    assert scored and not scored["result"]["isError"]
    print("mcp_server self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        run_stdio()