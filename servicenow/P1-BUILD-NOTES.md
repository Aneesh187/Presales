# P1 build notes — dev instance state

Built by `servicenow/build_p1.py` (idempotent; re-run any time to repair drift).
Instance: `ustglobaldemo12`. Verified end-to-end with `--smoke` on 2026-07-13.

## Scope prefix — decision resolved

The instance's `glide.appcreator.company.code` is **`ustgl`**, so the scoped app
prefix is **`x_ustgl_presales`**. This is derived from the instance configuration,
not a free choice — the "pending vendor prefix" question from CLAUDE.md is closed.

## What exists on the instance

**Scoped app:** Presales RFP Response Platform (`x_ustgl_presales`), v0.1.0,
sys_id `126933ed938687100d9ef7fd1dba1043`.

| Table | Extends | sys_id | Notes |
|---|---|---|---|
| `x_ustgl_presales_rfp` | `task` | `126933ed938687100d9ef7fd1dba107f` | Number prefix `RFP`; assignment/SLA/approvals inherited from task |
| `x_ustgl_presales_requirement` | — | `3e6973ed938687100d9ef7fd1dba101a` | Number prefix `RQMT`; the compliance-matrix workhorse |
| `x_ustgl_presales_answer_draft` | — | `836973ed938687100d9ef7fd1dba10ab` | `based_on_library_answer` deferred to P2 (library table doesn't exist yet) |
| `x_ustgl_presales_llm_call_log` | — | `eb69b3ed938687100d9ef7fd1dba1060` | Prompt-hash only, per PRD §6 data boundary |
| `x_ustgl_presales_outcome` | — | `b769b3ed938687100d9ef7fd1dba10cb` | Win/loss baseline capture starts in P1 (PRD §9) |

**RFP fields:** request_type (rfp/rfi), client, industry, geography,
submission_deadline, contract_vehicle, evaluation_criteria, qualification_gates,
stage (PRD §7 lifecycle), go_no_go (+ reason), deal_value.

**Requirement fields:** number, rfp, source_section, source_page, verbatim_text,
category (technical/commercial/legal/security/other), mandatory, state
(Unassigned → Assigned → Drafted → In Review → Approved / Non-compliant /
Excluded), assigned_to, assignment_group, sla_due, order.

**Business rules** (all on requirement, all verified by smoke test):

- *Sync state on assignment* (before ins/upd): assigning moves
  Unassigned → Assigned; clearing the assignee reverses it. Later states are
  untouched.
- *Default SLA from deadline* (before ins): `sla_due` back-planned to
  RFP `submission_deadline` − 5 days when not set explicitly.
- *Advance RFP to shredding* (after ins): first shredded requirement moves the
  RFP from Intake/Triage to Shredding; never moves the stage backwards.

**Roles:** `x_ustgl_presales.presales_lead`, `.presales_author`, `.sme`
(curator/estimator/legal roles arrive with P2–P4 modules).

**Navigation:** "Presales RFP" menu with Create New RFP, RFPs, Compliance
Matrix, My Requirements (open items assigned to me), Answer Drafts, Outcomes,
LLM Call Logs.

## REST API gotchas learned (encoded in build_p1.py)

1. **References to `sys_db_object` are name-keyed.** `sys_dictionary.reference`
   and `sys_number.category` store the table *name* (`sys_user`), not a sys_id.
   Passing a sys_id creates a broken reference (or trips the instance's
   "Validate Number" rule with a 403).
2. **`sys_scope` in a payload is silently ignored** for application files
   (business rules, modules, roles, number prefixes). The Table API stamps the
   *session's* current application, and the scope cannot be patched afterwards
   — records must be deleted and re-created under the right session scope.
   The builder pins the API user's `apps.current_app` preference to the app
   before creating anything scope-sensitive.
3. `sys_choice` has no `sys_scope` column on this instance; empty scope on
   choice rows is normal.

## Still open for P1 completion

- **LLM intake extraction (M1)** — blocked on the Claude API key for the
  instance (connection & credential alias). The `llm_call_log` table and
  `intake_extract` module choice are ready for it.
- **Requirement shredder LLM pipeline (M2)** — same dependency; tables and
  states are ready, shredding can be exercised manually meanwhile.
- **Record producer / inbound email intake** — the form + attachment path
  works today; multi-channel intake still to add.
- **ACLs** — tables currently rely on default scoped-app protection; role-based
  ACLs (`presales_lead` write on RFP, `presales_author`/`sme` write on
  requirement/draft) need to be added in the instance UI (ACL creation
  requires security_admin elevation, not available to the REST integration user).
- **Coverage dashboard + matrix export (M2)** — report/dashboard build on top
  of the requirement table.
