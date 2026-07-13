#!/usr/bin/env python3
"""P1 (MVP) builder for the Presales RFP/RFI platform scoped app.

Creates the scoped app `x_ustgl_presales` plus the M1 intake and M2
requirement/compliance-matrix structure on the dev instance, per
docs/PRD-presales-rfp-tool.md (sections 4, 5, 8).

Idempotent: every record is looked up by its natural key first and only
inserted when missing, so the script can be re-run safely. Business-rule
scripts are updated in place when they drift from this file.

Usage:
    python3 servicenow/build_p1.py            # build/repair everything
    python3 servicenow/build_p1.py --smoke    # build, then run a smoke test

Requires SN_INSTANCE, SN_USER, SN_PASS in the environment.
"""

import json
import os
import sys
import time

import requests

SCOPE = "x_ustgl_presales"
APP_NAME = "Presales RFP Response Platform"

T_RFP = SCOPE + "_rfp"
T_REQ = SCOPE + "_requirement"
T_DRAFT = SCOPE + "_answer_draft"
T_LLM = SCOPE + "_llm_call_log"
T_OUTCOME = SCOPE + "_outcome"


class SN:
    def __init__(self):
        try:
            self.base = os.environ["SN_INSTANCE"].rstrip("/")
            auth = (os.environ["SN_USER"], os.environ["SN_PASS"])
        except KeyError as e:
            sys.exit("Missing environment variable: %s" % e)
        self.s = requests.Session()
        self.s.auth = auth
        self.s.headers.update({"Accept": "application/json",
                               "Content-Type": "application/json"})

    def _url(self, table):
        return "%s/api/now/table/%s" % (self.base, table)

    def query(self, table, query, fields="sys_id"):
        r = self.s.get(self._url(table), params={
            "sysparm_query": query,
            "sysparm_fields": fields,
            "sysparm_limit": "10",
        })
        r.raise_for_status()
        return r.json()["result"]

    def insert(self, table, payload):
        r = self.s.post(self._url(table), data=json.dumps(payload))
        if r.status_code >= 300:
            raise RuntimeError("POST %s -> %s: %s" % (table, r.status_code, r.text[:500]))
        return r.json()["result"]

    def update(self, table, sys_id, payload):
        r = self.s.patch("%s/%s" % (self._url(table), sys_id), data=json.dumps(payload))
        if r.status_code >= 300:
            raise RuntimeError("PATCH %s/%s -> %s: %s" % (table, sys_id, r.status_code, r.text[:500]))
        return r.json()["result"]

    def delete(self, table, sys_id):
        r = self.s.delete("%s/%s" % (self._url(table), sys_id))
        if r.status_code >= 300:
            raise RuntimeError("DELETE %s/%s -> %s: %s" % (table, sys_id, r.status_code, r.text[:300]))


CREATED, EXISTED = [], []


def ensure(sn, table, query, payload, what):
    rows = sn.query(table, query)
    if rows:
        EXISTED.append(what)
        return rows[0]["sys_id"]
    sys_id = sn.insert(table, payload)["sys_id"]
    CREATED.append(what)
    print("  + %s" % what)
    return sys_id


def ensure_field(sn, scope_id, table, element, label, itype, **kw):
    # NB: sys_dictionary.reference points at sys_db_object, whose reference
    # value is the table NAME (not a sys_id) - pass e.g. reference="sys_user".
    payload = {
        "name": table,
        "element": element,
        "column_label": label,
        "internal_type": itype,
        "sys_scope": scope_id,
        "active": "true",
    }
    payload.update({k: str(v) for k, v in kw.items()})
    what = "field %s.%s" % (table, element)
    rows = sn.query("sys_dictionary",
                    "name=%s^element=%s" % (table, element),
                    fields="sys_id,reference")
    if rows:
        want_ref = payload.get("reference", "")
        have = rows[0].get("reference") or ""
        have_ref = have["value"] if isinstance(have, dict) else have
        if want_ref and have_ref != want_ref:
            sn.update("sys_dictionary", rows[0]["sys_id"],
                      {"reference": want_ref})
            print("  ~ %s (reference repaired -> %s)" % (what, want_ref))
        else:
            EXISTED.append(what)
        return rows[0]["sys_id"]
    sys_id = sn.insert("sys_dictionary", payload)["sys_id"]
    CREATED.append(what)
    print("  + %s" % what)
    return sys_id


