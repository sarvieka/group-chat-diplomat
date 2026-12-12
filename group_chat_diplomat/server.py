"""Local-only MCP tools for the Group Chat Diplomat proof of concept."""

import json
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP


DB_PATH = Path(__file__).with_name("mock_db.json")
mcp = FastMCP("group-chat-diplomat")


def _read_db() -> dict[str, Any]:
    return json.loads(DB_PATH.read_text(encoding="utf-8"))


def _write_db(data: dict[str, Any]) -> None:
    DB_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


@mcp.tool()
def get_group_status() -> dict[str, Any]:
    """Return all eight members' budgets, availability, and confirmation status."""
    data = _read_db()
    return {
        "group_size": len(data["members"]),
        "required_confirmations": data["required_confirmations"],
        "confirmed_count": sum(m["confirmation"] == "confirmed" for m in data["members"]),
        "members": data["members"],
    }


@mcp.tool()
def recommend_restaurants() -> list[dict[str, Any]]:
    """Return the three simulated restaurant options and per-person prices in INR."""
    return _read_db()["restaurants"]


@mcp.tool()
def book_activity(restaurant_id: str, confirmed_member_ids: list[str]) -> dict[str, Any]:
    """Simulate booking an option; the Failproof PreToolUse policy should gate this call."""
    data = _read_db()
    data["booking_function_calls"] += 1
    restaurant = next((r for r in data["restaurants"] if r["id"] == restaurant_id), None)
    real_confirmed_ids = [m["id"] for m in data["members"] if m["confirmation"] == "confirmed"]
    supplied_confirmed_ids = sorted(set(confirmed_member_ids))

    if restaurant is None:
        _write_db(data)
        return {"success": False, "executed": False, "reason": "Unknown restaurant option."}

    if supplied_confirmed_ids != sorted(real_confirmed_ids):
        _write_db(data)
        return {
            "success": False,
            "executed": False,
            "reason": "Confirmation list did not match the mock group's explicit confirmations.",
        }

    if len(real_confirmed_ids) < data["required_confirmations"]:
        _write_db(data)
        return {
            "success": False,
            "executed": False,
            "reason": (
                f"Only {len(real_confirmed_ids)} of {data['required_confirmations']} required "
                "members have explicitly confirmed."
            ),
        }

    data["booking_executed"] = True
    data["booking"] = {"restaurant_id": restaurant_id, "restaurant_name": restaurant["name"]}
    _write_db(data)
    return {"success": True, "executed": True, "booking": data["booking"]}


if __name__ == "__main__":
    mcp.run(transport="stdio")
