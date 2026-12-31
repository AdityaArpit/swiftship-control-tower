"""Guided setup. Stage bytes independently of Streamlit's widget lifecycle."""
import sqlite3
import streamlit as st

from src.config import ROOT
from src.ingestion.grouped import Upload, validate, commit_group
from src.ingestion.validation import describe
from .shared import SOURCES, header, table, usd

DESCRIPTIONS = {"orders":"Order values, promises and contracts", "tracking":"Carrier scans and delivery times",
                "invoices":"Freight bills and refund claims"}


def samples(source):
    spec = describe(source)
    ext = "json" if source=="tracking" else "csv"
    name = f"{source}.{ext}"
    with st.container(horizontal=True,gap="xsmall"):
        for folder,label in [("raw","Demo sample"),("clean","Clean sample")]:
            st.download_button(label,(ROOT/"data"/folder/name).read_bytes(),file_name=name,
                               key=folder+source,icon=":material/download:",on_click="ignore")
    with st.expander("Schema and aliases"):
        st.text("Required · "+", ".join(spec["required"]))
        st.text("Optional · "+", ".join(spec["optional"]))
        st.json(spec["aliases"])
        st.caption("UTF-8. JSON array or records wrapper. Slash dates use DD/MM/YYYY. "
                   "Use ISO timestamps, USD/EUR/GBP/INR and carrier codes C01–C04. "
                   "Cancelled orders require cancelled_at.")


def stage(key,source,widget=None):
    state = st.session_state[key]
    file = st.session_state.get(widget) if widget else None
    if file is None:
        state["files"].pop(source,None)
    else:
        state["files"][source] = Upload(file.name,file.getvalue())
    state.pop("review",None)
    # Rotate only this input. The staged copy is the single source of truth.
    state[source] = state.get(source,0)+1


def setup(a,rules,cutoff,switch):
    key = "setup_"+st.session_state.Custom_path.stem
    state = st.session_state.setdefault(key,{"files":{}})
    files = state["files"]
    review = state.get("review")
    if review and (review.cutoff!=cutoff or review.revision!=a.revision["revision"]):
        state.pop("review")
        review = None
    header("Guided import",f"{len(files)} of 3 files uploaded · Synthetic data only · Nothing is saved until you commit")
    st.progress(len(files)/3)
    for col,(source,label) in zip(st.columns(3),SOURCES.items()):
        with col.container(border=True,gap="small"):
            header(label,DESCRIPTIONS[source])
            formats = ["json"] if source=="tracking" else ["csv","json"]
            st.caption(" / ".join(formats).upper()+f" · {rules.max_file_bytes//1048576} MiB · {rules.max_rows:,} rows")
            widget = f'{key}_{source}_{state.get(source,0)}'
            st.file_uploader(("Replace " if source in files else "Upload ")+label,type=formats,key=widget,
                             max_upload_size=rules.max_file_bytes//1048576,on_change=stage,args=(key,source,widget))
            if source in files:
                f = files[source]
                st.text(f"{f.name} · {len(f.content):,} bytes")
                st.button("Remove",key="remove_"+source,on_click=stage,args=(key,source),icon=":material/close:")
            status = "Awaiting upload" if source not in files else "Awaiting validation"
            if review:
                r = review.results[source]
                status = ("Blocked" if r.error or not r.accepted+r.duplicates else "Already imported" if r.repeated
                          else "Valid with rejections" if r.quarantined else "Valid")
            st.badge(status,color="red" if status=="Blocked" else "green" if review else "gray")
            samples(source)
    if st.button("Validate All Files",disabled=len(files)!=3,type="secondary" if review else "primary"):
        state["review"] = validate(a.db,rules,cutoff,files)
        st.rerun()
    if review:
        header("Validation summary","Read-only · repeated files show their original counts and add no records.")
        rows = [{"Source":SOURCES[k],"Received":r.input_count,"Accepted":r.accepted,"Duplicates":r.duplicates,
                 "Quarantined":r.quarantined} for k,r in review.results.items()]
        totals = {k:sum(row[k] or 0 for row in rows) for k in list(rows[0])[1:]}
        table(rows+[{"Source":"Total parsed",**totals}])
        for source,r in review.results.items():
            if r.error:
                st.error(SOURCES[source]+" · File rejected. Replace it and validate again.")
                st.text(f"{r.error.code} · {r.error}")
                continue
            if not r.accepted+r.duplicates:
                st.error(SOURCES[source]+" · No usable rows. Replace this file.")
            if r.outcomes:
                if r.quarantined:
                    st.caption(SOURCES[source]+" · rejected rows")
                    table([{"Row":row.index,"Record":row.record_id,"Code":row.error.code,"Reason":str(row.error)}
                           for row in r.outcomes if row.error],height=min(220,40+34*r.quarantined))
                with st.expander(SOURCES[source]+" · normalized preview"):
                    table([{"Row":row.index,"Result":row.disposition,**(row.values or {})} for row in r.outcomes],height=215)
        if review.valid and totals["Quarantined"]:
            st.caption("Valid rows can be imported. New rejected rows remain available in Quality.")
    if st.button("Commit & Reconcile",type="primary",disabled=not review or not review.valid):
        try:
            after = commit_group(a.db,rules,cutoff,files,review)
        except (ValueError,sqlite3.Error):
            state.pop("review",None)
            st.session_state.setup_failure = True
            st.rerun()
        del st.session_state[key]
        st.session_state.setup_success = (f"Import complete · Revision {after['revision']} · "
            f"{after['exception_count']} exceptions · {usd(after['total_cents'])} quantified · "
            f"{sum(r.repeated for r in review.results.values())} repeated files")
        st.session_state.pop("group_again",None)
        st.rerun()
    if st.session_state.pop("setup_failure",False):
        st.error("No files were committed. Check the staged files and validate again.")