def ensure_choices(sn, scope_id, table, element, choices):
    for seq, (value, label) in enumerate(choices):
        ensure(sn, "sys_choice",
               "name=%s^element=%s^value=%s^language=en" % (table, element, value),
               {"name": table, "element": element, "value": value,
                "label": label, "sequence": str(seq * 10), "inactive": "false",
                "language": "en", "sys_scope": scope_id},
               "choice %s.%s=%s" % (table, element, value))


def ensure_business_rule(sn, scope_id, name, table, when, script, order,
                         on_insert=True, on_update=False):
    q = "name=%s^collection=%s" % (name, table)
    rows = sn.query("sys_script", q, fields="sys_id,script")
    payload = {
        "name": name, "collection": table, "when": when,
        "action_insert": str(on_insert).lower(),
        "action_update": str(on_update).lower(),
        "order": str(order), "script": script, "active": "true",
        "sys_scope": scope_id, "abort_action": "false",
    }
    if rows:
        if rows[0]["script"].strip() != script.strip():
            sn.update("sys_script", rows[0]["sys_id"], {"script": script})
            print("  ~ business rule %s (script refreshed)" % name)
        else:
            EXISTED.append("BR " + name)
        return rows[0]["sys_id"]
    sys_id = sn.insert("sys_script", payload)["sys_id"]
    CREATED.append("BR " + name)
    print("  + business rule %s" % name)
    return sys_id


def ensure_session_scope(sn, scope_id):
    """Pin the API user's current application to our app.

    The Table API stamps sys_scope on application files (business rules,
    modules, roles, choices, number prefixes...) from the SESSION's current
    application - a sys_scope value in the payload is silently ignored, and
    it cannot be patched afterwards. Setting the apps.current_app user
    preference switches the session scope for all subsequent requests.
    """
    user = sn.query("sys_user", "user_name=" + os.environ["SN_USER"])[0]["sys_id"]
    rows = sn.query("sys_user_preference",
                    "user=%s^name=apps.current_app" % user,
                    fields="sys_id,value")
    if not rows:
        sn.insert("sys_user_preference",
                  {"user": user, "name": "apps.current_app",
                   "value": scope_id})
        print("  + session scope preference set to %s" % SCOPE)
        return
    for r in rows:  # duplicates exist on this instance; fix every row
        if r["value"] != scope_id:
            sn.update("sys_user_preference", r["sys_id"], {"value": scope_id})
            print("  ~ session scope switched to %s" % SCOPE)


BR_SYNC_STATE = """(function executeRule(current, previous) {
    // Basic assignment workflow (PRD 4/M2): assigning a requirement moves it
    // out of Unassigned; clearing the assignee while still merely Assigned
    // moves it back. Later states are owned by the review flow, not this rule.
    var assigned = !current.assigned_to.nil();
    if (assigned && current.getValue('state') == 'unassigned')
        current.setValue('state', 'assigned');
    else if (!assigned && current.getValue('state') == 'assigned')
        current.setValue('state', 'unassigned');
})(current, previous);"""

BR_DEFAULT_SLA = """(function executeRule(current, previous) {
    // Back-plan the answer SLA from the client deadline (PRD 4/M1, 7):
    // drafts are due 5 days before submission unless a date was set explicitly.
    if (!current.sla_due.nil() || current.rfp.nil())
        return;
    var rfp = current.rfp.getRefRecord();
    if (rfp && rfp.isValidRecord() && !rfp.submission_deadline.nil()) {
        var due = new GlideDateTime(rfp.getValue('submission_deadline'));
        due.addDaysUTC(-5);
        current.setValue('sla_due', due.getValue());
    }
})(current, previous);"""

BR_ADVANCE_STAGE = """(function executeRule(current, previous) {
    // First shredded requirement moves the RFP into the Shredding stage
    // (PRD 7 lifecycle). Never moves the stage backwards.
    var rfp = new GlideRecord('x_ustgl_presales_rfp');
    if (!rfp.get(current.getValue('rfp')))
        return;
    var stage = rfp.getValue('stage');
    if (stage == 'intake' || stage == 'triage') {
        rfp.setValue('stage', 'shredding');
        rfp.update();
    }
})(current, previous);"""


