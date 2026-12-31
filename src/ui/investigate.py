"""Case investigation, shipment timelines and review-only correspondence."""

from html import escape
from urllib.parse import quote

import streamlit as st

from src.communications import TEMPLATES, draft, quality_draft, incident_draft
from src.incidents import open_items, quality
from src.diagnosis import diagnosis, usd
from .shared import TYPES, header, link, queue, stamp, change
from .recovery import workflow

ss = st.session_state


def block(col, title, *lines):
    details = "<br>".join(escape(str(line)) for line in lines)
    col.html(f'<div class="evidence"><b>{escape(title)}</b>{details}</div>')


def evidence(group, rules):
    order, state = group["order"], group["state"]
    erp, tracking, billing = st.columns(3)
    with erp:
        header("ERP order", "Commitment and contract")
        if order:
            block(erp,order["order_id"], order["customer_name"], order["customer_tier"],
                  rules.carriers[order["carrier_code"]],order["shipment_id"],order["order_status"])
            block(erp,"Promised · UTC",stamp(order["promised_at"]),
                  "Delivered · " + stamp(state["actual_delivery"]))
            block(erp,"Contract " + usd(order["contracted_rate_cents"]),
                  f"{order['original_rate']} {order['rate_currency']} × {order['rate_fx']}",
                  "Order value " + usd(order["order_value_cents"]))
        else:
            st.warning("ERP evidence unavailable. No matching order.")
    with tracking:
        header("Tracking", "Occurrence and receipt · UTC")
        if state["status"] == "Uncertain":
            st.warning("Contradictory evidence. Delivery uncertain.")
        if not group["tracking"]:
            st.caption("Tracking unavailable. A stall cannot be established.")
        for event in group["tracking"]:
            block(tracking,event["status"]+" · "+event["event_id"],stamp(event["occurred_at"]),
                  "Received "+stamp(event["received_at"]),event["carrier_code"])
    with billing:
        header("Billing", "Freight, claims and credits")
        if not group["invoices"]:
            st.caption("Billing evidence unavailable.")
        for bill in group["invoices"]:
            block(billing,bill["invoice_id"]+" · "+usd(bill["amount_cents"]),bill["charge_type"]+" · "+bill["billing_status"],
                  stamp(bill["issued_at"])+" UTC",f"{bill['currency']} · source {bill['original_amount']} × {bill['fx']}",
                  bill["shipment_id"]+" · "+bill["carrier_code"])


def calculation(c):
    calc = c["calculation"]
    st.text(f"Linked {usd(c['amount_cents'])}   /   Allocated {usd(c['allocated_cents'])}   /   "
            f"{c['component_class'].replace('_',' ').title()}")
    if len(calc["associated"]) > 1:
        st.info("The same order is overdue and stalled. Only the SLA case contributes its one-time penalty. "
                "The stall links to it without adding another charge.")
    if c["amount_cents"] is None:
        st.warning("Unquantified. There is no independent verified charge or penalty for this finding.")
    elif "tier_rate" in calc:
        st.text(f"{usd(calc['order_value_cents'])} × {calc['tier_rate']} = {usd(c['amount_cents'])} "
                "(nearest cent, half up)")
    elif c["subtype"] == "ABOVE_RATE":
        st.text(f"{usd(calc['amount_cents'])} − {usd(calc['contracted_rate_cents'])} = "
                f"{usd(calc['difference_cents'])}, above {usd(calc['tolerance_cents'])} tolerance.")
    else:
        st.text(f"Full freight charge · {usd(calc['amount_cents'])} · {calc['reason']}")
    with st.expander("Calculation inputs and evidence references"):
        st.json(calc)


def select_case(rows, label, key, preferred):
    ids = [c["exception_id"] for c in rows]
    return st.selectbox(label, ids, index=ids.index(preferred) if preferred in ids else 0, key=key)


def workbench(a, scope, rules):
    rows = a.exceptions(scope)
    if ss.get("action"):
        rows = [c for c in rows if c["action"] == ss.action]
        st.button("Clear action group", on_click=lambda: ss.update(action=None, case_id=None))
    left,right = st.columns([2,1])
    search = left.text_input("Find order, event, invoice or exception", key="search",placeholder="Enter an identifier")
    sort = right.selectbox("Sort by",["Exposure · highest first","Order ID","Unknown impact first"])
    if search.strip():
        def match(c):
            group = a.shipment(c["order_id"])
            ids = [c["exception_id"], c["order_id"],c["facts"]["record"]]
            ids += [e["event_id"] for e in group["tracking"]] + [b["invoice_id"] for b in group["invoices"]]
            return any(search.strip().casefold() in v.casefold() for v in ids)
        rows = list(filter(match,rows))
    if sort == "Order ID":
        rows.sort(key=lambda c:c["order_id"])
    if sort == "Unknown impact first":
        rows.sort(key=lambda c:c["allocated_cents"] is not None)
    queue(rows,"workqueue")
    if not rows:
        return
    if ss.get("case_id") in [r["exception_id"] for r in rows]:
        ss.case_picker = ss.case_id
    ss.case_id = None
    cid = select_case(rows,"Investigate exception","case_picker",None)
    bundle = a.evidence(cid)
    c = bundle["case"]
    with st.container(key="detail"):
        with st.container(horizontal=True,horizontal_alignment="distribute",vertical_alignment="center"):
            header(TYPES[c["type"]]+" · "+usd(c["allocated_cents"]), c["suggested_owner"]+" · "+c["suggested_action"])
            st.button("Review Email Draft",type="primary",icon=":material/mail:",on_click=change,
                      kwargs=dict(page=4,draft_id=cid))
        st.text(c["facts"]["reason"])
        with st.expander("Read full diagnosis"):
            st.text(diagnosis(bundle))
        calculation(c)
        workflow(a,c)
        link("Ask about this case",8,"ask_case",question="Explain "+cid)
        evidence(bundle,rules)
        with st.expander("Original raw evidence"):
            st.json(bundle["raw"])
        x,y = st.columns(2)
        with x:
            if bundle["order"]:
                link("Inspect shipment",2,"shipment_link",order=c["order_id"])
        with y:
            if c["type"] in TEMPLATES:
                link("Review communication",4,"message_link",draft_id=cid)


