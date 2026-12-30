"""Operational forms and read-only audit and recovery views."""

import json
from datetime import datetime

import streamlit as st

from src import replay, simulation, workflows
from src.incidents import open_items
from src.communications import incident_draft
from src.diagnosis import usd
from .shared import change, header, link, table, stamp

ss = st.session_state
ACTIONS = {"APPROVE":"Approve Dispute", "SUBMIT":"Record external submission",
           "ESCALATE":"Escalate", "RESOLVE":"Mark Resolved", "REOPEN":"Reopen"}
HELP = {"APPROVE":"Authorize a dispute for review. Nothing is sent.",
        "SUBMIT":"Only record a submission already made outside SwiftShip. Include its reference. No email is sent.",
        "ESCALATE":"Record an escalation for follow-up. No notification is sent.",
        "RESOLVE":"Close operator follow-up. The evidence and detected exposure remain until source data changes.",
        "REOPEN":"Return this case to the open queue. Prior dispute evidence remains."}


def go_case(cid):
    change(page=1,case_id=cid,action=None,search="",carrier=None,tier=None,category=None,pick_carrier=None,pick_tier=None,pick_category=None)


def compare(result):
    before, after = result["before"], result["after"]
    delta = result["delta"]
    trend = "increased by" if delta > 0 else "decreased by"
    message = f"Exposure {trend} {usd(abs(delta))}" if delta else "Quantified exposure unchanged"
    header(message,"Detected changes only · no financial recovery established")
    table([{"Snapshot":label,"Revision":m["revision"],"Cases":m["exceptions"],"Exposure":usd(m["cents"]),
            "Unknown":m["unknown"],"Quarantine":m["quarantine"]} for label,m in [("Before",before),("After",after)]])
    st.text("Source records · " + ", ".join(str(r) for r in result["records"]))
    if result["cleared"]:
        st.text("Cleared · " + ", ".join(result["cleared"]))
    for cid in result["affected"]:
        st.button("Inspect " + cid,key="affected"+cid,on_click=go_case,args=(cid,),type="tertiary")


def workflow(a, case):
    cid, state = case["exception_id"], case["workflow_state"]
    header("Operator follow-up",f"{state.replace('_',' ').title()} · {workflows.ACTOR} · revision {a.revision['revision']}")
    if state == "RESOLVED":
        st.warning("Resolved by operator · still detected. Source evidence continues to determine exposure.")
    entry = a.db.execute("SELECT * FROM disputes WHERE exception_id=?", (cid,)).fetchone()
    if entry:
        st.info(f"Approved {usd(entry['approved_cents'])} · " +
                ("Submission recorded by operator" if entry["submitted_at"] else "No submission recorded") +
                " · recovery unverified")
    if ss.get("acted"):
        st.success(ss.pop("acted"))
    allowed = workflows.options(case,entry)
    choice = st.radio("Choose next step", list(allowed),format_func=ACTIONS.get,horizontal=True,
                      key=f"step-{cid}-{state}")
    st.caption(HELP[choice])
    with st.form(f"act-{cid}-{state}-{choice}"):
        note = st.text_input("Reason or supporting reference",max_chars=1000)
        if st.form_submit_button(ACTIONS[choice],type="primary"):
            try:
                changed = workflows.act(a.db,cid,choice,note,expected_state=state,revision=a.revision["revision"])
            except ValueError as exc:
                st.error(str(exc))
            else:
                ss.acted = "Recorded in audit history." if changed else "Already recorded."
                st.rerun()
    link("View case history",6,"case_history",audit_target=cid,audit_action="")


