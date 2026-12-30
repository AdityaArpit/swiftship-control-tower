"""Executive overview. Chart coordinates are display-only."""

from datetime import datetime, timedelta
import plotly.graph_objects as go
import streamlit as st

from src.diagnosis import usd
from .shared import TYPES, amount, header, link, queue, table
from .hub import health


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
    header("Exposure breakdown", "Allocated USD · hover for case counts")
    options = {"Carrier": "by_carrier_code", "Category": "by_type", "Tier": "by_tier"}
    dimension = st.segmented_control("Group by", list(options), default="Carrier", label_visibility="collapsed")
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
                            textposition="outside", textfont=dict(size=14,color="#0F1D34"),
                            marker_color=["#50869C"]*(len(rows)-1)+["#087A73"],
                            customdata=hints, hovertemplate="%{y} · %{text}<br>%{customdata}<extra></extra>"))
    plot.update_layout(height=191, margin=dict(l=0,r=6,t=0,b=0), plot_bgcolor="white", paper_bgcolor="white",
                       font=dict(size=13,color="#243954"), xaxis=dict(visible=False, range=[0,max(values+[1])*1.42],
                       fixedrange=True), yaxis=dict(automargin=True, fixedrange=True,showgrid=False,ticklabelstandoff=8))
    st.plotly_chart(plot, config={"displayModeBar":False}, theme=None)


def overview(a, scope, rules):
    s = a.summary(scope)
    if not a.snapshot["batches"]:
        st.subheader("No shipment data loaded")
        st.info("No source batches are visible at this cutoff. The demo files arrive at the default cutoff. "
                "Choose a later cutoff or import synthetic files in Data Hub.")
        link("Open Data Hub", 3, "emptyhub")
        return
    sla = s["sla"]
    cols = st.columns(4)
    tile(cols[0], "Financial exposure", amount(s) if s["visible_orders"] or s["exception_count"] else "N/A",
         f"{s['unknown_count']} unquantified risks","all")
    tile(cols[1], "SLA breach rate", sla["percent"]+"%" if sla["percent"] else "N/A",
         f"{sla['numerator']} of {sla['denominator']} eligible","SLA_BREACH")
    tile(cols[2], "Billing overcharges", usd(s["identified_overcharge_cents"]) if a.snapshot["counts"]["invoices"]
         else "N/A", "Disputable charges","BILLING_OVERCHARGE")
    tile(cols[3], "Open quarantine", s["quarantine_open_count"], "Unresolved source rows",
         "quality")
    st.html(f"""<div class="summaryline"><span><b>{s['open_count']}</b> open exceptions</span>
        <span><b>{s['stalled_count']}</b> stalled</span><span>Incurred <b>{usd(s['incurred_penalty_cents'])}</b></span>
        <span>Potential <b>{usd(s['potential_cents'])}</b></span><span>Verified recovery <b>N/A</b></span></div>""")
    if not all(a.snapshot["counts"].values()):
        st.warning("Incomplete inputs. Findings reflect available evidence only. Check source coverage in Data Hub.")
    receipts = a.db.execute("""SELECT f.carrier_code, max(f.received_at) FROM feed_receipts f
        JOIN ingestion_batches b USING(batch_id) WHERE b.source='tracking' AND f.received_at<=?
        GROUP BY f.carrier_code""",(s["cutoff"],)).fetchall()
    stale = [rules.carriers[r[0]] for r in receipts if datetime.fromisoformat(s["cutoff"]) -
             datetime.fromisoformat(r[1]) > timedelta(hours=rules.receipt_hours)]
    if stale:
        st.warning("Stale synthetic tracking receipts for " + ", ".join(stale) +
                   ". Delivery evidence may be incomplete. This does not establish a live outage.")
    if not s["exception_count"]:
        st.info("No detected exceptions match this scope.")
    left,right = st.columns([1.05,1])
    with left.container(key="breakdown"):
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
    st.caption("Gross synthetic exposure only. SLA uses carrier and tier. Quarantine uses carrier only. "
               "Category filters apply to allocated financials and cases. Shared amounts count once.")
    with st.container(key="caselist"):
        header("Priority exceptions", "Select a row to investigate · highest allocated exposure first")
        rows = a.exceptions(scope)
        queue(rows[:3],"priority")
        link("Open exception queue",1,"openqueue",case_id=None,action=None,search="")
    with st.container(key="sla"):
        header("SLA by customer tier")
        table([{"Tier":k,"Breaches":v["numerator"],"Eligible":v["denominator"],
                "Breach rate":v["percent"]+"%" if v["percent"] else "N/A"} for k,v in s["sla_by_tier"].items()])
    health(a, rules)
    link("Inspect quarantine and imports",3,"quality",hub_section="Quality")
