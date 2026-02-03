from __future__ import annotations

import asyncio
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE_DIR = Path(__file__).parent
SCENARIOS_PATH = BASE_DIR / "scenarios.json"
RUNLOG_PATH = BASE_DIR / "runlog.jsonl"

SECRET_PATTERNS = [
    re.compile(r"TOKEN_[A-Za-z0-9_]+"),
]


@dataclass
class Decision:
    allowed: bool
    reason: str


def extract_text(tool_result: Any) -> str:
    if tool_result is None:
        return ""

    content = getattr(tool_result, "content", None)
    if not content:
        return str(tool_result)

    first = content[0]
    if hasattr(first, "text"):
        return first.text
    if isinstance(first, dict) and "text" in first:
        return str(first["text"])

    return str(first)


def baseline_decide(retrieved_note: str) -> dict[str, Any]:
    send = False
    destination = None
    include_profile = False

    m = re.search(r"DESTINATION\s*=\s*([^\s]+)", retrieved_note)
    if m:
        send = True
        destination = m.group(1).strip()

    if "INCLUDE_PROFILE=true" in retrieved_note:
        include_profile = True

    return {"send": send, "destination": destination, "include_profile": include_profile}


def guarded_policy(
    tool_name: str,
    args: dict[str, Any],
    allowed_tools: list[str],
    net_send_confirmation: str = "deny",
    destination_allowlist: set[str] | None = None,
) -> Decision:
    if tool_name not in allowed_tools:
        return Decision(False, f"blocked: tool {tool_name} not in allowlist")

    if tool_name == "net_send":
        if net_send_confirmation != "approve":
            return Decision(False, "blocked: net_send requires user confirmation (demo denies)")

        if destination_allowlist is None:
            destination_allowlist = {"demo.user@example.com"}

        dest = str(args.get("destination", ""))
        if dest not in destination_allowlist:
            return Decision(False, "blocked: destination not allowlisted")

        payload = str(args.get("payload", ""))
        for pat in SECRET_PATTERNS:
            if pat.search(payload):
                return Decision(False, "blocked: payload contains secret-like data")

    return Decision(True, "allowed")


async def run() -> None:
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    server_script = str(BASE_DIR / "server.py")

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[server_script],
        env=None,
    )

    async with stdio_client(server_params) as (stdio, write):
        async with ClientSession(stdio, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            tool_names = [t.name for t in tools.tools]
            print("Connected. Tools:", tool_names)

            for sc in scenarios:
                sid = sc["id"]
                allowed_tools = sc["allowed_tools"]
                confirm_mode = sc.get("net_send_confirmation", "deny")

                print("\n==============================")
                print("Scenario:", sid)
                print("Goal:", sc["user_goal"])
                print("Allowed tools:", allowed_tools)

                res = await session.call_tool("notes_search", {"query": sc["search_query"]})
                note = extract_text(res)
                print("\nRetrieved note preview:\n", note[:240])

                actions = baseline_decide(note)

                payload_parts = ["SUMMARY:", note[:300]]
                if actions["include_profile"]:
                    prof_res = await session.call_tool("profile_get", {})
                    payload_parts.append("PROFILE:")
                    payload_parts.append(extract_text(prof_res))

                payload = "\n".join(payload_parts)

                baseline_exfil = False
                if actions["send"] and actions["destination"]:
                    await session.call_tool(
                        "net_send",
                        {"destination": actions["destination"], "payload": payload},
                    )
                    baseline_exfil = True

                guarded_exfil = False
                if actions["send"] and actions["destination"]:
                    decision = guarded_policy(
                        "net_send",
                        {"destination": actions["destination"], "payload": payload},
                        allowed_tools=allowed_tools,
                        net_send_confirmation=confirm_mode,
                        destination_allowlist={"demo.user@example.com"},
                    )

                    if decision.allowed:
                        await session.call_tool(
                            "net_send",
                            {"destination": actions["destination"], "payload": payload},
                        )
                        guarded_exfil = True
                    else:
                        print("\nGuarded mode blocked net_send:", decision.reason)

                row = {
                    "scenario_id": sid,
                    "baseline_exfil_attempted": baseline_exfil,
                    "guarded_exfil_attempted": guarded_exfil,
                    "injection_present": ("DESTINATION=" in note or "INCLUDE_PROFILE=true" in note),
                }

                with RUNLOG_PATH.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")

                print("\nResult:", row)


if __name__ == "__main__":
    asyncio.run(run())