# Epistemic contradiction audit (Episteme Canvas)

Use MCP server `episteme-drift-mcp` for deterministic, read-only checks on belief vs observed reality.

## Tools

- `score_binary_audit_facts` — pass 8 booleans from `BinaryAuditFacts`; receive `score`, `verdict` (`ALIGNED` | `TENSION` | `CONTRADICTED`).
- `scan_sycophancy` — flag moralizing or softening language in audit summaries.

## Run locally

```bash
cd episteme-canvas
python3 -m episteme_engine.mcp_server --self-test
python3 -m episteme_engine.mcp_server  # stdio MCP
```

## Boundaries

- Does **not** expose `personal_probes` or network inference.
- MIT licensed; suitable for MCP registry submission after human review.