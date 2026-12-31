"""Executive overview. Chart coordinates are display-only."""

from html import escape
from src.incidents import open_items, coverage
from src.reports import snapshot
import plotly.graph_objects as go
import streamlit as st

from src.diagnosis import usd
from .shared import TYPES, amount, header, link, table, change
from .shared import SOURCES


def drill(target):
    ss = st.session_state
    ss.update(page=3 if target == "quality" else 1, case_id=None, action=None, search="")
    if target == "quality":
        ss.hub_section = "Quality"
    elif target != "all":
        ss.pick_category = ss.category = target


def tile(col, label, value, detail, target):
    with col.container(key="kpi_"+target, gap=None):
        st.button(label, type="tertiary", icon=":material/north_east:", icon_position="right",
                  on_click=drill, args=(target,))
        st.html(f'<div class="tile"><b>{value}</b><div class="note">{detail}</div></div>')


def chart(summary, rules):
    label, grouping = st.columns([1,1.05],vertical_alignment="center")
    with label:
        header("Exposure breakdown", "Allocated USD by group")
    options = {"Carrier": "by_carrier_code", "Category": "by_type", "Tier": "by_tier"}
    dimension = grouping.segmented_control("Group by", list(options), default="Carrier", label_visibility="collapsed")
    groups = summary[options[dimension or "Carrier"]]
    labels = {**rules.carriers, **TYPES}
    rows = sorted(groups.items(), key=lambda item: item[1]["total_risk_cents"])
    if not rows:
        st.caption("No matching financial components.")
        return
    names = [labels.get(k,k) for k,_ in rows]
    values = [v["total_risk_cents"] for _,v in rows]
    text = [amount(v) for _,v in rows]
    hints = [f"{v['exception_count']} cases · {v['unknown_count']} unknown" for _,v in rows]
    plot = go.Figure(go.Bar(x=values, y=names, orientation="h", width=.48, text=text,
                            textposition="outside", textfont=dict(size=14,color="#141816"),
                            marker_color=["#cdd6cb"]*(len(rows)-1)+["#426b53"],
                            customdata=hints, hovertemplate="%{y} · %{text}<br>%{customdata}<extra></extra>"))
    plot.update_layout(height=208,margin=dict(l=0,r=12,t=0,b=0),barcornerradius=10,
                       plot_bgcolor="white",paper_bgcolor="white",hoverlabel=dict(bgcolor="#141816",font_color="white"),
                       font=dict(size=13,color="#303b34",family="Inter, sans-serif"),
                       xaxis=dict(showticklabels=False,gridcolor="#eef0ec",zeroline=False,range=[0,max(values+[1])*1.55],
                       fixedrange=True),yaxis=dict(automargin=True,fixedrange=True,showgrid=False,ticklabelstandoff=9))
    st.plotly_chart(plot, config={"displayModeBar":False}, theme=None)


def carrier_chart(performance,s,rules):
    rates = [v for v in performance if v["eligible"]]
    if rates:
        chart_rates = go.Figure(go.Bar(
            x=[rules.carriers.get(v["carrier"],v["carrier"]) for v in rates],
            y=[float(v["breach_percent"]) for v in rates],width=.48,
            marker_color="#426b53",text=[v["breach_percent"]+"%" for v in rates],
            customdata=[f"{v['breaches']} of {v['eligible']} eligible" for v in rates],
            textposition="outside",hovertemplate="%{x} · %{text}<br>%{customdata}<extra></extra>"))
        chart_rates.update_layout(height=176,margin=dict(l=0,r=0,t=12,b=0),barcornerradius=9,
            plot_bgcolor="white",paper_bgcolor="white",font=dict(size=12,color="#303b34",family="Inter, sans-serif"),
            xaxis=dict(fixedrange=True,automargin=True),yaxis=dict(fixedrange=True,gridcolor="#eceDE9",
            showticklabels=False,range=[0,max([1,*chart_rates.data[0].y])*1.28]))
        st.plotly_chart(chart_rates,config={"displayModeBar":False},theme=None)
    else:
        st.caption("No eligible orders in this scope.")
    with st.expander("SLA by customer tier"):
        table([{"Tier":k,"Breaches":v["numerator"],"Eligible":v["denominator"],
                "Breach rate":v["percent"]+"%" if v["percent"] else "N/A"} for k,v in s["sla_by_tier"].items()])


