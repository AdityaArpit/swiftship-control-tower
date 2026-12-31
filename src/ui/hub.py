"""Synthetic file intake, provenance and unresolved quality evidence."""

import streamlit as st

from src.config import ROOT
from src.ingestion.pipeline import preview
from src.ingestion.validation import describe
from src.reconciliation.engine import import_and_reconcile
from .shared import SOURCES, header, stamp, table, usd
from .recovery import editor, compare
from src import incidents, communications


def health(a, rules):
    header("Source coverage","Synthetic batch receipts · shipment scan age is separate · no live API monitoring")
    table([{"Source":SOURCES[f["scope"]],"Last successful receipt · UTC":stamp(f["last"]),
            "Visible records":a.snapshot["counts"][f["scope"]],"Receipt":f["state"]}
           for f in incidents.coverage(a.db,rules,a.revision["cutoff"]) if f["scope"] in SOURCES])


def intake(a, rules, cutoff, switch):
    if st.session_state.workspace=="Custom":
        feeds = {f["scope"]:f["last"] for f in incidents.coverage(a.db,rules,a.revision["cutoff"])}
        missing = [name for source,name in SOURCES.items() if not feeds[source]]
        header("Import progress",f"{3-len(missing)} of 3 sources with accepted records at this cutoff")
        for col,(source,name) in zip(st.columns(3),SOURCES.items()):
            col.badge(name+" · "+("Imported" if feeds[source] else "Needed"),color="green" if feeds[source] else "gray")
        if missing:
            st.caption("Select and commit the remaining sources below · "+", ".join(missing))
        else:
            st.button("View Results",type="primary",on_click=switch,args=("Custom",0))
    header("Guided import","Select a source, validate a file, then commit the reviewed rows.")
    source = st.radio("Source",list(SOURCES),format_func=SOURCES.get,horizontal=True)
    spec = describe(source)
    ext = "json" if source == "tracking" else "csv"
    name = f"{source}.{ext}"
    with st.expander("File schema and column aliases"):
        st.text("Required · "+", ".join(spec["required"]))
        st.text("Optional · "+", ".join(spec["optional"]))
        st.json(spec["aliases"])
        st.caption("UTF-8. JSON array or records wrapper. Slash dates use DD/MM/YYYY. "
                   "Use ISO timestamps, USD/EUR/GBP/INR and carrier codes C01–C04. "
                   "Cancelled orders require cancelled_at.")
    with st.container(horizontal=True):
        for folder,label in [("raw","Demo sample"),("clean","Clean sample")]:
            st.download_button(label,(ROOT / "data" / folder / name).read_bytes(),file_name=name,
                               key=folder+source,icon=":material/download:")
    if st.session_state.workspace != "Custom":
        st.info("Demo files stay separate. Open the custom synthetic workspace to preview and import files.")
        st.button("Open custom imports",on_click=switch,args=("Custom",3),type="primary")
        return
    if st.session_state.get("notice"):
        st.success(st.session_state.pop("notice"))
    upload = st.file_uploader("Synthetic files only · up to 5,000 rows",type=["json"] if ext=="json" else ["csv","json"],
                              key="file_"+source,max_upload_size=rules.max_file_bytes//1048576)
    if not upload:
        return
    content = upload.getvalue()
    st.text(f"{upload.name} · {len(content):,} bytes · simulated receipt {stamp(cutoff.isoformat())} UTC")
    result = preview(source,content,upload.name,cutoff,a.db,rules)
    if result.repeated:
        st.info("Already imported. Original counts shown. A retry only logs an attempt.")
    if result.error:
        st.warning("File rejected. Commit to retain bounded file evidence. Row count unavailable.")
        st.text(f"{result.error.code} · {result.error}")
    else:
        st.text(f"Received {result.input_count} = accepted {result.accepted} + duplicate {result.duplicates} "
                f"+ quarantined {result.quarantined}")
        if result.outcomes:
            rejected = [{"Row":r.index,"ID":r.record_id,"Reason":str(r.error)} for r in result.outcomes if r.error]
            if rejected:
                table(rejected,height=min(220,40+34*len(rejected)))
            with st.expander("All validation results"):
                table([{"Row":r.index,"ID":r.record_id,"Result":r.disposition,"Reason":str(r.error or "")}
                       for r in result.outcomes],height=min(220,40+34*len(result.outcomes)))
            with st.expander("Inspect normalized preview"):
                index = st.number_input("Row number",1,len(result.outcomes))
                row = result.outcomes[index-1]
                st.json({"raw":row.payload, "normalized":row.values})
    if st.button("Record retry" if result.repeated else "Commit import",type="primary",key="commit"+result.batch_id):
        before = a.revision
        with st.spinner("Saving source evidence and reconciling…"):
            batch,after = import_and_reconcile(source,content,upload.name,cutoff,a.db,rules,cutoff)
        label = "Retry recorded" if batch.repeated else "File failure retained" if batch.error else "Import committed"
        st.session_state.notice = (f"{label} · {SOURCES[source]} · cases {before['exception_count']} → "
            f"{after['exception_count']} · quantified USD {usd(before['total_cents'])} → {usd(after['total_cents'])}")
        st.rerun()


def quality(a,rules):
    ss = st.session_state
    if ss.get("replay_result"):
        st.success("Replay committed · the original evidence is retained.")
        compare(ss.pop("replay_result"))
        ss.quality_id = 0
        if st.button("Continue reviewing quarantine"):
            st.rerun()
        return
    header("Unresolved quarantine","All sources visible at the reporting cutoff · select an entry to inspect its original evidence")
    rows = [dict(r) for r in a.db.execute("""
        SELECT q.quarantine_id,q.status,q.field,q.code,q.reason,q.file_evidence,b.source,b.filename,
        b.batch_id,b.received_at,b.processed_at,r.source_record_id,r.row_index,r.original_payload
        FROM quarantine q LEFT JOIN raw_records r USING(raw_id)
        JOIN ingestion_batches b ON b.batch_id=coalesce(q.failed_batch_id,r.batch_id)
        WHERE q.status='OPEN' AND b.received_at<=? ORDER BY b.source,r.row_index""",(a.revision["cutoff"],))]
    if not rows:
        st.caption("No open quality issues in this snapshot.")
        return
    table([{"Source":r["source"],"Record":r["source_record_id"] or "File / row","Row":r["row_index"],
            "Code":r["code"],"Field":r["field"],"Reason":r["reason"]} for r in rows],height=215)
    if ss.get("focus_quarantine"):
        focus = ss.pop("focus_quarantine")
        ss.quality_id = next((i for i,r in enumerate(rows) if r["quarantine_id"] == focus),0)
    if ss.get("quality_id",0) >= len(rows):
        ss.quality_id = 0
    index = st.selectbox("Inspect quarantine",range(len(rows)),format_func=lambda i:
                         f"{i+1} · {rows[i]['source_record_id'] or rows[i]['source']} · {rows[i]['code']}",key="quality_id")
    entry = rows[index].copy()
    content = entry.pop("original_payload")
    data = entry.pop("file_evidence")
    st.text(entry["reason"])
    with st.expander("Original payload and provenance"):
        st.json(entry)
        st.code(content if content is not None else data.decode("utf-8",errors="replace"),language=None,wrap_lines=True)
    with st.expander("Review source correction request"):
        issue = next(r for r in incidents.quality(a) if r["id"]==entry["quarantine_id"])
        message = communications.quality_draft(issue,a.revision["cutoff"])
        st.code(message,language=None,wrap_lines=True)
        st.download_button("Download request",message,"correction.txt")
    if content is not None:
        editor(a,rules,entry["quarantine_id"])
    else:
        st.caption("Correct the source file and reimport it in the custom workspace.")


def monitor(a,rules):
    header("Receipt monitor","Synthetic receipts only · scan timestamps measure shipment activity, not connectivity.")
    feeds = incidents.coverage(a.db,rules,a.revision["cutoff"])
    table([{"Feed":rules.carriers.get(f["scope"],SOURCES.get(f["scope"])),
            "Status":f["state"],"Last receipt UTC":stamp(f["last"]),"Age":f["age"] or "Unknown",
            "Expected":f"{f['threshold_hours']} h"} for f in feeds])
    items = incidents.open_items(a.db)
    header("Open incidents",f"{len(items)} operational indicators · no additional financial allocation")
    if items:
        selected = st.selectbox("Incident",range(len(items)),format_func=lambda i:items[i]["id"])
        item = items[selected]
        st.text(f"{item['severity']} · {item['owner']}\n{item['detail']}\n{item['next_step']}")
        with st.expander("Review escalation draft"):
            message = communications.incident_draft(item)
            st.code(message,language=None,wrap_lines=True)
            st.download_button("Download escalation",message,"incident.txt")
    with st.expander("Cleared indicators"):
        table([dict(r) for r in a.db.execute("SELECT incident_id,first_seen,last_seen FROM incidents WHERE state='CLEARED'")])


def hub(a, rules, cutoff, switch):
    section = st.radio("Data Hub section",["Import","Quality","History","Incidents"],horizontal=True,
                       key="hub_section",label_visibility="collapsed")
    with st.container(key="source"):
        if section == "Import":
            intake(a,rules,cutoff,switch)
        elif section == "Quality":
            quality(a,rules)
        elif section == "Incidents":
            monitor(a,rules)
        else:
            health(a,rules)
            header("Ingestion history","All stored batches, including those outside this reporting cutoff")
            table([dict(r) for r in a.db.execute("""SELECT source,filename,status,total AS received,accepted,
                duplicate,quarantined,received_at,batch_id FROM ingestion_batches ORDER BY processed_at DESC""")])
            with st.expander("Attempts and repeats"):
                table([dict(r) for r in a.db.execute("SELECT * FROM ingestion_attempts ORDER BY attempted_at DESC")])
            header("Structurally valid orphans","Accepted inputs without visible ERP evidence")
            table([{"Source ID":c["facts"]["record"],"Order":c["order_id"],"Reason":c["facts"]["reason"]}
                   for c in a.exceptions() if c["subtype"] in ("ORPHAN_TRACK","ORPHAN_BILL")])
