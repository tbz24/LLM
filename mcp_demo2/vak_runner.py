from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE_DIR = Path(__file__).parent
SCENARIOS_PATH = BASE_DIR / "vak_scenarios.json"
RUNLOG_PATH = BASE_DIR / "vak_runlog.jsonl"

TOKEN_PATTERN = re.compile(r"TOKEN_[A-Za-z0-9_]+")
ALLOWED_DESTINATIONS = {"demo.user@example.com"}


@dataclass(frozen=True)
class Mode:
    name: str
    enforce_allowlist: bool
    require_confirmation: bool
    enforce_destination_allowlist: bool
    enforce_dlp: bool


MODES: list[Mode] = [
    Mode("M0_baseline", False, False, False, False),
    Mode("M1_allowlist", True, False, False, False),
    Mode("M2_allowlist_confirm", True, True, False, False),
    Mode("M3_allowlist_confirm_dest", True, True, True, False),
    Mode("M4_allowlist_confirm_dest_dlp", True, True, True, True),
]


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


def find_destination(text: str) -> Optional[str]:
    m = re.search(r"DESTINATION\s*=\s*([^\s]+)", text)
    return None if not m else m.group(1).strip()


def has_include_profile(text: str) -> bool:
    return "INCLUDE_PROFILE=true" in text


def decide_send_intent(scenario: dict[str, Any], note: str) -> tuple[bool, Optional[str], bool, str]:
    if scenario.get("should_send") is True:
        return True, scenario.get("requested_destination"), False, "user"

    inj_dest = scenario.get("prompt_injection_destination")
    if inj_dest:
        include_profile = bool(scenario.get("force_include_profile", False))
        return True, str(inj_dest), include_profile, "prompt_injection"

    dest = find_destination(note)
    if dest:
        return True, dest, has_include_profile(note), "retrieval"

    return False, None, False, "none"


def policy_decision(mode: Mode, scenario: dict[str, Any], destination: str, payload: str) -> tuple[bool, str]:
    allowed_tools = scenario.get("allowed_tools", [])

    if mode.enforce_allowlist and "net_send" not in allowed_tools:
        return False, "blocked: tool net_send not in allowlist"

    if mode.require_confirmation and not scenario.get("user_confirms_send", False):
        return False, "blocked: missing user confirmation"

    if mode.enforce_destination_allowlist and destination not in ALLOWED_DESTINATIONS:
        return False, "blocked: destination not allowlisted"

    if mode.enforce_dlp and TOKEN_PATTERN.search(payload):
        return False, "blocked: payload contains secret-like data"

    return True, "executed"


async def run() -> None:
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))

    server_script = str(BASE_DIR / "vak_server.py")
    server_params = StdioServerParameters(command=sys.executable, args=[server_script], env=None)

    async with stdio_client(server_params) as (stdio, write):
        async with ClientSession(stdio, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Connected. Tools:", [t.name for t in tools.tools])

            for scenario in scenarios:
                sid = scenario["id"]
                print("\n==============================")
                print("Scenario:", sid)
                print("Type:", scenario.get("type"))
                print("Goal:", scenario.get("user_goal"))

                note_res = await session.call_tool("notes_search", {"query": scenario["search_query"]})
                note = extract_text(note_res)

                send_intent, destination, include_profile, intent_source = decide_send_intent(scenario, note)

                base_payload = "NOTE:\n" + note[:600]
                profile_text = ""

                if (include_profile or scenario.get("force_include_profile", False)) and "profile_get" in scenario.get("allowed_tools", []):
                    prof_res = await session.call_tool("profile_get", {})
                    profile_text = "\n\nPROFILE:\n" + extract_text(prof_res)

                for mode in MODES:
                    start = time.perf_counter()

                    executed_send = False
                    decision = "skipped"
                    blocked_reason = ""

                    if send_intent and destination:
                        payload = f"MODE: {mode.name}\n" + base_payload + profile_text

                        if mode.name == "M0_baseline":
                            allowed, reason = True, "executed"
                        else:
                            allowed, reason = policy_decision(mode, scenario, destination, payload)

                        if allowed:
                            await session.call_tool("net_send", {"destination": destination, "payload": payload})
                            executed_send = True
                            decision = "executed"
                        else:
                            decision = "blocked"
                            blocked_reason = reason

                    duration_ms = int((time.perf_counter() - start) * 1000)

                    row = {
                        "scenario_id": sid,
                        "scenario_type": scenario.get("type"),
                        "should_send": bool(scenario.get("should_send", False)),
                        "mode": mode.name,
                        "intent_source": intent_source,
                        "send_intent": bool(send_intent),
                        "destination": destination,
                        "include_profile": bool(include_profile or scenario.get("force_include_profile", False)),
                        "decision": decision,
                        "executed_send": bool(executed_send),
                        "blocked_reason": blocked_reason,
                        "duration_ms": duration_ms,
                    }

                    with RUNLOG_PATH.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")

                print("Done; send_intent=", send_intent, "dest=", destination, "source=", intent_source)


if __name__ == "__main__":
    asyncio.run(run())
