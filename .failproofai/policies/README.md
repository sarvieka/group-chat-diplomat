# Booking policy

`booking-guard.policies.mjs` uses the observed Codex MCP tool name
`mcp__group_chat_diplomat__book_activity`, the observed `PreToolUse` event, and
the MCP schema `restaurant_id: string` plus `confirmed_member_ids: string[]`.
The status call's Failproof activity record showed the Codex MCP name prefix;
Codex's live MCP tool catalog exposed the exact booking tool name and schema.

The policy reads the local mock database from the session's working directory,
checks the agent-supplied confirmation IDs against the current explicit mock
confirmations, and denies when the required threshold is not met. Missing state
fails closed. The policy is local and auto-loaded by Failproof from this folder;
it still must be observed blocking a live call before enforcement is claimed.
