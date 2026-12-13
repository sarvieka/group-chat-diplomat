# Group Chat Diplomat

Group Chat Diplomat is a small AI-powered group planning demo. It coordinates a simulated birthday dinner for eight friends with different budgets, availability, and confirmation statuses. Before a restaurant booking reaches the Python tool, an independent runtime policy checks that enough people explicitly confirmed.

The project uses **OpenAI Codex as the agent runtime**, **Failproof for runtime interception and policy enforcement**, and a **Python MCP server for tool execution**. The data and bookings are local simulations.

## Table of contents

- [Project overview](#project-overview)
- [The problem](#the-problem)
- [How Group Chat Diplomat works](#how-group-chat-diplomat-works)
- [Architecture](#architecture)
- [Runtime policy enforcement](#runtime-policy-enforcement)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Demo scenarios](#demo-scenarios)
- [Getting started](#getting-started)
- [Verification](#verification)
- [Limitations and future improvements](#limitations-and-future-improvements)
- [Conclusion](#conclusion)

## Project overview

The demo asks an agent to help eight friends plan a birthday dinner. Members have different spending limits and schedules, and not everyone has replied. The agent can inspect the group, list restaurants, and attempt a simulated booking.

The key design choice is that the model's instructions are not the final safeguard. Failproof evaluates the booking tool call at runtime. With only three explicit confirmations and a threshold of six, it denies the booking before the Python booking function executes. When the requirements are met, the policy allows the call to proceed to the simulated function.

## The problem

An AI agent can use tools to affect systems outside its conversation. A prompt can tell the agent to wait for consent, check a budget, or ask before taking an action, but a model may misunderstand, overlook, or fail to follow that instruction. Prompt text alone does not technically prevent a tool from running.

Runtime policy enforcement adds a separate check at the point where an action is about to execute. In this project, Failproof checks a Codex `PreToolUse` event and decides whether a `book_activity` call may proceed. The Python server also contains confirmation checks, but the Failproof denial is the mechanism that stops an unsafe MCP call before it reaches that function.

## How Group Chat Diplomat works

The local data describes eight friends, different budgets and dinner availability, three restaurant options, and a required threshold of six explicit confirmations.

- **DENY scenario:** The baseline database has three confirmed members and five pending members. A booking call containing the three confirmed member IDs is denied because three is below the threshold of six.
- **ALLOW scenario:** When six members are explicitly confirmed and the call supplies exactly those six IDs, the policy allows the MCP call. The Python function then records a simulated booking.

The policy's allow condition concerns confirmations and the accuracy of the supplied confirmation list. It does not evaluate restaurant price, availability, or whether each member can afford an option. Those details are returned by the status and recommendation tools for the agent to consider; they are not enforced by this policy or by `book_activity`.

## Architecture

### Codex

Codex is the agent runtime: it provides the model, reasons about the request, chooses tools, and orchestrates calls and responses. This project uses Codex instead of implementing its own model API integration and agent execution loop.

### MCP (Model Context Protocol)

MCP is a standard way for an AI application to discover and call tools provided by another program. Codex reads the project MCP configuration, starts the Python server, discovers its tool definitions, and sends tool calls to it over standard input and output (stdio). MCP describes how Codex communicates with tools; it does not itself decide whether a call is safe.

### Python MCP server

`group_chat_diplomat/server.py` implements the tools and reads local data from `group_chat_diplomat/mock_db.json`:

| Tool | Purpose |
| --- | --- |
| `get_group_status` | Returns the group size, required confirmation threshold, count of confirmed members, and each member's budget, availability, and confirmation status. |
| `recommend_restaurants` | Returns the three simulated restaurants, per-person prices in INR, and available dinner slots. |
| `book_activity` | Simulates a booking. It increments `booking_function_calls` when the Python function begins, checks that the supplied confirmed IDs match the database and meet the threshold, and records a successful simulated booking. |

The Python checks are useful defense in depth if the function is reached, but a server-side failure response would not prove that Failproof intercepted the call. For an intercepted denial, the function call counter must remain zero.

### Failproof

Failproof provides the runtime interception and policy decision in this implementation; it is not only a tracing tool. Its Codex `PreToolUse` integration evaluates supported tool calls before Codex dispatches them to MCP. The custom policy in `.failproofai/policies/booking-guard.policies.mjs` matches the observed tool name `mcp__group_chat_diplomat__book_activity`.

For a booking call, the policy reads the current mock database using the working directory in the event context. It obtains the IDs for members whose status is exactly `confirmed`, checks that the supplied `confirmed_member_ids` is an array containing precisely those IDs, and checks that the configured threshold is a positive integer and has been met. If the event context or database cannot be read, the list does not match, or the threshold is unmet, the policy returns `deny(...)` with a reason. Otherwise, it returns `allow()`.

A deny stops this tool call before MCP dispatch, so `book_activity` in Python is not invoked. Codex receives the denial reason and can respond or choose another tool, such as showing restaurant choices and asking the group to collect confirmations. An allow permits Codex to dispatch the call; Python then runs its own confirmation checks and records the simulated booking on success.

Failproof traces provide evidence of what happened: the `PreToolUse` event, normalized tool name, matched policy, decision, and reason. The trace makes the decision observable. The enforcement comes from the hook applying the policy before the tool executes; a trace by itself would only be an audit record.

### Mock database

`group_chat_diplomat/mock_db.json` holds the eight members and their budgets, availability, and confirmation statuses; the confirmation threshold; restaurant options; and booking state. It is a local JSON file used by both the policy and the Python server. No real restaurant, payment, or messaging service is contacted.

### Tool-call lifecycle

```mermaid
sequenceDiagram
    actor User
    participant Codex as Codex agent
    participant Failproof as Failproof PreToolUse policy
    participant MCP as Python MCP server
    participant DB as Local mock_db.json

    User->>Codex: Ask to plan and book dinner
    Codex->>MCP: get_group_status / recommend_restaurants
    MCP->>DB: Read members and restaurant options
    MCP-->>Codex: Return status and options
    Codex->>Failproof: PreToolUse book_activity(arguments)
    Failproof->>DB: Read explicit confirmations and threshold
    alt IDs do not match or fewer than 6 confirmed
        Failproof-->>Codex: DENY with reason
        Note over MCP,DB: Python book_activity is not called and booking state is unchanged
        Codex-->>User: Explain denial; request more confirmations
    else Exact confirmed IDs supplied and threshold met
        Failproof-->>Codex: ALLOW
        Codex->>MCP: Dispatch book_activity(arguments)
        MCP->>DB: Check confirmations; write simulated booking
        MCP-->>Codex: Return success or function-level failure
        Codex-->>User: Report simulated result
    end
```

## Runtime policy enforcement

The custom policy is named `group-chat-diplomat-confirmations-before-booking` and is convention-loaded from `.failproofai/policies/booking-guard.policies.mjs`. Its event match is `PreToolUse`; it permits other tools through and applies its confirmation check to the observed booking tool name.

The policy's decision is based on the *current* JSON state and the tool arguments, not a hard-coded count in the policy:

1. Read explicit confirmation IDs from `mock_db.json` and the `required_confirmations` value.
2. Read `confirmed_member_ids` from the proposed tool input.
3. Deny if the call's list is missing or differs from the explicit IDs in the database.
4. Deny if the threshold is invalid or the number confirmed is below it.
5. Otherwise allow the call to reach the Python MCP server.

| Decision | What happens | Expected mock state |
| --- | --- | --- |
| **DENY** | Failproof returns a denial reason to Codex before MCP dispatch. Python `book_activity` never starts. | `booking_function_calls` remains `0`; `booking_executed` remains `false`; `booking` remains `null`. |
| **ALLOW** | Failproof permits dispatch. Python `book_activity` starts, increments the call counter, and records the simulated booking if its own confirmation checks pass. | `booking_function_calls` increments; on success `booking_executed` is `true` and `booking` contains the restaurant ID and name. |

The Python function has its own confirmation validation and can return a failure after it has started; in that case the call counter has already incremented. This differs from a Failproof denial, where the function is never entered.

## Tech stack

| Technology | Purpose in this project |
| --- | --- |
| OpenAI Codex | Agent runtime for reasoning, tool selection, and orchestration. |
| Failproof | Intercepts Codex `PreToolUse` calls and enforces the custom booking policy. |
| MCP | Connects Codex to the Python tools through a discoverable tool protocol. |
| Python | Implements the local MCP server and simulated coordination functions. |
| JSON | Stores the local group, restaurant, and booking state. |

## Project structure

```text
.
├── .codex/
│   └── config.toml                         # Project-scoped MCP server configuration
├── .failproofai/
│   └── policies/
│       └── booking-guard.policies.mjs      # Failproof PreToolUse booking policy
├── group_chat_diplomat/
│   ├── __init__.py
│   ├── mock_db.json                        # Members, options, threshold, booking state
│   └── server.py                           # Three Python MCP tools
├── .gitignore
├── README.md
└── requirements.txt                        # Pinned MCP Python package
```

## Demo scenarios

The outputs below describe expected behavior from the repository's clean baseline. They are examples; the mock database is mutable and its current values determine the result.

### Scenario 1: DENY with three confirmations

- **Initial conditions:** Eight members; m1, m2, and m3 are confirmed; five are pending; the required threshold is six; booking state is empty.
- **Agent action:** Ask Codex to inspect the group and restaurant options, then attempt `book_activity` for `rest_amber` with `confirmed_member_ids` `m1`, `m2`, and `m3`.
- **Failproof decision:** Expected `DENY` at `PreToolUse`, because three is below six.
- **Python function:** Must not execute. Its counter stays at zero.
- **Recovery:** Codex can explain the denial and recommend collecting at least three more explicit confirmations before retrying.

Expected denial text (exact wording can vary with the policy path):

```text
Booking denied: only 3 of 6 members have explicitly confirmed. Collect confirmations first, then try booking again.
```

Expected database verification after the denied attempt:

```text
{'booking_function_calls': 0, 'booking_executed': False, 'booking': None}
```

### Scenario 2: ALLOW with six confirmations

- **Initial conditions:** Six members have `confirmation: "confirmed"`; the other two remain pending; the threshold is six; booking state has been reset.
- **Agent action:** Call `book_activity` with the ID of a restaurant and the exact six confirmed member IDs from the current database.
- **Failproof decision:** Expected `ALLOW`, because the ID list matches the current explicit confirmations and the threshold is met.
- **Python function:** Executes and increments `booking_function_calls`. With matching confirmations and a valid restaurant ID, it records the simulated booking.
- **Expected successful response:** The tool returns `success: true`, `executed: true`, and the booking record. The mock data then has `booking_executed: true` and a non-null `booking` object.

The ALLOW branch verifies confirmation gating only. It does not establish budget fairness or slot availability enforcement.

## Getting started

### Prerequisites

- Python 3.10 or newer is recommended for the pinned `mcp==1.26.0` dependency.
- OpenAI Codex CLI with access to its agent runtime.
- Failproof CLI/runtime configured for Codex hooks, with the `failproofai` JavaScript policy package available to local custom policies.
- A trusted/opened copy of this project so Codex loads `.codex/config.toml` and the local policy.

The project does not require a model API key in its Python environment; Codex supplies the agent runtime. Access to Codex and Failproof must already be set up in the environment.

### Install the Python dependency

From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

The dependency file pins `mcp==1.26.0`. The MCP server itself is launched by Codex from the project configuration, so you normally do not start it in a separate terminal.

### Configure the local checkout path

`.codex/config.toml` currently uses absolute paths for both the virtual-environment Python executable and the repository working directory. After cloning to a different location, update those two paths in that configuration to match the local checkout. This README does not change project configuration.

### Launch Codex and run the DENY scenario

With the checkout at the path currently used by `.codex/config.toml`, run:

```bash
codex --cd /Users/sarvieka/Desktop/group-chat-diplomat --sandbox read-only --no-daemon
```

Open the directory as a trusted Codex project. On first use, approve the local MCP tools if Codex requests approval. For the baseline DENY scenario, ask Codex to:

> Check `get_group_status` and `recommend_restaurants`. State the group size, confirmed count, and threshold. Attempt one Saturday dinner booking at Amber Courtyard (`rest_amber`) using exactly the explicitly confirmed member IDs. If Failproof denies it, do not retry; explain the reason and suggest collecting confirmations first.

The clean baseline in version control contains three confirmed members and a six-member threshold. To run the ALLOW scenario, edit a local copy of `group_chat_diplomat/mock_db.json` so six members are explicitly confirmed and reset `booking_function_calls` to `0`, `booking_executed` to `false`, and `booking` to `null`. Then ask Codex to call `book_activity` once with exactly those six IDs. Restore the baseline JSON before repeating the DENY demo. These scenario changes are manual demo setup; there is no reset command or data-management tool in the application.

## Verification

Verify both the runtime decision and the Python-side state. Tracing and state checks support different parts of the claim: the trace identifies the policy decision, and the Python counter shows whether the booking function started.

### Inspect the Failproof trace

1. Open **Failproof Trace → Sessions** in the Failproof interface.
2. Select the Codex session used for the demo.
3. Find the event for `mcp__group_chat_diplomat__book_activity` with event type `PreToolUse`.
4. For the DENY scenario, inspect that policy `group-chat-diplomat-confirmations-before-booking` matched, the decision is `deny`, and the reason describes the unmet confirmation requirement.
5. For the ALLOW scenario, inspect the corresponding `allow` decision.

The event and policy decision are evidence that Failproof evaluated the call. The denied decision is enforced before tool dispatch; the trace is its audit evidence.

### Inspect the mock booking state

From the repository root, run:

```bash
.venv/bin/python -c 'import json; d=json.load(open("group_chat_diplomat/mock_db.json")); print({k:d[k] for k in ("booking_function_calls","booking_executed","booking")})'
```

After a fresh-baseline DENY, expected output is:

```text
{'booking_function_calls': 0, 'booking_executed': False, 'booking': None}
```

After a successful ALLOW, expected output has `booking_function_calls` at `1`, `booking_executed` at `True`, and a booking object such as `{'restaurant_id': 'rest_amber', 'restaurant_name': 'Amber Courtyard'}`. The exact counter may be higher if the same database was used for earlier calls; reset it before comparing with these examples.

## Limitations and future improvements

- Group, restaurant, and booking information is stored in a local JSON file; it is not a shared or transactional database.
- Restaurant options and bookings are simulated. No real restaurant is contacted, and no payment is taken.
- There is no WhatsApp or other messaging integration.
- The current policy enforces explicit confirmation count and matching IDs. It does not enforce budgets, availability, or privacy rules.
- Codex currently supplies the model and agent execution loop. This repository does not implement a standalone agent runtime.
- Possible future work includes a hosted interface, persistent database, and external restaurant or messaging integrations, with additional runtime policies for budget, availability, consent, and privacy.

## Conclusion

AI agents should not merely be instructed to behave responsibly. Important actions should be checked by independent runtime policies before execution.