def overview(a, scope, rules):
    s = a.summary(scope)
    if not a.snapshot["batches"]:
        st.subheader("No shipment data loaded")
        st.info("No source batches are visible at this cutoff. The demo files arrive at the default cutoff. "
                "Choose a later cutoff or import synthetic files in Data Hub.")
        link("Open Data Hub", 3, "emptyhub")
        return
    sla = s["sla"]
    cols = st.columns([1.23,1,1,1])
    tile(cols[0], "Financial exposure", amount(s) if s["visible_orders"] or s["exception_count"] else "N/A",
         f"{s['exception_count']} exceptions · {s['unknown_count']} unquantified","all")
    tile(cols[1], "SLA breach rate", sla["percent"]+"%" if sla["percent"] else "N/A",
         f"{sla['numerator']} of {sla['denominator']} eligible","SLA_BREACH")
    tile(cols[2], "Billing overcharges", usd(s["identified_overcharge_cents"]) if a.snapshot["counts"]["invoices"]
         else "N/A", "Disputable charges","BILLING_OVERCHARGE")
    tile(cols[3], "Open quarantine", s["quarantine_open_count"], "Unresolved source rows",
         "quality")
    st.html(f"""<div class="summaryline"><span><b>{s['open_count']}</b> open exceptions</span>
        <span><b>{s['stalled_count']}</b> stalled</span><span>Assumed penalties <b>{usd(s['incurred_penalty_cents'])}</b></span>
        <span>Potential <b>{usd(s['potential_cents'])}</b></span><span>Verified recovery <b>N/A</b></span></div>""")
    if not all(a.snapshot["counts"].values()):
        st.warning("Incomplete inputs. Findings reflect available evidence only. Check source coverage in Data Hub.")
    active = open_items(a.db)
    stale = [rules.carriers.get(i["scope"],i["scope"]) for i in active if i["type"]=="FEED_STALE"]
    if stale:
        st.warning("Stale synthetic receipts for " + ", ".join(stale) +
                   ". Delivery evidence may be incomplete. This does not establish a live outage.")
    if not s["exception_count"]:
        st.info("No detected exceptions match this scope.")
    left,right = st.columns([1.05,1])
    with left.container(key="breakdown",gap="xsmall"):
        chart(s,rules)
    with right.container(key="fixes", gap="xxsmall"):
        header("Priority actions", "Ranked by unique financial exposure")
        for i, action in enumerate(a.top_actions(scope),1):
            st.html(f"""<div class="rank"><i>{i}</i><strong>{action['title']}</strong>
                <b>{amount(action)}</b></div>""")
            link(f"{action['owner']} · {action['exception_count']} cases",1,"fix"+str(i),
                 action=action["action"], case_id=None,search="")
        if not s["exception_count"]:
            st.caption("No actions to rank.")
    with st.container(key="caselist",gap="small"):
        header("Priority investigations", "Highest allocated exposure first")
        for i,c in enumerate(a.exceptions(scope)[:3]):
            identity = c["facts"]["record"]
            caption = " · ".join(dict.fromkeys([identity,c["order_id"],rules.carriers.get(c["carrier_code"],"Unknown carrier")]))
            with st.container(key=f"investigation{i}",horizontal=True,horizontal_alignment="distribute",
                              vertical_alignment="center"):
                st.html(f'<div class="case"><strong>{escape(caption)}</strong>'
                        f'<div class="note">{escape(c["facts"]["reason"])}</div></div>')
                with st.container(horizontal=True,width="content",vertical_alignment="center"):
                    st.html(f'<b>{usd(c["allocated_cents"])}</b>')
                    st.button("Investigate",icon=":material/arrow_forward:",icon_position="right",
                              key=f"inspect{i}",on_click=change,
                              kwargs=dict(page=1,case_id=c["exception_id"],action=None,search=""))
        link("Open exception queue",1,"openqueue",case_id=None,action=None,search="")
    left,right = st.columns([1.05,1])
    with left.container(key="sla"):
        header("Carrier performance","SLA breaches among eligible orders · carrier and tier filters")
        performance = snapshot(a,scope,st.session_state.workspace)["carriers"]
        carrier_chart(performance,s,rules)
    with right.container(key="sources"):
        header("Source health","Workspace receipts · file evidence only")
        for f in coverage(a.db,rules,a.revision["cutoff"]):
            key = f["scope"]
            if key in SOURCES:
                st.html(f'<div class="source"><strong>{SOURCES[key]}</strong><span>{a.snapshot["counts"][key]} records</span><b>{f["state"]}</b></div>')
        with st.container(horizontal=True):
            link(f"Inspect {len(active)} open incident{'s' if len(active)!=1 else ''}",3,"monitor",hub_section="Incidents")
            link("Review imports",3,"quality",hub_section="Import")
    st.caption("SLA uses carrier and tier. Quarantine uses carrier only. Category filters apply to financials "
               "and cases. Shared amounts count once. Incurred penalties use the synthetic contract.")