def editor(a, rules, qid):
    entry = replay.correction(a.db,qid)
    if entry["blocked"]:
        st.info(entry["blocked"])
        return
    field = entry["field"]
    header("Correct and replay", replay.EDITABLE[field])
    left,right = st.columns(2)
    left.text_input("Original · "+field, value=str(entry["original"].get(entry["key"],"")),disabled=True,key="old"+qid)
    value = right.text_input("Corrected · "+field,key="new"+qid,max_chars=128)
    changes = {field:value}
    if not value:
        return
    try:
        edited,item = replay.check(a.db,rules,qid,changes)
    except ValueError as exc:
        st.error(str(exc))
        label = "Record failed attempt"
    else:
        st.success(f"Validation passed · {item.disposition} · {item.record_id}")
        with st.expander("Corrected payload and normalized record"):
            st.json({"corrected":edited,"normalized":item.values})
        label = "Commit replay"
    basis = st.text_input("Correction basis",key="basis"+qid,max_chars=1000)
    if st.button(label,type="primary",key="replay"+qid,disabled=len(basis.strip())<8,
                 help="Include at least eight characters explaining the correction."):
        result = replay.replay(a.db,rules,qid,changes,basis)
        if result["status"] == "FAILED":
            st.warning("Attempt logged. Original remains open.")
            st.text(result["error"])
        else:
            ss.replay_result = result
            ss.pop("focus_quarantine",None)
            st.rerun()


def center(a):
    data = workflows.recovery(a)
    summary = data["summary"]
    header("Recovery position","All currently detected cases · amounts overlap and must not be added")
    cols = st.columns(4)
    for col,label,value in zip(cols,["Detected exposure","Disputable charges","Approved","Submission recorded"],
                               [summary["total_risk_cents"],summary["disputable_charge_cents"],
                                data["approved"],data["submitted"]]):
        col.metric(label,usd(value) if summary["has_quantified"] or label!="Detected exposure" else "Unavailable")
    st.info(f"Verified recovery unavailable · {summary['unknown_count']} unquantified risks · "
            f"{usd(summary['potential_cents'])} potential exposure. Approval and submission do not establish receipt.")
    header("Invoice register","Includes unsupported freight awaiting verification. Submitted amounts are included in approvals.")
    table([{"Invoice":r["invoice"],"Case":r["exception"],"Workflow":r["state"],
            "Detected":usd(r["detected"]),"Approved":usd(r["approved"]) if r["approved"] else "—",
            "Submitted":usd(r["submitted"]) if r["submitted"] else "—","Reference":r["reference"] or "—"}
           for r in data["rows"]])
    escalated, resolved = st.columns(2)
    for col,kind,title in [(escalated,"escalated","Escalated"),(resolved,"resolved","Resolved · still detected")]:
        with col:
            header(f"{title} ({len(data[kind])})")
            for cid in data[kind]:
                st.button(cid,key="rec"+cid,type="tertiary",on_click=go_case,args=(cid,))
    if data["rows"]:
        target = st.selectbox("Investigate invoice case",[r["exception"] for r in data["rows"]])
        st.button("Open in Workbench",on_click=go_case,args=(target,))


def history(a):
    header("Operator events","Newest first · timestamps in UTC · session history may disappear on restart or reset")
    actions = [r[0] for r in a.db.execute("SELECT DISTINCT action FROM audit_log ORDER BY action")]
    left,right = st.columns(2)
    action = left.selectbox("Action",[""]+actions,format_func=lambda v:v or "All actions",key="audit_action")
    target = right.text_input("Target identifier",key="audit_target")
    events = workflows.history(a.db,action,target.strip())
    table([{"Time":stamp(r["event_time_utc"]),"Actor":r["actor_demo_id"],"Action":r["action"],
            "Target":r["source_record_id"] or r["target_id"],"From":r["old_state"],"To":r["new_state"],"Reason":r["notes"],
            "Revision":json.loads(r["metadata_json"]).get("revision")} for r in events],height=min(280,42+34*len(events)))
    if events:
        with st.expander("Event evidence and details"):
            idx = st.selectbox("Event",range(len(events)),format_func=lambda i:
                f"{i+1} · {events[i]['action']} · {events[i]['target_id']}")
            row = events[idx].copy()
            row["metadata"] = json.loads(row.pop("metadata_json"))
            if row["target_type"] == "quarantine":
                original = replay.correction(a.db,row["target_id"])
                row["original"] = original["original"]
                row["original_error"] = original["reason"]
                if row["action"] == "REPLAY":
                    row["corrected"] = json.loads(original["correction_payload"])
            st.json(row)
        st.download_button("Download filtered events",json.dumps(events,indent=2),"audit.json","application/json")
    header("Reconciliation history","Aggregate revisions only · operator state changes do not recalculate exposure")
    table([{"Revision":r["revision"],"Trigger":r["trigger_name"],"Cutoff UTC":stamp(r["cutoff"]),
            "Computed UTC":stamp(r["computed_at"]),"Cases":r["exception_count"],"Exposure":usd(r["total_cents"]),
            "Change":usd(r["delta_cents"]) if r["delta_cents"] is not None else "—"}
           for r in a.db.execute("SELECT * FROM revisions ORDER BY revision DESC")],height="auto")


