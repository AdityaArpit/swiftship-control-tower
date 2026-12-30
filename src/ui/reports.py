"""Executive decision view and downloads."""

import streamlit as st
from src.reports import snapshot, exports, opportunity
from src.executive_pdf import executive_pdf
from .shared import header, link, amount, table, usd, TYPES


def reports(a,rules,scope):
    report = snapshot(a,scope,st.session_state.workspace)
    s,ledger = report["summary"],report["recovery"]
    header("Executive summary",f"Revision {report['revision']} · {report['policy']}")
    if not a.snapshot["batches"]:
        st.info("No source batches at this cutoff. Financial and service performance unavailable.")
    cols = st.columns(4)
    sla = s["sla"]
    exposure = amount(s) if a.snapshot["batches"] else "Unavailable"
    for col,(label,value) in zip(cols,[("Detected exposure",exposure),("Exceptions",s["exception_count"]),
            ("Unquantified",s["unknown_count"]),("SLA breaches",f"{sla['numerator']} / {sla['denominator']}"
             if sla["denominator"] else "Unavailable")]):
        col.metric(label,value)
    st.caption(f"Disputable {usd(s['disputable_charge_cents'])} · Assumed incurred {usd(s['incurred_penalty_cents'])}"
               f" · Potential {usd(s['potential_cents'])} · Approved {usd(ledger['approved'])} · "
               f"Submission recorded {usd(ledger['submitted'])} · Verified recovery unavailable")
    header("Priority actions","Ranked by allocated exposure · review unquantified risks separately")
    table([{"Action":x["title"],"Impact":amount(x),"Owner":x["owner"],"Next step":x["next_step"]}
           for x in report["actions"]])
    header("Carrier performance","SLA rate uses eligible orders only")
    table([{"Carrier":rules.carriers.get(c["carrier"],c["carrier"]),"Orders":c["orders"],"Eligible":c["eligible"],
            "Breaches":c["breaches"],"Rate":c["breach_percent"]+"%" if c["breach_percent"] else "—",
            "Cases":c["cases"],"Unknown":c["unknown"],"Exposure":usd(c["allocated_cents"])}
           for c in report["carriers"]])
    header("Exception breakdown",f"{s['open_count']} open · {len(ledger['escalated'])} escalated · "
           f"{len(ledger['resolved'])} resolved")
    table([{"Category":TYPES[k],"Cases":v["exception_count"],"Unknown":v["unknown_count"],"Exposure":amount(v)}
           for k,v in s["by_type"].items()])
    header("Data quality",f"{s['quarantine_open_count']} open rows · {s['failed_files']} failed files · "
           f"{len(report['incidents'])} workspace incidents")
    table([{"Incident":i["id"],"Severity":i["severity"],"Owner":i["owner"],"Next step":i["next_step"]}
           for i in report["incidents"]])
    link("Inspect incidents",3,"report_monitor",hub_section="Incidents")
    if s["has_quantified"]:
        with st.expander("Model a reduction in exposure"):
            st.caption("Hypothetical opportunity only. No recovery or guaranteed savings. "
                       "Each percentage applies once to its allocated category. Unknown amounts are excluded.")
            rates = [col.slider(label,0,100,0,format="%d%%") for col,label in zip(st.columns(3),
                     ("Disputable charges","Assumed penalties","Potential exposure"))]
            st.metric("Hypothetical opportunity",usd(opportunity(s,*rates)))
    header("Download reports","USD cents · sum allocated_cents only · blank amounts are unknown. "
           "Financial CSV lists primary components. Audit omits notes and payloads.")
    files = exports(a,report)
    st.download_button("Executive PDF",executive_pdf(report),"executive.pdf","application/pdf",
                       type="primary",icon=":material/download:",on_click="ignore")
    cols = st.columns(3)
    for i,(name,data) in enumerate(files.items()):
        cols[i%3].download_button(name,data,name,"text/csv" if name.endswith("csv") else "application/json",
                                  icon=":material/download:",width="stretch",on_click="ignore")
