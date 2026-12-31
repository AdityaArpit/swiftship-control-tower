"""Executive decision view and downloads."""

import streamlit as st
import plotly.graph_objects as go
from .overview import carrier_chart
from src.reports import snapshot, exports, opportunity
from src.executive_pdf import executive_pdf
from .shared import header, link, amount, table, usd, TYPES


DOWNLOADS = {
    "financial.csv":("Financial exposure","Primary financial components"),
    "exceptions.csv":("Exception register","Case status and shared allocations"),
    "carriers.csv":("Carrier performance","SLA performance and exposure"),
    "quarantine.csv":("Quarantine records","Open rejections and reasons"),
    "audit.json":("Audit history","All cutoffs, excluding notes"),
    "executive.json":("Executive snapshot","Scoped summary and priorities"),
}


def reports(a,rules,scope,switch):
    report = snapshot(a,scope,st.session_state.workspace)
    s,ledger = report["summary"],report["recovery"]
    if not a.snapshot["batches"]:
        header("No records at this cutoff","Import synthetic files or open the demo at its default cutoff.")
        with st.container(horizontal=True):
            st.button("Import Data",on_click=switch,args=("Custom",3))
            def explore():
                st.session_state.pop("Demo_cutoff",None)
                switch("Demo")
            st.button("Explore Demo",type="primary",on_click=explore)
        return
    with st.container(key="reporttop"):
        with st.container(horizontal=True,horizontal_alignment="distribute",vertical_alignment="center"):
            header("Executive summary",f"{report['workspace']} · Revision {report['revision']} · USD")
            st.download_button("Executive PDF",executive_pdf(report),"executive.pdf","application/pdf",
                               icon=":material/download:",on_click="ignore")
        sla = s["sla"]
        for col,(label,value) in zip(st.columns(4),[("Detected exposure",amount(s)),("Exceptions",s["exception_count"]),
                ("Unquantified",s["unknown_count"]),("SLA breaches",f"{sla['numerator']} / {sla['denominator']}"
                 if sla["denominator"] else "Unavailable")]):
            col.metric(label,value)
        header("",f"Approved {usd(ledger['approved'])}  ·  Submission recorded {usd(ledger['submitted'])}  ·  Verified recovery unavailable")
    left,right = st.columns(2)
    with left.container(key="breakdown"):
        header("Exposure composition","Unique allocations · unquantified cases excluded")
        labels = ["Disputable billing","Assumed penalties","Potential exposure"]
        values = [s[k+"_cents"] for k in ("disputable_charge","incurred_penalty","potential")]
        if any(values):
            fig = go.Figure(go.Pie(labels=labels,values=values,hole=.72,sort=False,textinfo="none",
                marker=dict(colors=["#141816","#426B53","#bfcebf"],line=dict(color="white",width=4)),
                customdata=[usd(v) for v in values],hovertemplate="%{label}<br>%{customdata} · %{percent}<extra></extra>"))
            fig.update_layout(height=170,margin=dict(l=0,r=0,t=0,b=0),showlegend=False,
                              annotations=[dict(text=amount(s),showarrow=False,font_size=18)])
            st.plotly_chart(fig,theme=None,config={"displayModeBar":False})
        for col,label,v in zip(st.columns(3),labels,values):
            col.html(f'<div class="note">{label}</div><strong>{usd(v)}</strong>')
    with right.container(key="sla"):
        header("Carrier performance","SLA breaches among eligible orders")
        carrier_chart(report["carriers"],s,rules)
    st.caption(report["policy"])
    header("Priority actions","Ranked by allocated exposure · review unquantified risks separately")
    table([{"Action":x["title"],"Impact":amount(x),"Owner":x["owner"],"Next step":x["next_step"]}
           for x in report["actions"]])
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
    with st.container(key="downloads"):
        header("Download center","CSV amounts use USD cents. Sum allocated_cents only. Blank amounts are unknown.")
        for name,data in exports(a,report).items():
            title,detail = DOWNLOADS[name]
            fmt = name.split(".")[-1].upper()
            with st.container(horizontal=True,vertical_alignment="center",horizontal_alignment="distribute"):
                st.html(f'<div class="step"><i>{fmt}</i><div><strong>{title}</strong><p>{detail}</p></div></div>')
                st.download_button("Download "+title.lower(),data,name,
                                   "text/csv" if fmt=="CSV" else "application/json",
                                   icon=":material/download:",on_click="ignore")