def lab(a,rules,switch):
    header("Test a source failure","Isolated baseline · scenarios accumulate here only · repeating a scenario reuses its file")
    if ss.workspace != "Simulation":
        st.button("Open simulation workspace",type="primary",on_click=switch,args=("Simulation",7))
        return
    advanced = datetime.fromisoformat(a.revision["cutoff"]) != rules.as_of
    name = st.selectbox("Scenario", list(simulation.SCENARIOS)+["Stale receipts"])
    if name=="Stale receipts" or advanced:
        st.info(f"Prediction · advancing {rules.receipt_hours+1} hours without new files crosses the "
                f"{rules.receipt_hours} h receipt threshold. Shipment eligibility may also change. "
                "Restore the baseline clock to run other scenarios.")
        if st.button("Restore baseline clock" if advanced else "Advance simulation clock"):
            revision = simulation.receipt_clock(a.db,rules,not advanced)
            ss.Simulation_cutoff = datetime.fromisoformat(revision["cutoff"])
            ss.pop("sim_result",None)
            st.rerun()
        if advanced:
            for item in open_items(a.db):
                if item["type"]=="FEED_STALE":
                    st.text(item["scope"]+" · "+item["detail"])
                    with st.expander("Escalation · "+item["scope"]):
                        st.code(incident_draft(item),language=None,wrap_lines=True)
            link("Inspect receipt evidence and drafts",3,"lab_incidents",hub_section="Incidents")
            st.caption("This is a simulated receipt gap. Actual API availability is unknown.")
        return
    source,payload = simulation.scenario(name,rules.as_of)
    st.info("Prediction · " + simulation.SCENARIOS[name])
    left,right = st.columns([1,1.15])
    with left:
        header("Incoming "+source,"Simulated receipt at the default reporting cutoff")
        if st.button("Run simulation",type="primary"):
            ss.sim_result = simulation.simulate(a.db,rules,name)
            st.rerun()
        st.json(payload if isinstance(payload,list) else [payload])
    with right:
        result = ss.get("sim_result")
        if result and result["scenario"] == name:
            header("Observed result","Repeat · original counts shown, no new rows" if result["repeated"] else "Committed to simulation only")
            st.text(f"Accepted {result['accepted']} · Duplicate {result['duplicates']} · Quarantined {result['quarantined']}")
            compare(result)
            if name=="Quarantine surge":
                for item in open_items(a.db):
                    if item["type"]=="QUARANTINE_BACKLOG":
                        st.code(incident_draft(item),language=None,wrap_lines=True)
            if result["quarantined"] and any(q["id"] == result["batch"]+":1" for q in a.snapshot["quarantine"]):
                link("Inspect rejection",3,"lab_quality",hub_section="Quality",focus_quarantine=result["batch"]+":1")
        else:
            st.caption("Run this scenario to compare revisions and inspect the affected evidence.")
