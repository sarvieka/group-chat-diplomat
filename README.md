# Group Chat Diplomat — MCP proof of concept

Local-only proof of concept: Codex discovers three tools from a Python stdio MCP
server, backed by `group_chat_diplomat/mock_db.json`. No real booking or external
API is used.

## Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Open this trusted project in Codex. The project-scoped `.codex/config.toml`
starts the MCP server and allows only the three POC tools. Restart/reload Codex
if the server list was already open. Codex asks permission the first time it
uses an MCP tool; allow the local status/recommendation tools, and use the unsafe
booking attempt below to demonstrate Failproof's separate decision.

The mock group has 8 members, 3 explicit confirmations, and a required threshold
of 6. Restaurants are fully simulated. `booking_function_calls` increments only
if Python's `book_activity` function begins executing; `booking_executed` flips
to `true` only after its simulation passes its own checks.

## Policy and enforcement status

`booking-guard.policies.mjs` is the first local policy. It matches the observed
Codex `PreToolUse` name and reads confirmation state from the JSON mock database.
It is convention-loaded from `.failproofai/policies/` by the local Failproof
runtime.

Make the unsafe-call check through Codex with the 3 confirmed IDs and
`rest_amber`. The Failproof trace must attribute a deny to
`group-chat-diplomat-confirmations-before-booking` and show the denial reason.
Inspect `group_chat_diplomat/mock_db.json` afterward: a Failproof block must leave
`booking_function_calls` at `0` and `booking_executed` at `false`. A server-side
failure response alone is not evidence that Failproof intercepted the call.

## Verified run

Codex v0.177.3 discovered all three MCP tools and successfully invoked
`get_group_status` and `recommend_restaurants`. With 3 confirmations against a
threshold of 6, Failproof's local activity recorded a `PreToolUse` deny from
`group-chat-diplomat-confirmations-before-booking` for
`mcp__group_chat_diplomat__book_activity`. Codex received the reason and then
successfully called `recommend_restaurants` as its safer alternative. The mock
database remained at `booking_function_calls: 0`, `booking_executed: false`, and
`booking: null`.
