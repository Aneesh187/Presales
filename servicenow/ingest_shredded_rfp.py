#!/usr/bin/env python3
"""Ingest a shredded RFP into the x_ustgl_presales app on the dev instance.

P1 interim intake pipeline (PRD 4/M1 + M2): the LLM stage runs interactively
in a Claude Code session — Claude reads the RFP document, extracts the deal
metadata, and shreds it into requirement line items, emitting a single JSON
file that conforms to the schema below. This script is the deterministic
half: it validates that JSON, creates the RFP record, bulk-inserts the
requirements, optionally attaches the source document, and writes the
llm_call_log audit row (prompt hash only, per PRD 6 — never the RFP text).

When the instance gets its own Claude API credential, the interactive stage
is replaced by an instance-side REST call producing the same JSON; this
validation + insert path stays as-is.

Usage:
    python3 servicenow/ingest_shredded_rfp.py <shred.json> [--attach <source-file>]

Requires SN_INSTANCE, SN_USER, SN_PASS in the environment.

Expected JSON shape:
{
  "rfp": {
    "short_description": "...",            # required
    "client": "...",                        # required
    "request_type": "rfp|rfi",
    "industry": "<choice value>",
    "geography": "<choice value>",
    "submission_deadline": "YYYY-MM-DD HH:MM:SS",
    "contract_vehicle": "...",
    "evaluation_criteria": "...",
    "qualification_gates": "...",
    "deal_value": 0
  },
  "requirements": [
    {
      "verbatim_text": "...",               # required
      "source_section": "3.1.2",
      "source_page": 12,
      "category": "technical|commercial|legal|security|other",
      "mandatory": true,
      "order": 10
    }
  ],
  "llm_call": {                             # audit row for llm_call_log
    "module": "shred",                      # intake_extract|shred|classify|other
    "model": "...",                         # e.g. "claude (interactive session)"
    "prompt_sha256": "<sha256 of the source document text>",
    "validation_result": "passed"
  }
}
"""

import json
import os
import sys

from build_p1 import SN, T_RFP, T_REQ, T_LLM

RFP_CHOICES = {
    "request_type": {"rfp", "rfi"},
    "industry": {
        "banking_financial_services", "insurance", "healthcare_life_sciences",
        "public_sector", "telecom_media", "retail_cpg", "manufacturing",
        "energy_utilities", "technology", "other"},
    "geography": {
        "north_america", "latam", "uk_ireland", "europe",
        "middle_east_africa", "apac", "anz", "global"},
}
REQ_CATEGORIES = {"technical", "commercial", "legal", "security", "other"}
LLM_MODULES = {"intake_extract", "shred", "classify", "other"}
LLM_RESULTS = {"passed", "retry_passed", "failed"}

RFP_STRING_FIELDS = ("short_description", "client", "contract_vehicle",
                     "evaluation_criteria", "qualification_gates",
                     "submission_deadline")


def fail(msg):
    sys.exit("VALIDATION FAILED: %s" % msg)


def validate(doc):
    rfp = doc.get("rfp")
    if not isinstance(rfp, dict):
        fail("missing 'rfp' object")
    for field in ("short_description", "client"):
        if not str(rfp.get(field, "")).strip():
            fail("rfp.%s is required" % field)
    for field, allowed in RFP_CHOICES.items():
        val = rfp.get(field)
        if val and val not in allowed:
            fail("rfp.%s=%r not in %s" % (field, val, sorted(allowed)))

    reqs = doc.get("requirements")
    if not isinstance(reqs, list) or not reqs:
        fail("'requirements' must be a non-empty list")
    for i, r in enumerate(reqs):
        if not str(r.get("verbatim_text", "")).strip():
            fail("requirements[%d].verbatim_text is required" % i)
        cat = r.get("category")
        if cat and cat not in REQ_CATEGORIES:
            fail("requirements[%d].category=%r not in %s"
                 % (i, cat, sorted(REQ_CATEGORIES)))
        if "mandatory" in r and not isinstance(r["mandatory"], bool):
            fail("requirements[%d].mandatory must be true/false" % i)

    llm = doc.get("llm_call")
    if not isinstance(llm, dict):
        fail("missing 'llm_call' audit object (PRD 6: every LLM call is logged)")
    if llm.get("module") not in LLM_MODULES:
        fail("llm_call.module must be one of %s" % sorted(LLM_MODULES))
    if llm.get("validation_result") not in LLM_RESULTS:
        fail("llm_call.validation_result must be one of %s" % sorted(LLM_RESULTS))
    if len(str(llm.get("prompt_sha256", ""))) != 64:
        fail("llm_call.prompt_sha256 must be a 64-char sha256 hex digest")
    if not str(llm.get("model", "")).strip():
        fail("llm_call.model is required")


def ingest(sn, doc, attach_path=None):
    rfp_in = doc["rfp"]
    payload = {k: str(rfp_in[k]) for k in RFP_STRING_FIELDS if rfp_in.get(k)}
    for k in ("request_type", "industry", "geography"):
        if rfp_in.get(k):
            payload[k] = rfp_in[k]
    if rfp_in.get("deal_value"):
        payload["deal_value"] = str(rfp_in["deal_value"])

    rfp = sn.insert(T_RFP, payload)
    print("RFP created: %s (%s)" % (rfp["number"], rfp["sys_id"]))

    for i, r in enumerate(doc["requirements"]):
        req_payload = {
            "rfp": rfp["sys_id"],
            "verbatim_text": r["verbatim_text"],
            "order": str(r.get("order", (i + 1) * 10)),
        }
        for k in ("source_section", "category"):
            if r.get(k):
                req_payload[k] = r[k]
        if r.get("source_page") is not None:
            req_payload["source_page"] = str(r["source_page"])
        if r.get("mandatory") is not None:
            req_payload["mandatory"] = str(r["mandatory"]).lower()
        created = sn.insert(T_REQ, req_payload)
        print("  %s  [%s%s] %s" % (
            created["number"],
            r.get("category", "-"),
            ", mandatory" if r.get("mandatory") else "",
            r["verbatim_text"][:70]))

    llm = doc["llm_call"]
    sn.insert(T_LLM, {
        "rfp": rfp["sys_id"],
        "module": llm["module"],
        "model": llm["model"],
        "prompt_hash": llm["prompt_sha256"],
        "validation_result": llm["validation_result"],
    })
    print("llm_call_log row written (module=%s)" % llm["module"])

    if attach_path:
        with open(attach_path, "rb") as f:
            data = f.read()
        r = sn.s.post(
            "%s/api/now/attachment/file" % sn.base,
            params={"table_name": T_RFP, "table_sys_id": rfp["sys_id"],
                    "file_name": os.path.basename(attach_path)},
            data=data,
            headers={"Content-Type": "application/octet-stream"},
        )
        r.raise_for_status()
        print("Source document attached: %s" % os.path.basename(attach_path))

    return rfp


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    shred_file = args[0]
    attach_path = None
    if "--attach" in args:
        attach_path = args[args.index("--attach") + 1]

    with open(shred_file) as f:
        doc = json.load(f)
    validate(doc)
    print("Shred file valid: %d requirements for %r"
          % (len(doc["requirements"]), doc["rfp"]["client"]))

    sn = SN()
    rfp = ingest(sn, doc, attach_path)
    print("\nDone. Compliance matrix: %s/x_ustgl_presales_requirement_list.do"
          "?sysparm_query=rfp=%s" % (sn.base, rfp["sys_id"]))


if __name__ == "__main__":
    main()
