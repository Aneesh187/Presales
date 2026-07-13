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
- **P1 table structure is built on the dev instance**: scoped app `x_ustgl_presales`
  with the rfp / requirement / answer_draft / llm_call_log / outcome tables, choice
  lists, RFP/RQMT numbering, roles, navigation, and the basic assignment business
  rules. Built and repaired by `servicenow/build_p1.py` (idempotent — re-run to fix
  drift; `--smoke` runs an end-to-end test). Instance state, sys_ids, and REST API
  gotchas are documented in `servicenow/P1-BUILD-NOTES.md`.
- The vendor prefix question is resolved: the instance company code is `ustgl`, so
  the scope is `x_ustgl_presales` (derived from the instance, not a free choice).
- **Interim intake pipeline works today without an API key**: the LLM stage
  (metadata extraction + shredding) runs in a Claude Code session; the output JSON
  is validated and loaded by `servicenow/ingest_shredded_rfp.py` (creates RFP +
  requirements + llm_call_log audit row + source attachment). Worked sample:
  `servicenow/samples/`. The user builds with a Claude Pro subscription — do NOT
  attempt to wire subscription auth into the instance; instance-side autonomous
  LLM calls await an org API key.
- Remaining for P1: instance-side LLM pipeline (blocked on the Claude API key —
  store in a ServiceNow connection & credential alias, not in code or repo),
  record producer / inbound email intake, role ACLs (needs security_admin in
  the instance UI), coverage dashboard and matrix export.

## Conventions

- The LLM never invents estimate numbers — it only decomposes scope; hours/prices come
  from effort baselines and rate cards (PRD §4 M4).
- All LLM calls return schema-validated JSON; log calls to the `llm_call_log` table (PRD §6).
- Scoped app table names use the `x_ustgl_presales_` prefix.
- Instance-changing work goes through `servicenow/build_p1.py`-style idempotent
  scripts committed to the repo, so the instance can be rebuilt/audited from code.
