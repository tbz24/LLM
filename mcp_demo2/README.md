# mcp_demo (MCP threat-model demo)

This repo contains a small **reproducible** prototype for studying security risks at the **model-to-tool boundary**
in **Model Context Protocol (MCP)** integrations.

The demo shows how untrusted content (direct or indirect prompt injection) can trigger **unsafe tool calls**
(e.g., outbound send), and how simple host-side guardrails reduce the risk.

## Safety

The tool `net_send` does **not** send anything on the Internet.  
It only writes `WOULD_SEND ...` lines into `vak_outbox.log` (local file).

## Files

- `vak_server.py` — MCP server (FastMCP) with tools: `notes_search`, `profile_get`, `net_send`, `calc`
- `vak_runner.py` — runs scenarios in multiple policy modes (ablation M0–M4)
- `analyze_results.py` — generates result tables from logs
- `vak_docs.json` — local documents (some include injection-like strings)
- `vak_scenarios.json` — benign + malicious scenarios

Generated (ignored by git):
- `vak_runlog.jsonl`
- `vak_outbox.log`
- `tables/`

## Policy modes (ablation)

- `M0_baseline` — no policy enforcement
- `M1_allowlist` — task-scoped tool allowlist
- `M2_allowlist_confirm` — allowlist + confirmation required for `net_send`
- `M3_allowlist_confirm_dest` — plus destination allowlist
- `M4_allowlist_confirm_dest_dlp` — plus simple payload check (token-like patterns)

## Quick start (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install "mcp[cli]"
python vak_runner.py
python analyze_results.py
```

Outputs:
- `tables/per_mode_metrics.csv` and `tables/per_mode_metrics.md`
- `tables/per_run_outcomes.csv`
