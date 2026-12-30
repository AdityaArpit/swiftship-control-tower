"""SwiftShip Control Tower. Each browser session owns its temporary workspace directory."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import streamlit as st
import yaml

from src.analytics import Analytics, Scope
from src.config import ROOT, load_rules
from src.db import connection, initialize
from src.reconciliation.engine import reconcile
from src.seed import seed
from src.ui.shared import PAGES, TYPES, change, stamp
from src.ui.overview import overview
from src.ui.investigate import workbench, shipments, communications
from src.ui.hub import hub
from src.ui.recovery import center, history, lab
from src.simulation import create_lab
from src.ui.chat import chat

st.set_page_config(page_title="SwiftShip Control Tower", layout="wide", initial_sidebar_state="auto")
ss = st.session_state


def reset_scope():
    change(carrier=None, tier=None, category=None, case_id=None, search="", action=None)


def switch(workspace, page=0):
    clear_filters()
    change(workspace=workspace, page=page, order=None, notice=None, confirm=False, draft_id=None)
    for key in ("report_day", "report_time", "upload", "quality_id", "focus_quarantine", "replay_result",
                "acted", "audit_action", "audit_target","question","hub_section"):
        ss.pop(key, None)


def reset_demo():
    ss.pop("Demo_path", None)
    ss.pop("Demo_cutoff", None)
    switch("Demo")


def reset_lab():
    ss.pop("Simulation_path", None)
    ss.pop("Simulation_cutoff", None)
    ss.pop("sim_result", None)
    switch("Simulation",7)


def sidebar(rules, cutoff):
    with st.sidebar:
        st.html("""<div class="brand"><span class="mark">❯❯</span>
        <div>SwiftShip<small>Control Tower</small></div></div>""")
        st.markdown({"Demo":"**Synthetic demo**","Custom":"**Custom synthetic data**",
                     "Simulation":"**Isolated simulation**"}[ss.workspace])
        with st.container(key="navigation",gap="xxsmall"):
            icons = ["space_dashboard", "rule", "local_shipping", "database", "mail",
                     "account_balance_wallet","history","science","forum","summarize"]
            for i, name in enumerate(PAGES):
                st.button(name, icon=f":material/{icons[i]}:", width="stretch", key=f"nav{i}",
                          type="primary" if ss.page == i else "secondary", on_click=change,
                          kwargs=dict(page=i, action=None, search=""))
        if ss.workspace == "Simulation":
            st.button("Explore demo workspace", on_click=switch, args=("Demo",), width="stretch")
            if ss.confirm:
                st.warning("Discard this simulation and its session history?")
                st.button("Confirm simulation reset",on_click=reset_lab)
                st.button("Cancel",on_click=change,kwargs={"confirm":False})
            else:
                st.button("Reset simulation",on_click=change,kwargs={"confirm":True})
            st.caption("Simulated cutoff · temporary session only")
            return
        st.divider()
        st.caption("WORKSPACE")
        if ss.workspace == "Demo":
            st.button("Custom workspace", icon=":material/add:", on_click=switch, args=("Custom",), width="stretch")
            if ss.get("confirm"):
                st.warning("Replace this session’s demo with the original files?")
                st.button("Confirm reset", on_click=reset_demo)
                st.button("Cancel", on_click=change, kwargs={"confirm": False})
            else:
                st.button("Reset demo", type="tertiary", icon=":material/restart_alt:",
                          on_click=change, kwargs={"confirm": True})
        else:
            st.button("Explore demo workspace", on_click=switch, args=("Demo",), width="stretch")
        with st.expander("Reporting cutoff · UTC"):
            with st.form("cutoff"):
                day = st.date_input("Date", cutoff.date(), key="report_day")
                clock = st.time_input("Time", cutoff.time(), step=60, key="report_time")
                if st.form_submit_button("Reconcile"):
                    ss[ss.workspace + "_cutoff"] = datetime.combine(day, clock, UTC)
                    ss.case_id = None
                    st.rerun()
            st.caption(f"Default {stamp(rules.as_of.isoformat())} UTC. Earlier views may precede source receipts.")
        st.caption("Session storage · Changes may disappear on refresh or restart.")


def filters(rules):
    labels = [("carrier", "Carrier", rules.carriers), ("tier", "Customer tier",
              {"Enterprise":"Enterprise", "Standard":"Standard"}), ("category", "Exception category", TYPES)]
    cols = st.columns([1,1,1.15,.45], vertical_alignment="bottom")
    for col, (key, name, options) in zip(cols, labels):
        choices = [None, *options] + (["Unknown"] if key != "category" else [])
        value = col.selectbox(name, choices, index=choices.index(ss.get(key)), key="pick_" + key, placeholder="All",
                              format_func=lambda v, opts=options: opts.get(v, v or "All"))
        if value != ss.get(key):
            ss.case_id = None
            ss.action = None
        ss[key] = value
    cols[-1].button("Reset", icon=":material/filter_alt_off:", on_click=clear_filters)
    return Scope(ss.carrier, ss.tier, ss.category)


def clear_filters():
    reset_scope()
    for key in ("pick_carrier", "pick_tier", "pick_category"):
        ss[key] = None


def main():
    rules = load_rules()
    st.html(ROOT / "src/ui/theme.css")
    if "directory" not in ss:
        ss.directory = TemporaryDirectory(prefix="swiftship-")
        switch("Demo")
    cutoff = ss.get(ss.workspace + "_cutoff", rules.as_of)
    sidebar(rules, cutoff)
    path_key = ss.workspace + "_path"
    path = ss.get(path_key) or Path(ss.directory.name) / (uuid4().hex + ".sqlite3")
    with connection(path) as db:
        if path_key not in ss:
            with st.spinner("Preparing isolated workspace…"):
                initialize(db, rules)
                if ss.workspace == "Demo":
                    if any(r.error for r in seed(db, rules)):
                        raise ValueError("Seed import failed")
                if ss.workspace == "Simulation":
                    create_lab(db,rules)
                else:
                    reconcile(db, rules, cutoff, trigger=f"{ss.workspace} startup")
                ss[path_key] = path
        current = db.execute("SELECT cutoff FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        if datetime.fromisoformat(current[0]) != cutoff:
            reconcile(db, rules, cutoff, trigger="Reporting cutoff changed")
        try:
            service = Analytics(db)
        except ValueError:
            reconcile(db, rules, cutoff)
            service = Analytics(db)
        st.html(f"""<div class="headline"><div><div class="strap">{ss.workspace} workspace · synthetic data</div>
            <strong>{PAGES[ss.page]}</strong></div><div class="context">Cohort {rules.cohort_start:%d %b} – {rules.cohort_end:%d %b %Y}
            <br>As of {stamp(cutoff.isoformat())} UTC</div></div>""")
        if ss.page in (0,1,8,9):
            scope = filters(rules)
            if ss.page == 0:
                overview(service, scope, rules)
            elif ss.page == 8:
                chat(service,rules,scope)
            elif ss.page == 9:
                from src.ui.reports import reports
                reports(service,rules,scope)
            else:
                workbench(service, scope, rules)
        elif ss.page == 2:
            shipments(service, rules)
        elif ss.page == 3:
            hub(service, rules, cutoff, switch)
        elif ss.page == 4:
            communications(service)
        else:
            with st.container(key="operations"):
                if ss.page == 5:
                    center(service)
                elif ss.page == 6:
                    history(service)
                else:
                    lab(service,rules,switch)


try:
    main()
except (sqlite3.Error, OSError, ValueError, OverflowError, yaml.YAMLError):
    st.error("Unable to load this snapshot. Check the source files and cutoff, then retry. "
            "A committed batch can be safely reimported.")
    st.button("Retry", on_click=change, kwargs={"notice": None})
