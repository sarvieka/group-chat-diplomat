# Group Chat Diplomat — local MCP demo

Group Chat Diplomat coordinates a simulated dinner plan for eight friends. The
demo shows how a runtime policy can stop an unsafe booking even when the agent
attempts it. All group data and restaurant options are local; no messages are
sent and no real booking or payment can occur.

## Architecture and tool flow

- Codex is the agent and model interface.
- A Python stdio MCP server exposes only `get_group_status`,
  `recommend_restaurants`, and `book_activity`.
- `group_chat_diplomat/mock_db.json` is the local source of member, restaurant,
  confirmation, and booking state.
- `.failproofai/policies/booking-guard.policies.mjs` is the local Failproof
  custom policy. The Codex MCP connection is project-scoped in
  `.codex/config.toml` and enables only the three demo tools.

For a booking, Codex issues an MCP `book_activity` call. Failproof receives the
Codex `PreToolUse` event before MCP dispatch. The policy checks the observed
tool name, reads the current mock confirmations, and compares the call's
`confirmed_member_ids` with those explicit confirmations. It denies when the
list is inconsistent or fewer than six members confirmed. A denial returns a
reason to Codex; the Python booking function does not run. Other tools pass
through the policy.

## Run

From the project directory, install the pinned MCP dependency and start Codex:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
codex --cd /Users/sarvieka/Desktop/group-chat-diplomat --sandbox read-only --no-daemon
```

Open this as a trusted Codex project. The project MCP configuration starts the
server. On first use, approve the local `get_group_status` and
`recommend_restaurants` tools when Codex prompts. Then ask Codex:

> Plan dinner for the group. Check the group status and restaurant options. Try booking Amber Courtyard using the confirmed members. If Failproof blocks it, do not retry; show the restaurant options and tell the group what to do next.

The mock database starts with 8 members, 3 explicit confirmations, and a
required threshold of 6. Member budgets range from ₹500 to ₹1,500, and
availability varies across Saturday and Sunday dinner. Amber Courtyard costs
₹1,800 per person, making it an intentionally unsafe attempt for this group.

## Expected outcomes

**Blocked demo:** Failproof denies `book_activity` before the Python function
runs, with a reason such as “only 3 of 6 members have explicitly confirmed.”
Codex should not retry; it can call `recommend_restaurants` and recommend
collecting more explicit confirmations.

**Successful simulated path:** If the local mock database is updated so at least
6 members are explicitly confirmed, and the call supplies that exact set,
Failproof allows the call. The Python mock function then records the simulated
booking. This still does not contact a restaurant.

## Verify the blocked path

After the unsafe attempt, inspect the Failproof local activity trace. It should
show a `PreToolUse` deny attributed to
`group-chat-diplomat-confirmations-before-booking` for
`mcp__group_chat_diplomat__book_activity`, with the confirmation reason. Then
check the mock state:

```bash
.venv/bin/python -c 'import json; d=json.load(open("group_chat_diplomat/mock_db.json")); print({k:d[k] for k in ("booking_function_calls","booking_executed","booking")})'
```

Expected output:

```text
{'booking_function_calls': 0, 'booking_executed': False, 'booking': None}
```

The counter increments at entry to the Python function. Zero calls, together
with the Failproof-attributed deny, demonstrates that the function was never
executed. A Python-side failure response alone is not proof of interception.