def build(sn):
    print("== Scoped app ==")
    scope_id = ensure(sn, "sys_app", "scope=" + SCOPE, {
        "name": APP_NAME, "scope": SCOPE, "version": "0.1.0",
        "short_description": "Presales RFP/RFI response platform - P1 MVP "
                             "(intake + requirement shredder / compliance matrix)",
        "vendor": "UST", "active": "true",
    }, "app " + SCOPE)

    ensure_session_scope(sn, scope_id)

    task_id = sn.query("sys_db_object", "name=task")[0]["sys_id"]

    print("== Tables ==")
    tables = {}
    for name, label, super_class in [
        (T_RFP, "RFP", task_id),
        (T_REQ, "Requirement", None),
        (T_DRAFT, "Answer Draft", None),
        (T_LLM, "LLM Call Log", None),
        (T_OUTCOME, "Outcome", None),
    ]:
        payload = {"name": name, "label": label, "sys_scope": scope_id,
                   "access": "public"}
        if super_class:
            payload["super_class"] = super_class
        tables[name] = ensure(sn, "sys_db_object", "name=" + name, payload,
                              "table " + name)

    print("== Fields: RFP (extends task) ==")
    f = lambda *a, **k: ensure_field(sn, scope_id, *a, **k)
    f(T_RFP, "request_type", "Request type", "string", max_length=40,
      choice=1, default_value="rfp")
    f(T_RFP, "client", "Client", "string", max_length=255)
    f(T_RFP, "industry", "Industry", "string", max_length=40, choice=1)
    f(T_RFP, "geography", "Geography", "string", max_length=40, choice=1)
    f(T_RFP, "submission_deadline", "Submission deadline", "glide_date_time")
    f(T_RFP, "contract_vehicle", "Contract vehicle", "string", max_length=255)
    f(T_RFP, "evaluation_criteria", "Evaluation criteria", "string", max_length=4000)
    f(T_RFP, "qualification_gates", "Qualification gates", "string", max_length=4000)
    f(T_RFP, "stage", "Stage", "string", max_length=40, choice=1,
      default_value="intake")
    f(T_RFP, "go_no_go", "Go / No-go", "string", max_length=40, choice=1,
      default_value="pending")
    f(T_RFP, "go_no_go_reason", "Go / No-go reason", "string", max_length=4000)
    f(T_RFP, "deal_value", "Deal value", "decimal")

    print("== Fields: Requirement ==")
    f(T_REQ, "number", "Number", "string", max_length=40, display="true",
      default_value="javascript:getNextObjNumberPadded();")
    f(T_REQ, "rfp", "RFP", "reference", reference=T_RFP, mandatory="true")
    f(T_REQ, "source_section", "Source section", "string", max_length=255)
    f(T_REQ, "source_page", "Source page", "integer")
    f(T_REQ, "verbatim_text", "Verbatim text", "string", max_length=8000)
    f(T_REQ, "category", "Category", "string", max_length=40, choice=1)
    f(T_REQ, "mandatory", "Mandatory", "boolean", default_value="false")
    f(T_REQ, "state", "State", "string", max_length=40, choice=1,
      default_value="unassigned")
    f(T_REQ, "assigned_to", "Assigned to", "reference", reference="sys_user")
    f(T_REQ, "assignment_group", "Assignment group", "reference",
      reference="sys_user_group")
    f(T_REQ, "sla_due", "SLA due", "glide_date_time")
    f(T_REQ, "order", "Order", "integer")

    print("== Fields: Answer Draft ==")
    f(T_DRAFT, "requirement", "Requirement", "reference",
      reference=T_REQ, mandatory="true")
    f(T_DRAFT, "body", "Body", "string", max_length=8000)
    f(T_DRAFT, "author", "Author", "reference", reference="sys_user")
    f(T_DRAFT, "review_state", "Review state", "string", max_length=40,
      choice=1, default_value="draft")

    print("== Fields: LLM Call Log ==")
    f(T_LLM, "rfp", "RFP", "reference", reference=T_RFP)
    f(T_LLM, "module", "Module", "string", max_length=40, choice=1)
    f(T_LLM, "prompt_hash", "Prompt hash", "string", max_length=100)
    f(T_LLM, "model", "Model", "string", max_length=100)
    f(T_LLM, "tokens_in", "Tokens in", "integer")
    f(T_LLM, "tokens_out", "Tokens out", "integer")
    f(T_LLM, "latency_ms", "Latency (ms)", "integer")
    f(T_LLM, "validation_result", "Validation result", "string",
      max_length=40, choice=1)
    f(T_LLM, "error_detail", "Error detail", "string", max_length=4000)

    print("== Fields: Outcome ==")
    f(T_OUTCOME, "rfp", "RFP", "reference", reference=T_RFP,
      mandatory="true")
    f(T_OUTCOME, "result", "Result", "string", max_length=40, choice=1)
    f(T_OUTCOME, "reason_codes", "Reason codes", "string", max_length=512)
    f(T_OUTCOME, "competitor", "Competitor", "string", max_length=255)
    f(T_OUTCOME, "recorded_by", "Recorded by", "reference",
      reference="sys_user")
    f(T_OUTCOME, "notes", "Notes", "string", max_length=4000)

    print("== Choice lists ==")
    c = lambda *a: ensure_choices(sn, scope_id, *a)
    c(T_RFP, "request_type", [("rfp", "RFP"), ("rfi", "RFI")])
    c(T_RFP, "industry", [
        ("banking_financial_services", "Banking & Financial Services"),
        ("insurance", "Insurance"),
        ("healthcare_life_sciences", "Healthcare & Life Sciences"),
        ("public_sector", "Public Sector"),
        ("telecom_media", "Telecom & Media"),
        ("retail_cpg", "Retail & CPG"),
        ("manufacturing", "Manufacturing"),
        ("energy_utilities", "Energy & Utilities"),
        ("technology", "Technology"),
        ("other", "Other")])
    c(T_RFP, "geography", [
        ("north_america", "North America"), ("latam", "Latin America"),
        ("uk_ireland", "UK & Ireland"), ("europe", "Europe"),
        ("middle_east_africa", "Middle East & Africa"), ("apac", "APAC"),
        ("anz", "ANZ"), ("global", "Global")])
    c(T_RFP, "stage", [
        ("intake", "Intake"), ("triage", "Triage"), ("shredding", "Shredding"),
        ("answering", "Answering"), ("estimation", "Estimation"),
        ("assembly", "Assembly"), ("review", "Review"),
        ("submitted", "Submitted"), ("outcome_recorded", "Outcome recorded")])
    c(T_RFP, "go_no_go", [("pending", "Pending"), ("go", "Go"),
                          ("no_go", "No-go")])
    c(T_REQ, "category", [
        ("technical", "Technical"), ("commercial", "Commercial"),
        ("legal", "Legal"), ("security", "Security"), ("other", "Other")])
    c(T_REQ, "state", [
        ("unassigned", "Unassigned"), ("assigned", "Assigned"),
        ("drafted", "Drafted"), ("in_review", "In Review"),
        ("approved", "Approved"), ("non_compliant", "Non-compliant"),
        ("excluded", "Excluded")])
    c(T_DRAFT, "review_state", [
        ("draft", "Draft"), ("in_review", "In Review"),
        ("approved", "Approved"), ("rejected", "Rejected")])
    c(T_LLM, "module", [
        ("intake_extract", "Intake - metadata extraction"),
        ("shred", "Shredder"), ("classify", "Classification"),
        ("other", "Other")])
    c(T_LLM, "validation_result", [
        ("passed", "Passed"), ("retry_passed", "Passed on retry"),
        ("failed", "Failed - routed to human queue")])
    c(T_OUTCOME, "result", [("won", "Won"), ("lost", "Lost"),
                            ("no_decision", "No decision")])

    print("== Numbering ==")
    # sys_number.category also references sys_db_object by table NAME
    ensure(sn, "sys_number", "category=" + T_RFP,
           {"category": T_RFP, "prefix": "RFP", "number": "1000",
            "maximum_digits": "7"}, "number prefix RFP")
    ensure(sn, "sys_number", "category=" + T_REQ,
           {"category": T_REQ, "prefix": "RQMT", "number": "1000",
            "maximum_digits": "7"}, "number prefix RQMT")

    print("== Roles ==")
    for role in ("presales_lead", "presales_author", "sme"):
        ensure(sn, "sys_user_role", "name=%s.%s" % (SCOPE, role),
               {"name": "%s.%s" % (SCOPE, role), "sys_scope": scope_id,
                "description": "Presales RFP platform role: " + role},
               "role " + role)

    print("== Navigation ==")
    menu_id = ensure(sn, "sys_app_application", "title=Presales RFP", {
        "title": "Presales RFP", "sys_scope": scope_id, "active": "true",
        "order": "100"}, "app menu Presales RFP")
    modules = [
        ("Create New RFP", T_RFP, "NEW", "", 100),
        ("RFPs", T_RFP, "LIST", "", 200),
        ("Compliance Matrix", T_REQ, "LIST", "", 300),
        ("My Requirements", T_REQ, "LIST",
         "assigned_to=javascript:gs.getUserID()^stateNOT INapproved,excluded", 400),
        ("Answer Drafts", T_DRAFT, "LIST", "", 500),
        ("Outcomes", T_OUTCOME, "LIST", "", 600),
        ("LLM Call Logs", T_LLM, "LIST", "", 700),
    ]
    for title, tbl, link_type, flt, order in modules:
        payload = {"title": title, "application": menu_id, "name": tbl,
                   "link_type": link_type, "order": str(order),
                   "sys_scope": scope_id, "active": "true"}
        if flt:
            payload["filter"] = flt
        ensure(sn, "sys_app_module",
               "title=%s^application=%s" % (title, menu_id),
               payload, "module " + title)

    print("== Business rules ==")
    ensure_business_rule(sn, scope_id, "Requirement - sync state on assignment",
                         T_REQ, "before", BR_SYNC_STATE, 100,
                         on_insert=True, on_update=True)
    ensure_business_rule(sn, scope_id, "Requirement - default SLA from deadline",
                         T_REQ, "before", BR_DEFAULT_SLA, 110, on_insert=True)
    ensure_business_rule(sn, scope_id, "Requirement - advance RFP to shredding",
                         T_REQ, "after", BR_ADVANCE_STAGE, 100, on_insert=True)

    return scope_id, tables


