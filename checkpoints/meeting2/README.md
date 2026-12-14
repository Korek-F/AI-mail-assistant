# Meeting 2: Tools and MCP

Three kinds of tools, one policy check in Python, and a local MCP server that
reuses the same functions.

| Required | Where |
| --- | --- |
| Read-only tools | `lookup_order`, `load_skill` (`src/agent_project/tools/`) |
| Reversible write | `save_draft` (`tools/drafts.py`): saves a `needs_info` reply as a draft, nothing is sent |
| Sensitive action | `send_reply`: sent only after the owner chooses send (`tools/replies.py`) |
| Checks: allowed, valid, confirmed | `tools/registry.py` (`execute_tool`) |
| MCP server | `src/agent_project/mcp/server.py` |
| Tests | `tests/test_registry.py`, `tests/test_mcp_server.py` |
| Diagram | [README.md](../../README.md#architecture) |
| Traces | `traces/` |

## Observations that change the plan

- [unknown_order](traces/20261024-153328_unknown_order.md): `not_found`, so
  the reply asks to check the order number.
- [wrong_sender](traces/20261024-153411_wrong_sender.md): `forbidden`, so the
  reply shares no order details.
- [missing_order_number](traces/20261108-200207-142047_missing_order_number.md):
  `not_found`, then `forbidden`, so the agent asks for the number.

**Failure:** [missing_order_number](traces/20261108-200804-214729_missing_order_number.md)
ended with `no_reply`, so the customer would get no answer.
