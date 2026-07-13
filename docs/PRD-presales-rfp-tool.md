# PRD: Presales RFP/RFI Response Platform (ServiceNow Scoped App)

**Status:** Draft v0.1
**Owner:** Presales
**Target platform:** ServiceNow scoped application (`x_<vendor>_presales`) + Claude API for language tasks
**Date:** 2026-07-13

---

## 1. Problem statement

When an RFP/RFI lands, the presales team today spends most of its time on mechanical work:
reading and shredding the document into requirements, hunting for previous answers, chasing
SMEs, producing effort estimates from scratch, and formatting the response into the corporate
deck/SoW templates. Turnaround is slow, quality is inconsistent across authors, estimates vary
wildly for the same scope, and nothing learned from one bid carries into the next.

Individual team members are already pasting RFPs into Claude. That helps one person draft
faster, but it produces ungoverned output (unapproved claims, inconsistent voice, hallucinated
estimates), leaves no organizational record, and improves nothing for the next bid.

## 2. Differentiation thesis — why this is not "a facade in front of Claude"

The LLM is a commodity component inside a pipeline; the product is everything around it.
Every feature below must earn its place against the question: *"could someone get this by
pasting the RFP into Claude directly?"* The tool wins on three axes raw Claude cannot have:

| Axis | What it means here |
|---|---|
| **Proprietary data** | Curated answer library, past proposals, win/loss history, case studies, consultant skill matrix, rate cards, delivery actuals. Retrieval from this corpus — not free generation — is what makes output submittable. |
| **Calibration** | Estimates anchored to historical delivery actuals and rate cards via deterministic logic. The LLM decomposes scope; it never invents numbers. |
| **Workflow & governance** | Compliance-matrix tracking, SME assignment with SLAs, approvals, legal-approved-claims-only guardrails, audit trail, analytics. ServiceNow-native strengths. |

The compounding moat: every submitted response and every delivered project feeds data back
into the library and the estimation baselines. The tool gets better with use; an individual's
Claude chat history does not.

**Hard prerequisite (see §10):** the tool lives or dies on seeded data. Before build
completes, we must assemble ≥20–50 past RFP responses with outcomes, plus rate cards and
delivery actuals for at least the common engagement types.

## 3. Personas and roles

| Role (ServiceNow role) | Persona | Primary needs |
|---|---|---|
| `presales_lead` | Presales manager / bid owner | Intake, triage, assignment, deadline tracking, final approval, analytics |
| `presales_author` | Presales consultant | Shredded requirements queue, library search, draft answers, estimate builder |
| `sme` | Delivery/technical SME | Small, well-scoped answer requests with context, minimal tool friction |
| `library_curator` | Senior presales / knowledge owner | Approve answers into library, tag win/loss, retire stale content |
| `estimator_admin` | Delivery ops | Maintain rate cards, effort baselines, ingest project actuals |
| `legal_reviewer` | Legal/compliance | Approve claims, client references, boilerplate |

## 4. Module breakdown

### M1 — Intake & Triage
- Multi-channel intake: file upload (PDF/DOCX/XLSX), email inbound action, record producer.
- LLM extracts deal metadata on ingest: client, industry, geography, submission deadline,
  contract vehicle, evaluation criteria, mandatory qualification gates.
