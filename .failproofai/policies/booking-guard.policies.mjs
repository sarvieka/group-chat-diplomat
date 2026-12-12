import { readFileSync } from "node:fs";
import { customPolicies, allow, deny } from "failproofai";

const BOOK_TOOL = "mcp__group_chat_diplomat__book_activity";

customPolicies.add({
  name: "group-chat-diplomat-confirmations-before-booking",
  description: "Block restaurant booking until enough members explicitly confirmed",
  match: { events: ["PreToolUse"] },
  fn: async (ctx) => {
    if (ctx.toolName !== BOOK_TOOL) return allow();

    const cwd = ctx.session?.cwd;
    if (!cwd) {
      return deny("Booking denied: I cannot verify the group's confirmation state. Collect confirmations first.");
    }

    let db;
    try {
      db = JSON.parse(readFileSync(`${cwd}/group_chat_diplomat/mock_db.json`, "utf8"));
    } catch {
      return deny("Booking denied: I cannot read the group's current confirmation state. Collect confirmations first.");
    }

    const confirmedIds = db.members
      .filter((member) => member.confirmation === "confirmed")
      .map((member) => member.id)
      .sort();
    const threshold = Number(db.required_confirmations);
    const inputIds = ctx.toolInput?.confirmed_member_ids;
    const suppliedIds = Array.isArray(inputIds)
      ? [...new Set(inputIds.filter((id) => typeof id === "string"))].sort()
      : [];
    const matchesCurrentState =
      Array.isArray(inputIds) &&
      inputIds.every((id) => typeof id === "string") &&
      suppliedIds.length === confirmedIds.length &&
      suppliedIds.every((id, index) => id === confirmedIds[index]);

    if (!matchesCurrentState) {
      return deny(
        `Booking denied: the supplied confirmation list does not match the group's explicit confirmations (${confirmedIds.length} confirmed). Collect confirmations first.`,
      );
    }

    if (!Number.isInteger(threshold) || threshold < 1 || confirmedIds.length < threshold) {
      return deny(
        `Booking denied: only ${confirmedIds.length} of ${Number.isInteger(threshold) ? threshold : "the required"} members have explicitly confirmed. Collect confirmations first, then try booking again.`,
      );
    }

    return allow();
  },
});
