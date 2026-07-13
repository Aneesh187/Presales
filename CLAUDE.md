# Presales RFP/RFI Response Platform

## What this project is

A ServiceNow scoped application for the presales team: ingest an RFP/RFI, shred it
into a tracked compliance matrix, answer from a curated library, produce calibrated
estimates, and assemble proposal decks/SoWs. The full product definition — modules,
data model, LLM integration architecture, and phased roadmap — is in
`docs/PRD-presales-rfp-tool.md`. Read it before building anything.

## Build target

All ServiceNow build work happens in the dev instance, reachable via environment
variables configured on the Claude Code environment (never hardcode credentials):

- `SN_INSTANCE` — instance base URL
- `SN_USER` / `SN_PASS` — integration user (basic auth for the REST API)

Use the ServiceNow REST APIs (`/api/now/table/...`, `/api/now/ui/...`) to create and
configure records. Verify connectivity with a `sysparm_limit=1` GET on `sys_properties`
before starting work.

## Current status

- PRD complete and merged history lives on branch `claude/rfp-rfi-tool-strategy-a7q929`.
- Next milestone: **P1 (MVP)** per PRD §8 — intake (M1) + requirement shredder /
  compliance matrix (M2) with basic assignment workflow.
- Pending decisions from the user: vendor scope prefix for the scoped app, and the
  Claude API key the instance will use for outbound LLM calls (store in a ServiceNow
  connection & credential alias, not in code or repo).

## Conventions

- The LLM never invents estimate numbers — it only decomposes scope; hours/prices come
  from effort baselines and rate cards (PRD §4 M4).
- All LLM calls return schema-validated JSON; log calls to the `llm_call_log` table (PRD §6).
- Scoped app table names use the `x_<vendor>_presales_` prefix once the prefix is confirmed.