- Go/no-go checklist with auto-populated qualification flags (e.g. "requires ISO 27001 —
  we hold it ✔"). Decision recorded with reasons (feeds win/loss analytics).
- Auto-creates the response project with milestone dates back-planned from the deadline
  (SLA definitions per stage).
- **LLM role:** metadata extraction only, structured JSON output validated against schema.

### M2 — Requirement Shredder & Compliance Matrix
- Parses the RFP into individual requirement line items with source traceability
  (section/page reference, verbatim text).
- Classifies each item: mandatory vs. optional, technical / commercial / legal / security,
  and suggested owner group.
- Compliance matrix view: every requirement has a state —
  `Unassigned → Assigned → Drafted → In Review → Approved → Non-compliant / Excluded`.
- Coverage dashboard: % answered, mandatory items outstanding, items at SLA risk.
- Export of the matrix in the client's required format (many RFPs mandate one).
- **LLM role:** shredding and classification; humans can split/merge/reclassify items.
- **Why not raw Claude:** the tracking, ownership, SLA, and coverage guarantee is workflow,
  not generation. This is the single biggest "did we miss something?" risk killer.

### M3 — Answer Library (the moat)
- Repository of Q&A pairs harvested from past submissions, plus approved assets:
  case studies, client references, certifications, security/compliance boilerplate,
  consultant bios, architecture patterns.
- Every entry carries: tags (industry, product, engagement type), source RFP, outcome
  (won/lost/no-decision), approval state, freshness date, usage count.
- Semantic retrieval: for each shredded requirement, top-N candidate answers ranked by
  similarity **weighted by win-rate and freshness**. Author accepts, adapts, or writes new.
- Curation workflow: new answers only enter the library via `library_curator` approval;
  stale entries auto-flagged for review after N months.
- Feedback loop: on submission, all final answers are candidate library entries; on
  win/loss recording, outcome propagates to every answer used in that bid.
- **LLM role:** embedding/similarity assist and adaptation of a retrieved answer to the
  current requirement's wording — grounded in the retrieved text, not free generation.
- **Why not raw Claude:** Claude has none of this corpus, and a chat can't run the
  approval/freshness/outcome lifecycle.

### M4 — Estimation Engine
- LLM decomposes the RFP scope into a work breakdown structure (WBS): modules, custom apps,
  integrations, data migration, portals/UX, testing, OCM, hypercare.
- Each WBS component maps to an **effort baseline** record: historical average hours,
  range (P25/P75), sample size, source projects. Deterministic lookup — no LLM numbers.
- Complexity modifiers (declared, auditable): e.g. integration count, data volume tier,
  regulated industry, multi-language. Each modifier is a stored factor, not a guess.
- Staffing & pricing layer: role pyramid templates + rate cards (by geography/currency)
  produce cost, price, and margin. Scenario support (onshore/offshore mix, phased scope).
- Output: estimate sheet with full lineage — every number traces to a baseline record and
  its source projects. Defensible in front of the client and in deal review.
- Post-delivery calibration: `estimator_admin` ingests project actuals; variance
  (estimated vs. actual) is tracked per baseline and surfaces drift.
- **Why not raw Claude:** raw Claude produces confident, ungrounded, non-repeatable
  numbers. This module is the sharpest differentiator and the hardest to copy.

### M5 — Proposal Assembly
- Generates the response document, proposal deck, and SoW **into corporate templates**
  (branding, section order, pricing sheet format) from the approved compliance matrix
  answers + estimate output.
- Claims guardrail: client names, metrics, and certifications can only be inserted from
  the approved-assets tables; free-text claims are flagged for `legal_reviewer`.
- One-voice pass: LLM harmonizes tone/terminology across multi-author answers without
  changing approved substance (diff view for reviewer).
- Deliberately built **last** (see roadmap): it is the most visible feature but the least
  differentiated — closest to what raw Claude already does well.

### M6 — Review, Approval & Submission
- Staged approvals: technical review → commercial/deal review → legal → final sign-off,
  configured with standard ServiceNow approval engine.
- Full audit trail: who wrote, edited, approved each answer and number.
- Submission record: final artifacts locked and archived; triggers library-harvest flow (M3).

### M7 — Analytics & Feedback
- Win/loss recording with reason codes.
- Dashboards: win rate by industry/deal size/response time; estimate-vs-actual variance
  by baseline; SME turnaround bottlenecks; library answer performance (which answers
  appear in winning bids); RFP throughput and cycle time.
- This exhaust is management's reason to mandate the tool over freelance Claude usage.

## 5. Data model (scoped tables)

Prefix all tables `x_<vendor>_presales_`. Names below omit the prefix for readability.

```mermaid
erDiagram
    RFP ||--o{ REQUIREMENT : "shredded into"
    RFP ||--|| ESTIMATE : "has"
    RFP ||--o{ ARTIFACT : "produces"
    RFP ||--|| OUTCOME : "records"
    REQUIREMENT }o--o{ LIBRARY_ANSWER : "answered from (m2m)"
    REQUIREMENT ||--o{ ANSWER_DRAFT : "has drafts"
    ESTIMATE ||--o{ WBS_ITEM : "contains"
    WBS_ITEM }o--|| EFFORT_BASELINE : "priced from"
    EFFORT_BASELINE ||--o{ PROJECT_ACTUAL : "calibrated by"
    ESTIMATE ||--o{ STAFFING_LINE : "staffed by"
    STAFFING_LINE }o--|| RATE_CARD : "rated from"
    LIBRARY_ANSWER }o--|| APPROVED_ASSET : "may cite"
```

| Table | Purpose | Key fields |
|---|---|---|
| `rfp` | The bid record (extends `task` for SLA/assignment/approvals for free) | client, industry, geography, deadline, stage, go_no_go, deal_value, source_document(s), owner |
| `requirement` | One shredded line item | rfp (ref), source_section, source_page, verbatim_text, category (choice), mandatory (bool), state, assigned_to, sla_due |
| `answer_draft` | Working answer for a requirement | requirement (ref), body, author, based_on_library_answer (ref), review_state |
| `library_answer` | Curated Q&A pair | question_text, answer_text, tags, embedding_ref, outcome_stats (win/loss counts), approval_state, freshness_date, usage_count, source_rfp |
| `approved_asset` | Legal-approved citable facts | type (case study / reference / certification / bio / metric), body, client_name, legal_approval (ref), expiry |
| `estimate` | Estimate header | rfp (ref), version, scenario_label, total_hours, total_cost, total_price, margin, state |
| `wbs_item` | One scope component | estimate (ref), component_type, description, baseline (ref), base_hours, modifiers_applied (json), adjusted_hours, lineage_note |
| `effort_baseline` | Calibrated effort data per component type | component_type, avg_hours, p25, p75, sample_size, last_calibrated |
| `project_actual` | Delivered-project data point | baseline (ref), project_id, actual_hours, estimated_hours, variance_pct, delivery_date |
| `complexity_modifier` | Declared adjustment factors | name, applies_to_component_type, factor, rationale |
| `rate_card` | Pricing inputs | role, geography, currency, cost_rate, sell_rate, valid_from/to |
| `staffing_line` | Estimate staffing row | estimate (ref), role, geography, hours, rate_card (ref), cost, price |
| `artifact` | Generated deliverables | rfp (ref), type (response doc / deck / SoW / matrix export), file, template_version, locked |
| `outcome` | Win/loss record | rfp (ref), result, reason_codes, competitor, recorded_by, notes |
| `llm_call_log` | Audit of every model call | rfp (ref), module, prompt_hash, model, tokens, latency, validation_result |

Design notes:
- `rfp` extending `task` gives assignment, SLAs, approvals, and activity stream natively.
- `requirement` is the workhorse table — list views + a purpose-built workspace UI page.
- Embeddings can live in an external vector store keyed by `library_answer.sys_id`
  (ServiceNow is not a vector DB); `embedding_ref` holds the external key.
- `llm_call_log` gives cost control and a debugging/audit trail from day one.

## 6. LLM integration architecture

- **Transport:** ServiceNow → Claude API via outbound REST (IntegrationHub spoke or a
  scripted REST message in the scoped app). API key in a connection & credential alias.
- **Model strategy:** use the latest capable Claude model for shredding/decomposition
  (long-context, structured output); a smaller/faster model is acceptable for
  classification and tone-harmonization passes. Model name is a system property, never
  hardcoded.
- **Structured outputs only:** every LLM call returns JSON validated against a schema
  server-side; failed validation retries once, then routes to a human queue. No raw LLM
  text is ever written directly into an approved field.
- **Grounding rule:** generation prompts always carry retrieved library/asset content and
  instruct adaptation, not invention; estimation prompts return *component lists only*,
  never hours or prices.
- **Document handling:** PDF/DOCX text extraction happens before the LLM call (attachment
  → text via MID/utility); very large RFPs are chunked by section with the shred results
  merged.
- **Data boundary:** RFP content is client-confidential. Use an API arrangement with
  zero-data-retention terms; log prompt hashes, not full prompts, in `llm_call_log`.

## 7. RFP lifecycle (top-level state model)

```
Intake → Triage (go/no-go) → Shredding → Answering (matrix in progress)
      → Estimation → Assembly → Reviews/Approvals → Submitted → Outcome recorded
```

Each stage has an SLA back-planned from the client deadline; the presales lead's
workspace shows all live bids with stage, coverage %, and at-risk flags.

## 8. Roadmap / MVP phasing

| Phase | Scope | Rationale |
|---|---|---|
| **P1 — MVP** | M1 intake + M2 shredder/compliance matrix + basic assignment workflow | Highest immediate pain relief; pure workflow value even before the library exists |
| **P2** | M3 answer library (seeded with historical corpus) + retrieval into the matrix | The moat; requires the data-seeding effort in parallel with P1 build |
| **P3** | M4 estimation engine (baselines + rate cards + WBS decomposition) | Sharpest differentiator; needs delivery actuals gathered during P1/P2 |
| **P4** | M5 assembly + M6 full approval chain + M7 analytics | Most visible, least differentiated — built once the substance underneath is real |

## 9. Success metrics

- RFP response cycle time (target: −40% by end of P2).
- Mandatory-requirement coverage at submission: 100%, verifiable (P1).
- Estimate variance vs. delivered actuals: tracked from P3, trending down.
- % of answers sourced from library vs. written fresh (library leverage, P2+).
- Win rate by segment (baseline captured from P1 outcome records).
- Adoption: % of RFPs run through the tool vs. outside it.

## 10. Risks and prerequisites

| Risk | Mitigation |
|---|---|
| **Seed data doesn't exist** — the existential risk | Run a data audit *before* P2 build: locate ≥20–50 past responses, outcomes, rate cards, and actuals for common engagement types. If this fails, stop and rescope — the facade concern becomes real. |
| Library rots (stale answers) | Freshness dates + curator review queue + auto-flagging (M3) |
| Estimates gamed via modifiers | Modifiers are enumerated records with rationale; deal review sees lineage (M4) |
| Team keeps using Claude directly | Make the tool faster than freelancing (retrieval beats re-drafting) and make analytics/coverage a management requirement |
| Confidential RFP data in prompts | Zero-retention API terms, prompt-hash logging, no training on our data (§6) |
| LLM output quality drift | Schema validation, human-in-the-loop on every approved field, `llm_call_log` monitoring |

---

*Next step after review: confirm the vendor scope prefix, run the seed-data audit (§10),
and stand up the P1 table structure and intake flow in a dev instance.*