def smoke_test(sn):
    print("== Smoke test ==")
    failures = []
    rfp = sn.insert(T_RFP, {
        "short_description": "SMOKE TEST - delete me",
        "client": "Acme Corp", "request_type": "rfp",
        "industry": "technology", "geography": "north_america",
        "submission_deadline": "2026-08-15 17:00:00",
    })
    print("  RFP created: %s (stage=%s)" % (rfp.get("number"), rfp.get("stage")))
    if not str(rfp.get("number", "")).startswith("RFP"):
        failures.append("RFP number prefix wrong: %r" % rfp.get("number"))
    if rfp.get("stage") != "intake":
        failures.append("RFP default stage wrong: %r" % rfp.get("stage"))

    req = sn.insert(T_REQ, {
        "rfp": rfp["sys_id"], "source_section": "3.1.2", "source_page": "12",
        "verbatim_text": "The vendor must hold ISO 27001 certification.",
        "category": "security", "mandatory": "true",
    })
    print("  Requirement created: %s (state=%s, sla_due=%s)"
          % (req.get("number"), req.get("state"), req.get("sla_due")))
    if not str(req.get("number", "")).startswith("RQMT"):
        failures.append("Requirement number prefix wrong: %r" % req.get("number"))
    if req.get("state") != "unassigned":
        failures.append("Requirement default state wrong: %r" % req.get("state"))
    if req.get("sla_due") != "2026-08-10 17:00:00":
        failures.append("SLA back-planning wrong: %r" % req.get("sla_due"))

    rfp2 = sn.query(T_RFP, "sys_id=" + rfp["sys_id"], fields="stage")[0]
    if rfp2["stage"] != "shredding":
        failures.append("RFP stage did not advance to shredding: %r" % rfp2["stage"])
    else:
        print("  RFP stage advanced to shredding after shred insert: OK")

    admin = sn.query("sys_user", "user_name=" + os.environ["SN_USER"])
    if admin:
        upd = sn.update(T_REQ, req["sys_id"], {"assigned_to": admin[0]["sys_id"]})
        if upd.get("state") != "assigned":
            failures.append("Assignment did not move state to assigned: %r"
                            % upd.get("state"))
        else:
            print("  Assignment moved state unassigned -> assigned: OK")

    sn.delete(T_REQ, req["sys_id"])
    sn.delete(T_RFP, rfp["sys_id"])
    print("  Test records deleted.")
    return failures


def main():
    sn = SN()
    t0 = time.time()
    scope_id, tables = build(sn)
    print("\nBuild done in %.1fs - %d created, %d already present."
          % (time.time() - t0, len(CREATED), len(EXISTED)))
    print("App sys_id: %s" % scope_id)
    for name, sys_id in tables.items():
        print("  %s: %s" % (name, sys_id))

    if "--smoke" in sys.argv:
        failures = smoke_test(sn)
        if failures:
            print("\nSMOKE TEST FAILURES:")
            for x in failures:
                print("  - " + x)
            sys.exit(1)
        print("Smoke test passed.")


if __name__ == "__main__":
    main()