def shipments(a, rules):
    header("Shipment history","All visible ERP orders · search by order ID · all times UTC")
    ids = sorted(k for k,g in a.snapshot["shipments"].items() if g["order"])
    if not ids:
        st.info("No ERP orders available at this cutoff.")
        return
    oid = st.selectbox("Order ID",ids,index=ids.index(ss.order) if ss.get("order") in ids else 0,key="ship_picker")
    ss.order = oid
    group = a.shipment(oid)
    state = group["state"]
    tags = [state["status"]]
    if state["breached"]:
        tags.append("Late" if state["actual_delivery"] else "Overdue")
    if state["stalled"]:
        tags.append("Stalled")
    with st.container(key="detail"):
        header(oid+" · "+" / ".join(tags))
        evidence(group,rules)
    related = [c for c in a.exceptions() if c["order_id"] == oid]
    header("Related exceptions")
    if not related:
        st.caption("No detected exceptions for this order.")
    for c in related:
        with st.expander(c["exception_id"]+" · "+usd(c["allocated_cents"])):
            calculation(c)
            st.text(c["facts"]["reason"])


def composer(message, mode, identity, revision):
    envelope,body = message.split("\n\n",1)
    recipient,subject,cutoff = envelope.split("\n",2)
    header(mode+" · "+identity,recipient.removeprefix("To: ").replace(" · placeholder","")+"  /  "+cutoff)
    st.text(subject)
    if mode=="Customer update":
        st.caption("Customer-facing · keep freight prices, penalties and internal notes out of the message.")
    key = f"letter-{ss[ss.workspace+'_path'].stem}-{revision}-{mode}-{identity}"
    with st.form(key):
        edited = st.text_area("Email body",body,height=210)
        st.form_submit_button("Apply edits",icon=":material/check:")
    output = envelope+"\n\n"+edited
    st.caption("Apply edits before copying or downloading. Verify the recipient in your email client. Nothing is sent.")
    with st.container(horizontal=True,vertical_alignment="center"):
        st.download_button("Download draft",output,"swiftship-draft.txt","text/plain",
                           type="primary",icon=":material/download:",on_click="ignore")
        content = cutoff+"\n\n"+edited
        url = "mailto:?subject="+quote(subject.removeprefix("Subject: "),safe="")+"&body="+quote(
            content.replace("\r\n","\n").replace("\n","\r\n"),safe="")
        if len(url)<=1900:
            st.html(f'<a class="handoff" href="{escape(url)}">Open email client ↗</a>')
        else:
            st.caption("Long message · use the copy or download option.")
    with st.expander("Copy reviewed email"):
        st.code(output,language=None,wrap_lines=True)


def communications(a):
    header("Email draft center", "Select a recipient group and record. Drafts are available before approval. Edits last while this draft is open.")
    rows = [c for c in a.exceptions() if c["type"] in TEMPLATES]
    labels = ["Carrier dispute","Customer update","Carrier operations","Data correction","Rejected input","Incident"]
    selected = a.cases.get(ss.get("draft_id"),{})
    default = {"SLA_BREACH":1,"STALLED_SHIPMENT":1,"ORPHAN_CONFLICT":3}.get(selected.get("type"),0)
    mode = st.radio("Template",labels,index=default,horizontal=True)
    if mode in labels[4:]:
        issues = quality(a) if mode==labels[4] else open_items(a.db)
        if not issues:
            st.info("No current issues of this kind.")
            return
        index = st.selectbox("Select issue",range(len(issues)),format_func=lambda i:
            f"{i+1} · {issues[i].get('record') or issues[i].get('source','')} "
            f"{issues[i].get('code') or issues[i]['id']}")
        message = quality_draft(issues[index],a.revision["cutoff"]) if mode==labels[4] else incident_draft(issues[index])
        with st.container(key="letter"):
            composer(message,mode,issues[index]["id"],a.revision["revision"])
        return
    types = {labels[0]:("BILLING_OVERCHARGE",),labels[3]:("ORPHAN_CONFLICT",)}
    rows = [c for c in rows if c["type"] in types.get(mode,("SLA_BREACH","STALLED_SHIPMENT"))]
    if not rows:
        st.info("No eligible cases for this template.")
        return
    ids = [r["exception_id"] for r in rows]
    cid = st.selectbox("Case to review",ids,index=ids.index(ss.draft_id) if ss.get("draft_id") in ids else 0,
                       format_func=lambda i:i+" · "+a.cases[i]["order_id"]+" · "+a.cases[i]["facts"]["reason"],
                       key="draft-"+mode)
    bundle = a.evidence(cid)
    with st.container(key="letter"):
        composer(draft(bundle,carrier=mode==labels[2]),mode,cid,a.revision["revision"])
        with st.expander("Verify source facts"):
            st.text(diagnosis(bundle))
            calculation(bundle["case"])
