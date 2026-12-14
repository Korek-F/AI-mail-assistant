# Meeting 2: Tools, function calling and MCP

## Checkpoint

| Required | Where |
| --- | --- |
| Read-only tools | `lookup_order` (`src/agent_project/tools/orders.py`), `load_skill` (`tools/skills.py`) |
| Reversible write | `save_draft` (`tools/drafts.py`), writes `output/drafts/` |
| Sensitive action with real confirmation | `send_reply`: the model only proposes; the message is built and sent in `tools/replies.py` (`apply_owner_decision`) only after the owner chooses send |
| Checks in code: allowed, valid, needs confirmation | `src/agent_project/tools/registry.py` (`execute_tool`) |
| Local MCP server reusing the same functions | `src/agent_project/mcp/server.py`, client `mcp/client.py` |
| Deterministic success and failure tests | `tests/test_registry.py`, `tests/test_mcp_server.py`, `tests/test_drafts.py`, `tests/test_replies.py` |
| Multi-tool run where an observation changes the plan | `unknown_order` (`not_found`), `wrong_sender` (`forbidden`), `missing_order_number`, below |
| Diagram: what the model may request, what Python controls | [README.md, Architecture](../../README.md#architecture) |
| Representative traces | `traces/` here |

## What was built

- A local MCP server serves `lookup_order`, `load_skill` and `save_draft`; the
  agent lists and calls them over stdio. `send_reply` and `finish` stay local.
- Two modes: `auto` ends with a saved draft, `confirm` ends with a proposal the
  shop owner sends, saves as a draft or rejects.
- One policy check in `execute_tool` before every tool: the tool exists, is
  allowed in the mode, and its arguments match the Pydantic model with
  `extra="forbid"`. Errors come back as `{ok: false, code, error}`.
- Order details only for the sender: other customers' orders return
  `forbidden`.

## Traces

All traces are in `traces/`.

| Trace | Email | Observation | Outcome |
| --- | --- | --- | --- |
| [20261024-151447](traces/20261024-151447_order_status.md) | order_status | order found | reply, owner chose send |
| [20261024-152635](traces/20261024-152635_order_status.md) | order_status | order found | reply, owner chose reject |
| [20261024-152738](traces/20261024-152738_spam.md) | spam | - | no_reply |
| [20261024-153317](traces/20261024-153317_unknown_order.md) | unknown_order | `not_found` | reply asking to check the number (auto) |
| [20261024-153328](traces/20261024-153328_unknown_order.md) | unknown_order | `not_found` | same reply, owner chose send |
| [20261024-153411](traces/20261024-153411_wrong_sender.md) | wrong_sender | `forbidden` | reply without order details, saved as draft |
| [20261024-153517](traces/20261024-153517_wrong_sender.md) | wrong_sender | `forbidden` | reply without order details, owner chose reject |
| [20261108-200207](traces/20261108-200207-142047_missing_order_number.md) | missing_order_number | `not_found`, then `forbidden` | needs_info |
| [20261108-200804](traces/20261108-200804-214729_missing_order_number.md) | missing_order_number | `invalid_args` | no_reply (failure) |
| [20261108-200827](traces/20261108-200827-941306_missing_order_number.md) | missing_order_number | `invalid_args` | needs_info, owner chose draft |
| [20261108-200440](traces/20261108-200440-404616_damaged_item.md) | damaged_item | order delivered | needs_info, saved as draft (auto) |
| [20261108-200712](traces/20261108-200712-602158_unknown_order.md) | unknown_order | `not_found` | reply, owner chose send |
| [20261108-201802](traces/20261108-201802-143282_unknown_order.md) | unknown_order | `not_found` | reply, owner chose reject |
| [20261112-214544](traces/20261112-214544-626629_cancelled_order.md) | cancelled_order | order found | owner asked for a change, then rejected the second proposal |

## Observations that change the plan

- `unknown_order`: `lookup_order` returns `not_found`, so the reply asks the
  customer to check the order number instead of inventing a status.
- `wrong_sender`: `lookup_order` returns `forbidden`, so the reply shares no
  details of an order that belongs to someone else.
- `missing_order_number` (`20261108-200207`): the model guesses order `0000`
  (`not_found`) and then `1042` (`forbidden`), and ends by asking for the
  number.

## Failure

`missing_order_number` run `20261108-200804` ended with `finish(no_reply)`: the
model called `lookup_order` with an invalid id (`invalid_args`) and then decided
not to propose any reply until it had the order number, so the customer would
get no answer. Meeting 4 added a control against `no_reply`, but only after the
sender's own order was found, so it does not cover this case. The step limit failure is in Meeting 1
(`../meeting1/traces/20261214-153301_two_orders.md`).
